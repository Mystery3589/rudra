"""Plugin management commands: rudra plugin <subcommand>.

install   Install a plugin from the official repo, a git URL, or a local path
remove    Uninstall a plugin
list      Show all installed plugins and their status
update    Pull the latest version of an installed plugin
info      Show detailed info about an installed plugin
errors    Show the plugin error log (broken/failed plugins)
create    Scaffold a new plugin skeleton for authoring your own

Official plugins live at: https://github.com/Mystery3589/rudra-plugins
Each plugin is a subdirectory there named rudra-<name>/. Installing by short
name clones just that subdirectory via sparse checkout.
"""

from __future__ import annotations

import importlib.util
import json

# Lazy-import theme — avoids circular imports & works even if rudra-theme not installed
def _t():
    try:
        from rudra.theme import get_current_theme
        return get_current_theme()
    except Exception:
        from rudra.theme import ThemeConfig
        return ThemeConfig()

import shutil
import subprocess
import sys
import textwrap
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

import typer
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from rudra.plugins.loader import (
    ERROR_LOG,
    PLUGINS_DIR,
    RUDRA_DIR,
    PluginManifest,
    discover_plugins,
    get_loaded_plugins,
)

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore[no-reuse-import]

# ── App ───────────────────────────────────────────────────────────────────────

app = typer.Typer(help="Manage rudra plugins.", no_args_is_help=True)
from rich.console import Console
console = Console()

# ── Constants ─────────────────────────────────────────────────────────────────

OFFICIAL_REPO = "https://github.com/Mystery3589/rudra-plugins"
OFFICIAL_REPO_RAW = "https://raw.githubusercontent.com/Mystery3589/rudra-plugins/master"
OFFICIAL_INDEX_URL = f"{OFFICIAL_REPO_RAW}/plugins.json"

_TIMEOUT = 5  # seconds for HTTP requests

# ── Official Built-in Plugins Registry ────────────────────────────────────────
# Default metadata for official plugins authored by Mystery3589.
# This ensures short-name installations (e.g. `rudra plugin install vault`)
# always work seamlessly out of the box even without network or an empty index.
OFFICIAL_BUILTIN_PLUGINS: dict[str, dict] = {
    "bounty": {
        "name": "rudra-bounty",
        "version": "0.1.0",
        "description": "Advanced bug bounty hunter — scope management, passive surface discovery, posture audit, finding tracker & reports",
        "author": "Mystery3589",
        "commands": ["hunt", "bounty"],
    },
    "dotfiles": {
        "name": "rudra-dotfiles",
        "version": "0.1.0",
        "description": "Multi-profile dotfiles manager — switch between multiple configs for zsh, nvim, tmux with automatic live backup",
        "author": "Mystery3589",
        "commands": ["dotfiles", "dot"],
    },
    "git": {
        "name": "rudra-git",
        "version": "0.1.0",
        "description": "Advanced git workflow — status, branches, commits, sync, stash, log, undo, and fun commands",
        "author": "Mystery3589",
        "commands": ["git"],
    },
    "lab": {
        "name": "rudra-lab",
        "version": "0.1.0",
        "description": "Disposable isolated lab environments — sandbox anything, safely run unknown code, auto-cleanup",
        "author": "Mystery3589",
        "commands": ["lab"],
    },
    "osint": {
        "name": "rudra-osint",
        "version": "0.1.0",
        "description": "Multi-tier OSINT & investigation engine — profiling, media/GPS geolocation, relationship mapping, domain intelligence, and reports",
        "author": "Mystery3589",
        "commands": ["osint"],
    },
    "theme": {
        "name": "rudra-theme",
        "version": "0.1.0",
        "description": "Themes & visual styling engine for Rudra — cyberpunk, dracula, catppuccin, nord, matrix, tokyo-night, synthwave & custom theme downloader",
        "author": "Mystery3589",
        "commands": ["theme"],
    },
    "vault": {
        "name": "rudra-vault",
        "version": "0.1.0",
        "description": "Secure encrypted Safe & Vault for passwords, API keys, documents, notes, photos, and videos",
        "author": "Mystery3589",
        "commands": ["vault"],
    },
    "share": {
        "name": "rudra-share",
        "version": "0.1.0",
        "description": "Instant zero-config public tunneling & port sharing — expose local dev servers with QR codes",
        "author": "Mystery3589",
        "commands": ["share", "tunnel"],
    },
    "web": {
        "name": "rudra-web",
        "version": "0.1.0",
        "description": "Modern web dashboard and GUI for Rudra — system monitoring, services, packages, security, lab environments, and OSINT",
        "author": "Mystery3589",
        "commands": ["web"],
    },
    "win": {
        "name": "rudra-win",
        "version": "1.0.0",
        "description": "Windows OS management plugin for Rudra — control processes, services, registry, firewall, startup, updates, disk, network, and more directly from the terminal on Windows",
        "author": "Mystery3589",
        "commands": ["win"],
    },
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def _require_git() -> None:
    if not _have("git"):
        console.print("[bold red]git is required but was not found on PATH.[/bold red]")
        console.print("[dim]You can install it directly with: [bold]rudra install git[/bold][/dim]")
        try:
            if typer.confirm("Would you like to install git now?", default=True):
                from rudra.system.packages import install as sys_install
                console.print("[bold cyan]==> Installing git via system package manager...[/bold cyan]")
                sys_install(packages=["git"])
                if _have("git"):
                    console.print("[bold green]✓ git installed successfully![/bold green]")
                    return
        except Exception:
            pass
        raise typer.Exit(1)


def _fetch_official_index() -> dict:
    """Fetch plugins index from official repo, merging with local repository mirrors and built-ins."""
    combined: dict[str, dict] = dict(OFFICIAL_BUILTIN_PLUGINS)

    # 1. Local mirrors plugins.json
    local_mirrors = [
        Path.home() / "mystery/projects/python_projects/cmd_tool/rudra-plugins-repo/plugins.json",
        Path.home() / "mystery/projects/python_projects/rudra/rudra-plugins-repo/plugins.json",
        Path.home() / ".rudra/plugins-repo/plugins.json",
    ]
    for m in local_mirrors:
        if m.exists():
            try:
                local_raw = json.loads(m.read_text(encoding="utf-8"))
                if isinstance(local_raw, dict) and "plugins" in local_raw:
                    combined.update(local_raw["plugins"])
            except Exception:
                pass

    # 2. Remote repository on GitHub (try master then main branch)
    for branch in ["master", "main"]:
        url = f"https://raw.githubusercontent.com/Mystery3589/rudra-plugins/{branch}/plugins.json"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "rudra/0.1"})
            with urllib.request.urlopen(req, timeout=3) as resp:
                remote_data = json.loads(resp.read().decode())
                if isinstance(remote_data, dict) and "plugins" in remote_data:
                    combined.update(remote_data["plugins"])
                    break
        except Exception:
            continue

    return {"plugins": combined}


def _plugin_dir(name: str) -> Path:
    """Return the expected directory for a plugin by short name."""
    slug = name if name.startswith("rudra-") else f"rudra-{name}"
    return PLUGINS_DIR / slug


def _read_manifest(plugin_dir: Path) -> Optional[PluginManifest]:
    """Read a plugin's manifest from its directory."""
    manifest_path = plugin_dir / "plugin.toml"
    if not manifest_path.exists():
        return None
    try:
        raw = tomllib.loads(manifest_path.read_text())
        section = raw.get("plugin", raw)
        return PluginManifest(
            name=section["name"],
            version=section["version"],
            description=section["description"],
            author=section["author"],
            rudra_min=section.get("rudra_min", "0.1.0"),
            commands=section.get("commands", []),
            homepage=section.get("homepage", ""),
            license=section.get("license", ""),
        )
    except Exception:
        return None


def _git_clone(url: str, dest: Path) -> bool:
    """Clone `url` to `dest`. Returns True on success."""
    result = subprocess.run(
        ["git", "clone", "--depth=1", url, str(dest)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        err_msg = (result.stderr or "").strip()
        console.print(f"[bold red]git clone failed:[/bold red]\n{err_msg}")
        return False
    return True


def _git_sparse_clone(repo_url: str, subdirectory: str, dest: Path) -> bool:
    """Clone only `subdirectory` from `repo_url` into `dest` using sparse checkout."""
    dest.mkdir(parents=True, exist_ok=True)
    steps = [
        (["git", "init"], dest),
        (["git", "remote", "add", "origin", repo_url], dest),
        (["git", "sparse-checkout", "init", "--cone"], dest),
        (["git", "sparse-checkout", "set", subdirectory], dest),
    ]
    for cmd, cwd in steps:
        r = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if r.returncode != 0:
            err_msg = (r.stderr or "").strip()
            console.print(f"[bold red]Failed at: {' '.join(cmd)}[/bold red]\n{err_msg}")
            shutil.rmtree(dest, ignore_errors=True)
            return False

    # Try master branch first, then main branch
    pulled = False
    for branch in ["master", "main"]:
        r = subprocess.run(
            ["git", "pull", "--depth=1", "origin", branch],
            cwd=dest,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if r.returncode == 0:
            pulled = True
            break

    if not pulled:
        shutil.rmtree(dest, ignore_errors=True)
        return False

    # After sparse clone, move contents up if subdirectory exists
    inner = dest / subdirectory
    if inner.is_dir():
        for item in inner.iterdir():
            shutil.move(str(item), str(dest / item.name))
        inner.rmdir()

    return True


def _download_plugin_zip(slug: str, dest: Path) -> bool:
    """Download and extract a plugin folder from the official GitHub monorepo without git."""
    import io
    import zipfile

    for branch in ["master", "main"]:
        url = f"https://github.com/Mystery3589/rudra-plugins/archive/refs/heads/{branch}.zip"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "rudra/0.1"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                content = resp.read()
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                matched_prefix = None
                for name in z.namelist():
                    parts = name.split("/")
                    if len(parts) >= 2 and parts[1].lower() == slug.lower():
                        matched_prefix = f"{parts[0]}/{parts[1]}/"
                        break
                if not matched_prefix:
                    continue

                dest.mkdir(parents=True, exist_ok=True)
                for member in z.infolist():
                    if member.filename.startswith(matched_prefix) and not member.is_dir():
                        rel_path = member.filename[len(matched_prefix):]
                        # Avoid duplicate nested dir
                        rel_parts = [p for p in Path(rel_path).parts if p != slug]
                        if not rel_parts:
                            continue
                        target_file = dest / Path(*rel_parts)
                        target_file.parent.mkdir(parents=True, exist_ok=True)
                        target_file.write_bytes(z.read(member.filename))

                if (dest / "plugin.toml").exists():
                    return True
        except Exception:
            continue
    return False


def _git_pull(plugin_dir: Path) -> bool:
    """Run git pull in an existing plugin directory."""
    result = subprocess.run(
        ["git", "pull"],
        cwd=plugin_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        err_msg = (result.stderr or "").strip()
        console.print(f"[bold red]git pull failed:[/bold red]\n{err_msg}")
        return False
    return True


def _is_local_path(source: str) -> bool:
    if source.startswith(("/", "./", "../", ".\\", "..\\")):
        return True
    if len(source) >= 2 and source[1] == ":" and source[0].isalpha():
        return True
    try:
        return Path(source).expanduser().is_dir()
    except Exception:
        return False


def _is_git_url(source: str) -> bool:
    return source.startswith("http://") or source.startswith("https://") or source.startswith("git@")


# ── Commands ──────────────────────────────────────────────────────────────────

@app.command()
def install(
    source: str = typer.Argument(..., help=(
        "Plugin to install. Can be:\n"
        "  <name>          — short name, e.g. 'vault' or 'rudra-vault'\n"
        "  <git-url>       — any git URL (https://... or git@...)\n"
        "  <local-path>    — absolute or relative path to a plugin directory\n"
        "\n"
        "Rudra reads plugin.toml from the cloned/copied directory to determine\n"
        "name, version, and commands — no hard-coded plugin registry needed."
    )),
    name: Optional[str] = typer.Option(None, "--name", "-n", help="Override the install directory name."),
    force: bool = typer.Option(False, "--force", "-f", help="Re-install even if a plugin with this name already exists."),
    no_deps: bool = typer.Option(False, "--no-deps", help="Skip auto-installing requirements.txt dependencies."),
):
    """Install a plugin from a git URL, local path, or the official repo.

    All metadata is read from the plugin's own plugin.toml — no plugin
    names are hard-coded inside Rudra itself.

    Examples:
      rudra plugin install vault
      rudra plugin install https://github.com/Mystery3589/rudra-plugins/rudra-backup
      rudra plugin install ./my-plugin
      rudra plugin install https://github.com/you/rudra-mything --name mything
    """
    PLUGINS_DIR.mkdir(parents=True, exist_ok=True)

    # ── 1. Local path install ─────────────────────────────────────────────────
    if _is_local_path(source):
        src = Path(source).expanduser().resolve()
        if not src.is_dir():
            console.print(f"[bold red]✖ Path does not exist or is not a directory: {src}[/bold red]")
            raise typer.Exit(1)

        manifest = _read_manifest(src)
        if manifest is None:
            console.print(f"[bold red]✖ {src} has no valid plugin.toml — is this a rudra plugin?[/bold red]")
            raise typer.Exit(1)

        slug = name or (src.name if src.name.startswith("rudra-") else f"rudra-{manifest.name}")
        dest = PLUGINS_DIR / slug

        if dest.exists() and not force:
            console.print(f"[yellow]Plugin '{manifest.name}' is already installed at {dest}[/yellow]")
            console.print(f"[dim]Use --force to reinstall, or: rudra plugin update {manifest.name}[/dim]")
            raise typer.Exit(0)

        if dest.exists() and force:
            shutil.rmtree(dest)

        shutil.copytree(src, dest)
        _post_install(dest, manifest, no_deps)
        return

    # ── 2. Git URL install ────────────────────────────────────────────────────
    if _is_git_url(source):
        _require_git()
        slug = name or Path(source.rstrip("/")).stem
        if not slug.startswith("rudra-"):
            slug = f"rudra-{slug}"
        dest = PLUGINS_DIR / slug

        if dest.exists() and not force:
            console.print(f"[yellow]A plugin is already installed at {dest}.[/yellow]")
            console.print(f"[dim]Use --force to reinstall, or: rudra plugin update {slug.removeprefix('rudra-')}[/dim]")
            raise typer.Exit(0)

        if dest.exists() and force:
            shutil.rmtree(dest)

        console.print(f"[bold cyan]⬇  Cloning {source}...[/bold cyan]")
        if not _git_clone(source, dest):
            raise typer.Exit(1)

        manifest = _read_manifest(dest)
        if manifest is None:
            console.print("[bold red]✖ Cloned repo has no valid plugin.toml — removing.[/bold red]")
            shutil.rmtree(dest, ignore_errors=True)
            raise typer.Exit(1)

        _post_install(dest, manifest, no_deps)
        return

    # ── 3. Short name install ─────────────────────────────────────────────────
    # Short name means: install from the official rudra-plugins monorepo.
    # We do NOT need a hard-coded list of plugin names. We simply:
    #   a. Try to sparse-checkout rudra-<name>/ from the monorepo directly.
    #   b. After cloning, read plugin.toml — name, version, commands all come from there.
    #   c. If sparse checkout fails the subdirectory simply won't exist and we give a clear error.

    plugin_name = source.removeprefix("rudra-")
    slug = f"rudra-{plugin_name}"
    dest = PLUGINS_DIR / slug

    if dest.exists() and not force:
        console.print(f"[yellow]Plugin '{plugin_name}' is already installed.[/yellow]")
        console.print(f"[dim]Use --force to reinstall, or: rudra plugin update {plugin_name}[/dim]")
        raise typer.Exit(0)

    if dest.exists() and force:
        shutil.rmtree(dest)

    # ── a. Try local monorepo mirrors first (fast, no network) ────────────────
    LOCAL_MIRRORS = [
        Path.home() / "mystery/projects/python_projects/rudra/rudra-plugins-repo" / slug,
        Path.home() / ".rudra" / "plugins-repo" / slug,
        Path.cwd() / "rudra-plugins-repo" / slug,
        Path.cwd() / slug,
    ]
    for mirror in LOCAL_MIRRORS:
        if mirror.is_dir() and (mirror / "plugin.toml").exists():
            console.print(f"[bold cyan]📦 Found local mirror at {mirror}[/bold cyan]")
            manifest = _read_manifest(mirror)
            if manifest:
                shutil.copytree(mirror, dest)
                _post_install(dest, manifest, no_deps)
                return
            shutil.rmtree(dest, ignore_errors=True)  # bad mirror, keep trying

    # ── b. Try optional official index (for description/meta, not required) ───
    index = _fetch_official_index()
    if index is not None:
        available = index.get("plugins", {})
        if available and plugin_name not in available:
            console.print(f"[bold red]✖ No official plugin named '{plugin_name}'.[/bold red]")
            names = ", ".join(sorted(available.keys()))
            if names:
                console.print(f"[dim]Available: {names}[/dim]")
            console.print(f"[dim]Browse all: {OFFICIAL_REPO}[/dim]")
            console.print(f"[dim]Or install directly: rudra plugin install https://github.com/you/rudra-{plugin_name}[/dim]")
            raise typer.Exit(1)
        if available and plugin_name in available:
            meta = available[plugin_name]
            console.print(f"  [dim]{meta.get('description', '')}[/dim]")

    # ── c. Download from official monorepo — reads plugin.toml after ──────────
    console.print(f"[bold cyan]⬇  Installing rudra-{plugin_name} from the official repo...[/bold cyan]")
    installed = False
    if _have("git"):
        installed = _git_sparse_clone(OFFICIAL_REPO, slug, dest)
    else:
        console.print("[yellow]git is not installed on PATH. Attempting direct zip archive download...[/yellow]")
        installed = _download_plugin_zip(slug, dest)

    if not installed:
        if not _have("git"):
            _require_git()
        if not dest.exists() or not (dest / "plugin.toml").exists():
            shutil.rmtree(dest, ignore_errors=True)
            console.print(f"\n[bold red]✖ Plugin 'rudra-{plugin_name}' was not found in the official repo.[/bold red]")
            console.print(f"[dim]To install a 3rd-party plugin, provide the full git URL:[/dim]")
            console.print(f"  rudra plugin install https://github.com/you/rudra-{plugin_name}")
        raise typer.Exit(1)

    manifest = _read_manifest(dest)
    if manifest is None:
        console.print("[bold red]✖ Plugin installed but plugin.toml is missing or invalid.[/bold red]")
        raise typer.Exit(1)

    _post_install(dest, manifest, no_deps)


def _post_install(dest: Path, manifest: "PluginManifest", no_deps: bool) -> None:
    """Run post-install steps: deps, import verification, and success summary."""

    # ── 1. Install pip dependencies ───────────────────────────────────────────
    req_file = dest / "requirements.txt"
    if req_file.exists() and not no_deps:
        console.print(f"[bold cyan]📦 Installing pip dependencies from requirements.txt...[/bold cyan]")
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", str(req_file), "--quiet"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode == 0:
            console.print(f"[green]✓ Dependencies installed.[/green]")
        else:
            console.print(f"[yellow]⚠ Dependency install had issues (non-fatal):[/yellow]")
            console.print(f"[dim]{result.stderr.strip()[:400]}[/dim]")
    elif req_file.exists() and no_deps:
        console.print(f"[dim]⏭ Skipping requirements.txt (--no-deps).[/dim]")

    # ── 2. Add plugin path to sys.path for import verification ───────────────
    if str(dest) not in sys.path:
        sys.path.insert(0, str(dest))

    # ── 3. Verify the plugin actually imports and has a register() hook ───────
    pkg_name = manifest.name.replace("-", "_")
    # Try both: rudra_<name> and <name> as Python package names
    import_ok = False
    import_error = ""
    for candidate in [f"rudra_{pkg_name}", pkg_name]:
        try:
            spec = importlib.util.spec_from_file_location(
                candidate,
                dest / candidate / "__init__.py",
            )
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)  # type: ignore[union-attr]
                if hasattr(mod, "register") and callable(mod.register):
                    import_ok = True
                    break
        except Exception as e:
            import_error = str(e)

    # ── 4. Print success summary ──────────────────────────────────────────────
    cmds_str = ", ".join(f"[bold]rudra {c}[/bold]" for c in manifest.commands) if manifest.commands else "—"
    th = _t()

    console.print()
    console.print(
        Panel(
            f"[bold {th.success}]✓ Plugin installed successfully![/bold {th.success}]\n\n"
            f"  [bold]Name:[/bold]      {manifest.name}\n"
            f"  [bold]Version:[/bold]   {manifest.version}\n"
            f"  [bold]Description:[/bold] {manifest.description}\n"
            f"  [bold]Author:[/bold]    {manifest.author}\n"
            f"  [bold]Commands:[/bold]  {cmds_str}\n"
            f"  [bold]Install path:[/bold] {dest}\n"
            + (f"\n  [{th.success}]✓ Import verified — plugin is healthy.[/{th.success}]" if import_ok
               else f"\n  [{th.warning}]⚠ Could not verify import: {import_error[:120]}[/{th.warning}]"),
            title=f"[{th.primary}]{th.prompt_char} rudra plugin install[/{th.primary}]",
            border_style=th.success if import_ok else th.warning,
        )
    )

    if not import_ok:
        console.print("[dim]The plugin may still work at runtime if its dependencies are installed.[/dim]")

    console.print()
    console.print(f"[{th.dim}]The plugin's commands are active immediately on the next rudra invocation.[/{th.dim}]")
    console.print(f"[{th.dim}]Try: rudra {manifest.commands[0]} --help[/{th.dim}]" if manifest.commands else "")





@app.command()
def remove(
    name: str = typer.Argument(..., help="Plugin short name, e.g. 'backup' or 'rudra-backup'."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation."),
):
    """Uninstall an installed plugin."""
    plugin_name = name.removeprefix("rudra-")
    dest = _plugin_dir(plugin_name)

    if not dest.exists():
        console.print(f"[bold red]Plugin '{plugin_name}' is not installed.[/bold red]")
        raise typer.Exit(1)

    manifest = _read_manifest(dest)
    display = manifest.name if manifest else plugin_name

    if not yes:
        ok = typer.confirm(f"Remove plugin '{display}' from {dest}?", default=False)
        if not ok:
            console.print("[yellow]Aborted.[/yellow]")
            raise typer.Exit(0)

    shutil.rmtree(dest)
    console.print(f"[bold green]✓[/bold green] Removed plugin [cyan]{display}[/cyan].")
    console.print("[dim]The plugin's commands will be gone on the next rudra invocation.[/dim]")


@app.command(name="list")
def list_plugins():
    """Show all installed plugins."""
    discovered = discover_plugins()
    loaded_names = {p.manifest.name for p in get_loaded_plugins()}

    if not discovered:
        console.print(f"[dim]No plugins installed. Install from {OFFICIAL_REPO} with:[/dim]")
        console.print("  rudra plugin install <name>")
        return

    th = _t()
    table = Table(title=f"[{th.table_header}]Installed plugins[/{th.table_header}]", show_lines=True, border_style=th.panel_border)
    table.add_column("Plugin", style=f"bold {th.primary}", no_wrap=True)
    table.add_column("Version", no_wrap=True)
    table.add_column("Status", no_wrap=True)
    table.add_column("Commands", style=th.dim)
    table.add_column("Description")

    for plugin_dir, manifest in discovered:
        if manifest.name in loaded_names:
            status = f"[{th.success}]active[/{th.success}]"
        else:
            status = f"[{th.error}]failed[/{th.error}]"

        cmds = ", ".join(manifest.commands) if manifest.commands else f"[{th.dim}]—[/{th.dim}]"
        table.add_row(manifest.name, manifest.version, status, cmds, manifest.description)

    console.print(table)


    failed = [m.name for _, m in discovered if m.name not in loaded_names]
    if failed:
        console.print(f"\n[yellow]{len(failed)} plugin(s) failed to load. Run [cyan]rudra plugin errors[/cyan] to see why.[/yellow]")


@app.command()
def update(
    name: Optional[str] = typer.Argument(None, help="Plugin to update (default: update all)."),
):
    """Pull the latest version of an installed plugin (requires git)."""
    _require_git()

    if name:
        plugin_name = name.removeprefix("rudra-")
        dest = _plugin_dir(plugin_name)
        if not dest.exists():
            console.print(f"[bold red]Plugin '{plugin_name}' is not installed.[/bold red]")
            raise typer.Exit(1)
        targets = [(dest, plugin_name)]
    else:
        discovered = discover_plugins()
        if not discovered:
            console.print("[dim]No plugins installed.[/dim]")
            return
        targets = [(d, m.name) for d, m in discovered]

    for dest, plugin_name in targets:
        git_dir = dest / ".git"
        if not git_dir.is_dir():
            console.print(f"[yellow]{plugin_name}: not a git repo, skipping.[/yellow]")
            console.print(f"[dim]  (installed from local path; update by re-installing)[/dim]")
            continue

        console.print(f"[bold cyan]Updating {plugin_name}...[/bold cyan]")
        if _git_pull(dest):
            manifest = _read_manifest(dest)
            ver = manifest.version if manifest else "?"
            console.print(f"[green]✓[/green] {plugin_name} → v{ver}")
        else:
            console.print(f"[red]✗[/red] {plugin_name}: update failed (see above)")

    console.print("\n[dim]Restart rudra for changes to take effect.[/dim]")


@app.command()
def info(
    name: str = typer.Argument(..., help="Plugin short name."),
):
    """Show detailed information about an installed plugin."""
    plugin_name = name.removeprefix("rudra-")
    dest = _plugin_dir(plugin_name)

    if not dest.exists():
        console.print(f"[bold red]Plugin '{plugin_name}' is not installed.[/bold red]")
        raise typer.Exit(1)

    manifest = _read_manifest(dest)
    if manifest is None:
        console.print(f"[bold red]Could not read plugin.toml for '{plugin_name}'.[/bold red]")
        raise typer.Exit(1)

    loaded_names = {p.manifest.name for p in get_loaded_plugins()}
    is_active = manifest.name in loaded_names
    th = _t()

    lines = [
        f"[bold {th.primary}]{manifest.name}[/bold {th.primary}]  v{manifest.version}",
        f"[{th.dim}]{manifest.description}[/{th.dim}]",
        "",
        f"Author:   {manifest.author}",
        f"License:  {manifest.license or '—'}",
        f"Homepage: {manifest.homepage or '—'}",
        f"Min rudra: {manifest.rudra_min}",
        f"Path:     {dest}",
        "",
        f"Commands: {', '.join(manifest.commands) if manifest.commands else '—'}",
        f"Status:   [{'bold ' + th.success if is_active else th.error}]{'active' if is_active else 'failed to load'}[/{'bold ' + th.success if is_active else th.error}]",
    ]

    console.print(Panel("\n".join(lines), title=f"[{th.primary}]Plugin: {manifest.name}[/{th.primary}]", border_style=th.panel_border))

    if not is_active:
        console.print(f"[{th.dim}]Check [bold]rudra plugin errors[/bold] for the failure reason.[/{th.dim}]")


@app.command()
def errors():
    """Show the plugin error log — broken or failed plugins."""
    if not ERROR_LOG.exists():
        console.print("[green]No plugin errors logged.[/green]")
        return

    content = ERROR_LOG.read_text().strip()
    if not content:
        console.print("[green]No plugin errors logged.[/green]")
        return

    console.print(Panel(content, title="[bold red]Plugin error log[/bold red]", border_style="red"))
    console.print(f"[dim]Log file: {ERROR_LOG}[/dim]")
    console.print(f"[dim]To clear: rm {ERROR_LOG}[/dim]")


@app.command()
def create(
    name: str = typer.Argument(..., help="Plugin short name, e.g. 'backup' (will create rudra-backup/)."),
    output_dir: str = typer.Option(".", "--output", "-o", help="Where to create the plugin directory."),
):
    """Scaffold a new plugin skeleton for developing your own plugin.

    Creates a rudra-<name>/ directory with the required structure:
      plugin.toml         — manifest
      <name>/__init__.py  — register(app) entry point
      <name>/commands.py  — your commands go here
      README.md           — documentation template

    Once done, install locally with:
      rudra plugin install ./rudra-<name>
    """
    plugin_name = name.removeprefix("rudra-")
    slug = f"rudra-{plugin_name}"
    pkg_name = plugin_name.replace("-", "_")
    dest = Path(output_dir).resolve() / slug

    if dest.exists():
        console.print(f"[bold red]{dest} already exists.[/bold red]")
        raise typer.Exit(1)

    dest.mkdir(parents=True)
    pkg_dir = dest / pkg_name
    pkg_dir.mkdir()

    # plugin.toml
    (dest / "plugin.toml").write_text(textwrap.dedent(f"""\
        [plugin]
        name        = "{plugin_name}"
        version     = "0.1.0"
        description = "A rudra plugin that does something useful"
        author      = "Your Name"
        rudra_min   = "0.1.0"
        homepage    = ""
        license     = "MIT"

        # List the top-level subcommand name(s) this plugin adds to rudra
        commands    = ["{plugin_name}"]
    """))

    # <name>/__init__.py — entry point
    (pkg_dir / "__init__.py").write_text(textwrap.dedent(f"""\
        \"\"\"{plugin_name} plugin for rudra.

        This file must expose a register(app) function. Rudra calls it at
        startup and passes its main Typer app so you can attach your commands.
        \"\"\"

        import typer
        from {pkg_name}.commands import app as {pkg_name}_app


        def register(app: typer.Typer) -> None:
            \"\"\"Called by rudra at startup. Attach your sub-app here.\"\"\"
            app.add_typer(
                {pkg_name}_app,
                name="{plugin_name}",
                help="(describe your plugin here)",
            )
    """))

    # <name>/commands.py — where actual commands live
    (pkg_dir / "commands.py").write_text(textwrap.dedent(f"""\
        \"\"\"{plugin_name} commands.

        Add your @app.command() functions here. They will be available as:
          rudra {plugin_name} <command>
        \"\"\"

        import typer
        from rich.console import Console

        app = typer.Typer(help="(describe your plugin here)", no_args_is_help=True)
        console = Console()


        @app.command()
        def hello():
            \"\"\"A sample command — replace with your own.\"\"\"
            console.print("[bold green]Hello from the {plugin_name} plugin![/bold green]")
    """))

    # README.md
    (dest / "README.md").write_text(textwrap.dedent(f"""\
        # rudra-{plugin_name}

        A plugin for [rudra](https://github.com/Mystery3589/rudra).

        ## Install

        ```
        rudra plugin install https://github.com/you/{slug}
        # or, after cloning locally:
        rudra plugin install ./{slug}
        ```

        ## Commands

        ```
        rudra {plugin_name} --help
        ```

        ## Development

        Edit `{pkg_name}/commands.py` and reinstall:
        ```
        rudra plugin remove {plugin_name}
        rudra plugin install ./{slug}
        ```
    """))

    console.print(f"[bold green]✓[/bold green] Plugin skeleton created at [cyan]{dest}[/cyan]\n")
    console.print(f"[bold]Structure:[/bold]")
    console.print(f"  {slug}/")
    console.print(f"  ├── plugin.toml")
    console.print(f"  ├── README.md")
    console.print(f"  └── {pkg_name}/")
    console.print(f"      ├── __init__.py    ← register(app) lives here")
    console.print(f"      └── commands.py    ← your @app.command() functions")
    console.print(f"\n[dim]Edit the files, then install with:[/dim]")
    console.print(f"  rudra plugin install {dest}")


@app.command()
def browse():
    """Show available official plugins from the rudra-plugins repo."""
    console.print(f"[bold cyan]Fetching plugin index from {OFFICIAL_REPO}...[/bold cyan]")
    index = _fetch_official_index()

    if index is None:
        console.print(f"[yellow]Could not reach the plugin index. Browse manually:[/yellow]")
        console.print(f"  {OFFICIAL_REPO}")
        return

    available = index.get("plugins", {})
    if not available:
        console.print("[dim]No plugins listed in the index yet.[/dim]")
        return

    installed_dirs = {d.name for d in PLUGINS_DIR.iterdir()} if PLUGINS_DIR.is_dir() else set()
    th = _t()

    table = Table(
        title=f"[{th.table_header}]Official rudra plugins[/{th.table_header}]",
        show_lines=True,
        border_style=th.panel_border,
    )
    table.add_column("Name", style=f"bold {th.primary}", no_wrap=True)
    table.add_column("Version", no_wrap=True)
    table.add_column("Installed", no_wrap=True)
    table.add_column("Description")

    for pname, meta in sorted(available.items()):
        slug = f"rudra-{pname}"
        is_installed = slug in installed_dirs
        status = f"[{th.success}]✓[/{th.success}]" if is_installed else ""
        table.add_row(pname, meta.get("version", "?"), status, meta.get("description", ""))

    console.print(table)
    console.print(f"\n[{th.dim}]Install with: rudra plugin install <name>[/{th.dim}]")
    console.print(f"[{th.dim}]Full listing: {OFFICIAL_REPO}[/{th.dim}]")


@app.command()
def enable(
    name: str = typer.Argument(..., help="Plugin short name, e.g. 'theme' or 'rudra-theme'."),
):
    """Enable a previously disabled plugin."""
    from rudra.plugins.loader import set_plugin_enabled
    plugin_name = name.removeprefix("rudra-")
    dest = _plugin_dir(plugin_name)

    if not dest.exists():
        console.print(f"[bold red]Plugin '{plugin_name}' is not installed.[/bold red]")
        raise typer.Exit(1)

    set_plugin_enabled(plugin_name, True)
    console.print(f"[bold green]✓ Plugin '{plugin_name}' enabled.[/bold green]")
    console.print("[dim]The plugin will be active on next Rudra invocation.[/dim]")


@app.command()
def disable(
    name: str = typer.Argument(..., help="Plugin short name, e.g. 'theme' or 'rudra-theme'."),
):
    """Disable a plugin without uninstalling it."""
    from rudra.plugins.loader import set_plugin_enabled
    plugin_name = name.removeprefix("rudra-")
    dest = _plugin_dir(plugin_name)

    if not dest.exists():
        console.print(f"[bold red]Plugin '{plugin_name}' is not installed.[/bold red]")
        raise typer.Exit(1)

    set_plugin_enabled(plugin_name, False)
    console.print(f"[bold yellow]✓ Plugin '{plugin_name}' disabled.[/bold yellow]")
    console.print("[dim]The plugin's commands will be hidden until re-enabled with 'rudra plugin enable'.[/dim]")


@app.command()
def doctor(
    name: Optional[str] = typer.Option(None, "--plugin", "-p", help="Check a specific plugin only."),
):
    """Run diagnostics on installed plugins to verify syntax and health."""
    from rudra.plugins.loader import discover_plugins, get_disabled_plugins, _import_plugin

    plugins = discover_plugins()
    if not plugins:
        console.print("[yellow]No plugins installed.[/yellow]")
        return

    disabled = get_disabled_plugins()
    th = _t()
    table = Table(
        title=f"[{th.table_header}]Plugin Diagnostic Health Check[/{th.table_header}]",
        show_lines=True,
        border_style=th.panel_border,
    )
    table.add_column("Plugin", style=f"bold {th.primary}", no_wrap=True)
    table.add_column("Manifest", no_wrap=True)
    table.add_column("Import", no_wrap=True)
    table.add_column("Register Hook", no_wrap=True)
    table.add_column("Status", no_wrap=True)

    for pdir, manifest in plugins:
        if name and manifest.name != name and manifest.name.removeprefix("rudra-") != name:
            continue

        p_name = manifest.name
        is_disabled = p_name in disabled or p_name.removeprefix("rudra-") in disabled

        # 1. Manifest
        manifest_ok = f"[{th.success}]✓ OK[/{th.success}]"

        # 2. Import
        module = _import_plugin(pdir, manifest)
        import_ok = f"[{th.success}]✓ OK[/{th.success}]" if module else f"[bold {th.error}]✗ FAILED[/bold {th.error}]"

        # 3. Register Hook
        reg_ok = f"[{th.dim}]·[/{th.dim}]"
        if module:
            fn = getattr(module, "register", None)
            reg_ok = f"[{th.success}]✓ OK[/{th.success}]" if (fn and callable(fn)) else f"[bold {th.error}]✗ MISSING[/bold {th.error}]"

        status = (
            f"[{th.warning}]DISABLED[/{th.warning}]" if is_disabled
            else (f"[{th.success}]HEALTHY[/{th.success}]" if (module and reg_ok.startswith(f"[{th.success}]"))
                  else f"[{th.error}]ERROR[/{th.error}]")
        )
        table.add_row(p_name, manifest_ok, import_ok, reg_ok, status)

    console.print(table)
