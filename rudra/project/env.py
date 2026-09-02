"""Project-scoped environment management: `rudra project env <subcommand>`.

Manages local development environments per project. Auto-detects the project
language from the project directory (using _detect_language from classify.py)
and dispatches to the right toolchain:

  Python  → .venv, pip/poetry/pdm, requirements.txt/pyproject.toml/Pipfile
  Node    → npm/yarn/pnpm based on lockfile presence
  Rust    → cargo build / cargo fetch
  Ruby    → bundle install from Gemfile
  Go      → go mod download from go.mod

Commands
────────
  env init      Create the environment (venv, node_modules, etc.)
  env install   Install dependencies into an existing environment
  env shell     Drop into an activated shell inside the env
  env status    Show environment state: what's installed, sizes, health
  env clean     Remove environment artifacts (.venv, node_modules, etc.)

Environment metadata (tool used, created_at, last_used) is stored in
the project's record inside ~/.rudra/projects.json under the key "env".
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

import typer
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from rudra.project._app import app, console
from rudra.project.classify import _detect_language
from rudra.project.storage import load, save

# ── Sub-app ──────────────────────────────────────────────────────────────────

env_app = typer.Typer(help="Project-scoped environment management.", no_args_is_help=True)
app.add_typer(env_app, name="env")


# ── Data model ───────────────────────────────────────────────────────────────

@dataclass
class EnvMeta:
    tool: str               # e.g. "venv", "npm", "cargo"
    language: str           # e.g. "python", "node", "rust"
    artifact: str           # path to the env artifact relative to project root
    created_at: str         # ISO timestamp
    last_used: Optional[str] = None


def _load_env_meta(project_name: str) -> Optional[EnvMeta]:
    data = load()
    proj = data["projects"].get(project_name)
    if proj is None:
        return None
    env_dict = proj.get("env")
    if env_dict is None:
        return None
    return EnvMeta(**env_dict)


def _save_env_meta(project_name: str, meta: EnvMeta) -> None:
    data = load()
    proj = data["projects"].get(project_name)
    if proj is None:
        console.print(f"[bold red]Project '{project_name}' not found in rudra registry.[/bold red]")
        raise typer.Exit(1)
    proj["env"] = asdict(meta)
    save(data)


def _clear_env_meta(project_name: str) -> None:
    data = load()
    proj = data["projects"].get(project_name)
    if proj:
        proj.pop("env", None)
        save(data)


# ── Project resolution ────────────────────────────────────────────────────────

def _resolve_project(name: Optional[str]) -> tuple[str, Path]:
    """Return (project_name, project_path). If name is None, try to detect
    from CWD by matching against registered project paths."""
    data = load()
    projects = data["projects"]

    if name:
        proj = projects.get(name)
        if proj is None:
            console.print(f"[bold red]Project '{name}' not found. Use 'rudra project list' to see all projects.[/bold red]")
            raise typer.Exit(1)
        return name, Path(proj["path"])

    # Auto-detect: walk CWD upward and see if it matches any project path
    cwd = Path.cwd().resolve()
    for pname, pdata in projects.items():
        ppath = Path(pdata["path"]).resolve()
        try:
            cwd.relative_to(ppath)
            return pname, ppath
        except ValueError:
            pass

    console.print(
        "[bold red]No project name given and CWD doesn't match any registered project.[/bold red]\n"
        "[dim]Pass the project name: rudra project env init <name>[/dim]"
    )
    raise typer.Exit(1)


# ── Language-specific helpers ─────────────────────────────────────────────────

def _have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


import platform

def _venv_bin_dir(venv_path: Path) -> Path:
    """Return the executable directory inside a virtual environment (.venv/Scripts on Windows, .venv/bin on POSIX)."""
    if platform.system() == "Windows":
        return venv_path / "Scripts"
    return venv_path / "bin"


def _venv_pip(venv_path: Path) -> Path:
    bin_dir = _venv_bin_dir(venv_path)
    return bin_dir / ("pip.exe" if platform.system() == "Windows" else "pip")


def _get_shell() -> str:
    from rudra.project.search import get_user_shell
    return get_user_shell()


# ---------- Python ----------

def _python_init(project_path: Path) -> EnvMeta:
    venv_path = project_path / ".venv"
    if venv_path.exists():
        console.print(f"[yellow].venv already exists at {venv_path}[/yellow]")
    else:
        python = sys.executable
        console.print(f"[cyan]Creating .venv with {python}...[/cyan]")
        subprocess.run([python, "-m", "venv", str(venv_path)], check=True)
        console.print(f"[green]✓[/green] .venv created at {venv_path}")

    return EnvMeta(
        tool="venv",
        language="python",
        artifact=".venv",
        created_at=datetime.now().isoformat(),
    )


def _python_install(project_path: Path) -> None:
    venv_path = project_path / ".venv"
    pip = _venv_pip(venv_path)
    if not pip.exists():
        console.print("[bold red].venv not found. Run 'rudra project env init' first.[/bold red]")
        raise typer.Exit(1)

    if (project_path / "pyproject.toml").exists():
        # Check for poetry or pdm
        if _have("poetry") and (project_path / "poetry.lock").exists():
            console.print("[cyan]Installing with poetry...[/cyan]")
            subprocess.run(["poetry", "install"], cwd=project_path, check=True)
            return
        if _have("pdm") and (project_path / "pdm.lock").exists():
            console.print("[cyan]Installing with pdm...[/cyan]")
            subprocess.run(["pdm", "install"], cwd=project_path, check=True)
            return
        # pip with pyproject.toml
        console.print("[cyan]Installing from pyproject.toml...[/cyan]")
        subprocess.run([str(pip), "install", "-e", "."], cwd=project_path, check=True)
        return

    if (project_path / "requirements.txt").exists():
        console.print("[cyan]Installing from requirements.txt...[/cyan]")
        subprocess.run([str(pip), "install", "-r", "requirements.txt"], cwd=project_path, check=True)
        return

    if (project_path / "Pipfile").exists() and _have("pipenv"):
        console.print("[cyan]Installing from Pipfile with pipenv...[/cyan]")
        subprocess.run(["pipenv", "install"], cwd=project_path, check=True)
        return

    console.print("[yellow]No requirements file found (requirements.txt, pyproject.toml, Pipfile).[/yellow]")


def _python_shell(project_path: Path) -> None:
    venv = project_path / ".venv"
    bin_dir = _venv_bin_dir(venv)
    if not bin_dir.exists():
        console.print("[bold red].venv not found. Run 'rudra project env init' first.[/bold red]")
        raise typer.Exit(1)

    shell = _get_shell()
    console.print(f"[cyan]Activating .venv and launching {shell}...[/cyan]")
    console.print("[dim]Type 'exit' to leave.[/dim]")
    env = {
        **os.environ,
        "VIRTUAL_ENV": str(venv),
        "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", ""),
    }
    env.pop("PYTHONHOME", None)
    subprocess.run([shell], env=env, cwd=project_path)


def _python_status(project_path: Path) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    venv = project_path / ".venv"
    if venv.exists():
        size = sum(f.stat().st_size for f in venv.rglob("*") if f.is_file())
        rows.append((".venv", f"[green]present[/green] ({size // 1024 // 1024} MB)"))
        pip = _venv_pip(venv)
        if pip.exists():
            result = subprocess.run([str(pip), "list", "--format=columns"], capture_output=True, text=True)
            pkg_count = max(0, len(result.stdout.strip().splitlines()) - 2)
            rows.append(("packages", str(pkg_count)))
    else:
        rows.append((".venv", "[dim]not created[/dim]"))
    return rows


def _python_clean(project_path: Path) -> None:
    venv = project_path / ".venv"
    if venv.exists():
        console.print(f"[cyan]Removing {venv}...[/cyan]")
        shutil.rmtree(venv)
        console.print("[green]✓[/green] .venv removed")
    else:
        console.print("[dim].venv doesn't exist, nothing to clean.[/dim]")
    # Also remove __pycache__ recursively
    for d in project_path.rglob("__pycache__"):
        shutil.rmtree(d, ignore_errors=True)
    console.print("[green]✓[/green] __pycache__ directories cleaned")


# ---------- Node ----------

def _node_tool(project_path: Path) -> str:
    """Detect the right node package manager from lockfile presence."""
    if (project_path / "pnpm-lock.yaml").exists() and _have("pnpm"):
        return "pnpm"
    if (project_path / "yarn.lock").exists() and _have("yarn"):
        return "yarn"
    return "npm"


def _node_init(project_path: Path) -> EnvMeta:
    tool = _node_tool(project_path)
    if not _have(tool):
        console.print(f"[bold red]{tool} not found. Install Node.js and a package manager first.[/bold red]")
        raise typer.Exit(1)
    console.print(f"[cyan]Running {tool} install...[/cyan]")
    subprocess.run([tool, "install"], cwd=project_path, check=True)
    return EnvMeta(
        tool=tool,
        language="node",
        artifact="node_modules",
        created_at=datetime.now().isoformat(),
    )


def _node_install(project_path: Path) -> None:
    tool = _node_tool(project_path)
    subprocess.run([tool, "install"], cwd=project_path, check=True)


def _node_shell(project_path: Path) -> None:
    nm_bin = project_path / "node_modules" / ".bin"
    shell = _get_shell()
    env = {**os.environ, "PATH": str(nm_bin) + os.pathsep + os.environ.get("PATH", "")}
    console.print(f"[cyan]Launching shell with {nm_bin} on PATH...[/cyan]")
    console.print("[dim]Type 'exit' to leave.[/dim]")
    subprocess.run([shell], env=env, cwd=project_path)


def _node_status(project_path: Path) -> list[tuple[str, str]]:
    nm = project_path / "node_modules"
    if nm.exists():
        count = sum(1 for _ in nm.iterdir() if _.is_dir())
        size = sum(f.stat().st_size for f in nm.rglob("*") if f.is_file())
        return [
            ("node_modules", f"[green]present[/green] ({count} packages, {size // 1024 // 1024} MB)"),
            ("tool", _node_tool(project_path)),
        ]
    return [("node_modules", "[dim]not installed[/dim]")]


def _node_clean(project_path: Path) -> None:
    nm = project_path / "node_modules"
    if nm.exists():
        console.print(f"[cyan]Removing node_modules ({sum(f.stat().st_size for f in nm.rglob('*') if f.is_file()) // 1024 // 1024} MB)...[/cyan]")
        shutil.rmtree(nm)
        console.print("[green]✓[/green] node_modules removed")
    else:
        console.print("[dim]node_modules doesn't exist, nothing to clean.[/dim]")


# ---------- Rust ----------

def _rust_init(project_path: Path) -> EnvMeta:
    if not _have("cargo"):
        console.print("[bold red]cargo not found. Install Rust from https://rustup.rs[/bold red]")
        raise typer.Exit(1)
    console.print("[cyan]Running cargo fetch...[/cyan]")
    subprocess.run(["cargo", "fetch"], cwd=project_path, check=True)
    return EnvMeta(
        tool="cargo",
        language="rust",
        artifact="target",
        created_at=datetime.now().isoformat(),
    )


def _rust_install(project_path: Path) -> None:
    subprocess.run(["cargo", "build"], cwd=project_path, check=True)


def _rust_shell(project_path: Path) -> None:
    shell = _get_shell()
    home = Path.home()
    cargo_bin = home / ".cargo" / "bin"
    env = {**os.environ, "PATH": str(cargo_bin) + os.pathsep + os.environ.get("PATH", "")}
    console.print(f"[cyan]Launching shell (cargo bin on PATH)...[/cyan]")
    subprocess.run([shell], env=env, cwd=project_path)


def _rust_status(project_path: Path) -> list[tuple[str, str]]:
    target = project_path / "target"
    if target.exists():
        size = sum(f.stat().st_size for f in target.rglob("*") if f.is_file())
        return [("target/", f"[green]present[/green] ({size // 1024 // 1024} MB)")]
    return [("target/", "[dim]not built[/dim]")]


def _rust_clean(project_path: Path) -> None:
    if not _have("cargo"):
        console.print("[bold red]cargo not found.[/bold red]")
        raise typer.Exit(1)
    subprocess.run(["cargo", "clean"], cwd=project_path, check=True)
    console.print("[green]✓[/green] cargo clean complete")


# ---------- Ruby ----------

def _ruby_init(project_path: Path) -> EnvMeta:
    if not _have("bundle"):
        console.print("[bold red]bundler not found. Install with: gem install bundler[/bold red]")
        raise typer.Exit(1)
    console.print("[cyan]Running bundle install...[/cyan]")
    subprocess.run(["bundle", "install"], cwd=project_path, check=True)
    return EnvMeta(
        tool="bundler",
        language="ruby",
        artifact=".bundle",
        created_at=datetime.now().isoformat(),
    )


def _ruby_install(project_path: Path) -> None:
    subprocess.run(["bundle", "install"], cwd=project_path, check=True)


def _ruby_shell(project_path: Path) -> None:
    shell = _get_shell()
    console.print("[cyan]Launching shell (use 'bundle exec' to run project commands)...[/cyan]")
    subprocess.run([shell], env=os.environ, cwd=project_path)


def _ruby_status(project_path: Path) -> list[tuple[str, str]]:
    bundle_dir = project_path / ".bundle"
    if bundle_dir.exists():
        result = subprocess.run(["bundle", "list"], cwd=project_path, capture_output=True, text=True)
        count = max(0, len(result.stdout.strip().splitlines()) - 1)
        return [(".bundle", f"[green]present[/green] ({count} gems)")]
    return [(".bundle", "[dim]not installed[/dim]")]


def _ruby_clean(project_path: Path) -> None:
    bundle_dir = project_path / ".bundle"
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)
        console.print("[green]✓[/green] .bundle removed")
    else:
        console.print("[dim].bundle doesn't exist, nothing to clean.[/dim]")


# ---------- Go ----------

def _go_init(project_path: Path) -> EnvMeta:
    if not _have("go"):
        console.print("[bold red]go not found. Install from https://go.dev/dl[/bold red]")
        raise typer.Exit(1)
    console.print("[cyan]Running go mod download...[/cyan]")
    subprocess.run(["go", "mod", "download"], cwd=project_path, check=True)
    return EnvMeta(
        tool="go",
        language="go",
        artifact="vendor",
        created_at=datetime.now().isoformat(),
    )


def _go_install(project_path: Path) -> None:
    subprocess.run(["go", "mod", "download"], cwd=project_path, check=True)


def _go_shell(project_path: Path) -> None:
    shell = _get_shell()
    console.print("[cyan]Launching shell (GOPATH on env)...[/cyan]")
    subprocess.run([shell], env=os.environ, cwd=project_path)


def _go_status(project_path: Path) -> list[tuple[str, str]]:
    gosum = project_path / "go.sum"
    vendor = project_path / "vendor"
    rows = []
    if gosum.exists():
        count = len(gosum.read_text().splitlines())
        rows.append(("go.sum", f"[green]present[/green] ({count} entries)"))
    else:
        rows.append(("go.sum", "[dim]missing — run 'go mod tidy'[/dim]"))
    if vendor.exists():
        rows.append(("vendor/", "[green]present[/green]"))
    return rows or [("modules", "[dim]not downloaded[/dim]")]


def _go_clean(project_path: Path) -> None:
    vendor = project_path / "vendor"
    if vendor.exists():
        shutil.rmtree(vendor)
        console.print("[green]✓[/green] vendor/ removed")
    subprocess.run(["go", "clean", "-modcache"], check=True)
    console.print("[green]✓[/green] go module cache cleaned")


# ── Dispatch tables ───────────────────────────────────────────────────────────

_INIT_FN = {
    "python": _python_init,
    "node":   _node_init,
    "rust":   _rust_init,
    "ruby":   _ruby_init,
    "go":     _go_init,
}

_INSTALL_FN = {
    "python": _python_install,
    "node":   _node_install,
    "rust":   _rust_install,
    "ruby":   _ruby_install,
    "go":     _go_install,
}

_SHELL_FN = {
    "python": _python_shell,
    "node":   _node_shell,
    "rust":   _rust_shell,
    "ruby":   _ruby_shell,
    "go":     _go_shell,
}

_STATUS_FN = {
    "python": _python_status,
    "node":   _node_status,
    "rust":   _rust_status,
    "ruby":   _ruby_status,
    "go":     _go_status,
}

_CLEAN_FN = {
    "python": _python_clean,
    "node":   _node_clean,
    "rust":   _rust_clean,
    "ruby":   _ruby_clean,
    "go":     _go_clean,
}

_SUPPORTED_LANGUAGES = sorted(_INIT_FN.keys())


def _detect_or_fail(project_path: Path, override: Optional[str]) -> str:
    """Detect the project language, or use the override. Exit clearly if unsupported."""
    lang = override or _detect_language(project_path)
    if lang is None:
        console.print(
            f"[bold red]Could not detect project language in {project_path}[/bold red]\n"
            f"[dim]Pass --lang to specify it manually. Supported: {', '.join(_SUPPORTED_LANGUAGES)}[/dim]"
        )
        raise typer.Exit(1)

    if lang not in _INIT_FN:
        console.print(
            f"[bold yellow]Language '{lang}' is detected but 'rudra project env' doesn't support it yet.[/bold yellow]\n"
            f"[dim]Supported: {', '.join(_SUPPORTED_LANGUAGES)}[/dim]"
        )
        raise typer.Exit(1)

    return lang


# ── Commands ──────────────────────────────────────────────────────────────────

def lang_option() -> typer.models.OptionInfo:
    """Return a fresh --lang/-l OptionInfo (see comment on with_option() in
    rudra.system.backends for why this can't be a shared module-level constant)."""
    return typer.Option(None, "--lang", "-l", help=f"Override language detection. Options: {', '.join(_SUPPORTED_LANGUAGES)}")


def name_arg() -> typer.models.ArgumentInfo:
    """Return a fresh project-name ArgumentInfo (see comment on with_option() in
    rudra.system.backends for why this can't be a shared module-level constant)."""
    return typer.Argument(None, help="Project name (default: auto-detect from CWD).")


@env_app.command()
def init(
    name: Optional[str] = name_arg(),
    lang: Optional[str] = lang_option(),
):
    """Create the development environment for a project.

    Auto-detects the language and runs the appropriate setup:
    Python → .venv, Node → npm/yarn/pnpm install, Rust → cargo fetch,
    Ruby → bundle install, Go → go mod download.
    """
    project_name, project_path = _resolve_project(name)
    language = _detect_or_fail(project_path, lang)

    console.print(f"\n[bold]Initialising [cyan]{language}[/cyan] env for project [green]{project_name}[/green][/bold]")
    console.print(f"[dim]{project_path}[/dim]\n")

    meta = _INIT_FN[language](project_path)
    _save_env_meta(project_name, meta)

    console.print(f"\n[bold green]✓ Environment ready.[/bold green]  "
                  f"Run [cyan]rudra project env shell {project_name}[/cyan] to enter it.")


@env_app.command()
def install(
    name: Optional[str] = name_arg(),
    lang: Optional[str] = lang_option(),
):
    """Install dependencies into an existing project environment.

    Reads the appropriate manifest (requirements.txt, package.json, Cargo.toml,
    Gemfile, go.mod) and installs into the previously created environment.
    """
    project_name, project_path = _resolve_project(name)
    language = _detect_or_fail(project_path, lang)

    console.print(f"\n[bold]Installing [cyan]{language}[/cyan] dependencies for [green]{project_name}[/green][/bold]\n")

    _INSTALL_FN[language](project_path)

    # Touch last_used
    meta = _load_env_meta(project_name)
    if meta:
        meta.last_used = datetime.now().isoformat()
        _save_env_meta(project_name, meta)

    console.print(f"\n[bold green]✓ Dependencies installed.[/bold green]")


@env_app.command()
def shell(
    name: Optional[str] = name_arg(),
    lang: Optional[str] = lang_option(),
):
    """Drop into a shell with the project environment activated.

    For Python this activates the .venv. For Node it puts node_modules/.bin
    on PATH. For Rust it ensures ~/.cargo/bin is on PATH. Exits via 'exit'
    or Ctrl-D.
    """
    project_name, project_path = _resolve_project(name)
    language = _detect_or_fail(project_path, lang)

    # Touch last_used before exec() replaces the process
    meta = _load_env_meta(project_name)
    if meta:
        meta.last_used = datetime.now().isoformat()
        _save_env_meta(project_name, meta)

    console.print(f"\n[bold]Entering [cyan]{language}[/cyan] shell for [green]{project_name}[/green][/bold]")
    console.print(f"[dim]{project_path}[/dim]\n")

    os.chdir(project_path)
    _SHELL_FN[language](project_path)   # usually calls os.execve — no return


@env_app.command()
def status(
    name: Optional[str] = name_arg(),
    lang: Optional[str] = lang_option(),
):
    """Show the environment state: what's installed, sizes, last used.

    Prints a summary table with environment details and reads metadata
    from ~/.rudra/projects.json.
    """
    project_name, project_path = _resolve_project(name)
    language = _detect_or_fail(project_path, lang)
    meta = _load_env_meta(project_name)

    table = Table(title=f"Environment — {project_name}", show_lines=True)
    table.add_column("Key", style="bold", no_wrap=True)
    table.add_column("Value")

    table.add_row("project", project_name)
    table.add_row("path", str(project_path))
    table.add_row("language", f"[cyan]{language}[/cyan]")

    if meta:
        table.add_row("tool", meta.tool)
        table.add_row("artifact", meta.artifact)
        table.add_row("created", meta.created_at[:19].replace("T", " "))
        table.add_row("last used", (meta.last_used or "—")[:19].replace("T", " "))

    for key, val in _STATUS_FN[language](project_path):
        table.add_row(key, val)

    console.print(table)

    if meta is None:
        console.print(
            f"\n[yellow]No env metadata stored. Run [cyan]rudra project env init {project_name}[/cyan] first.[/yellow]"
        )


@env_app.command()
def clean(
    name: Optional[str] = name_arg(),
    lang: Optional[str] = lang_option(),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt."),
):
    """Remove all environment artifacts (.venv, node_modules, target/, etc.).

    Does not remove dependency manifest files (requirements.txt, package.json,
    etc.) — only the installed artifacts. You can recreate with 'env init'.
    """
    project_name, project_path = _resolve_project(name)
    language = _detect_or_fail(project_path, lang)

    if not yes:
        ok = typer.confirm(
            f"Remove {language} environment artifacts in {project_path}? This can't be undone.",
            default=False,
        )
        if not ok:
            console.print("[yellow]Aborted.[/yellow]")
            raise typer.Exit(0)

    _CLEAN_FN[language](project_path)
    _clear_env_meta(project_name)
    console.print(f"\n[bold green]✓ Environment cleaned for {project_name}.[/bold green]")
    console.print(f"[dim]Re-create with: rudra project env init {project_name}[/dim]")
