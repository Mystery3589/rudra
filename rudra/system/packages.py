"""Package management commands.

Commands
────────
  update          Refresh package DBs (system + AUR)
  upgrade         Upgrade all packages (system + AUR)
  full-upgrade    Upgrade everything: system, AUR, universal (flatpak/snap/nix), language
  install         Install packages (system + AUR by default; --with for others)
  remove          Remove packages (system + AUR by default)
  search          Search for packages (system + AUR by default)
  info            Show details for a package
  list            List installed packages (optionally filter by term)
  owns            Which package owns a given file path
  check           List available updates without installing
  autoremove      Remove orphaned/unused packages
  managers        Table of all detected backends and their capabilities
"""

import json
import platform
import time
from pathlib import Path
from typing import Annotated, Callable, Optional

import typer
from rich.panel import Panel
from rich.table import Table

from rudra.pkgmanagers import (
    Backend,
    all_backends,
    available_backends,
    language_backends,
    system_and_aur,
    universal_backends,
)
from rudra.shell import capture, have, run
from rudra.system.install_progress import run_with_progress
from rudra.system._app import app, console
from rudra.system.backends import with_option, choose_backends


def _t():
    try:
        from rudra.theme import get_current_theme
        return get_current_theme()
    except Exception:
        from rudra.theme import ThemeConfig
        return ThemeConfig()


_PKG_HISTORY_FILE = Path.home() / ".rudra" / "packages" / "history.json"


def _log_package_history(action: str, packages: list[str], backend: str, success: bool = True) -> None:
    """Record package operations to ~/.rudra/packages/history.json."""
    try:
        _PKG_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        history: list[dict] = []
        if _PKG_HISTORY_FILE.exists():
            try:
                history = json.loads(_PKG_HISTORY_FILE.read_text(encoding="utf-8"))
            except Exception:
                history = []
        history.append({
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "action": action,
            "packages": packages,
            "backend": backend,
            "success": success,
        })
        _PKG_HISTORY_FILE.write_text(json.dumps(history[-500:], indent=2), encoding="utf-8")
    except Exception:
        pass


# ── Helpers ──────────────────────────────────────────────────────────────────

def _run_op(backends: list[Backend], op_name: str, get_cmd: Callable[[Backend], list[str] | None], label_fn: Callable[[Backend], str]) -> None:
    """Run an operation across a list of backends, skipping those that don't support it."""
    for b in backends:
        cmd = get_cmd(b)
        if cmd is None:
            console.print(f"[dim]{b.name}: no {op_name} command.[/dim]")
            continue
        run(cmd, label_fn(b), operation=op_name)


# ── Autoremove specialisation ─────────────────────────────────────────────────

def _autoremove_pacman_like(b: Backend) -> None:
    """pacman/yay/paru: orphans need a subshell expansion."""
    rc, orphans = capture(["bash", "-c", "pacman -Qtdq"])
    if not orphans.strip():
        console.print(f"[dim]{b.name}: no orphaned packages.[/dim]")
        return
    run(f"sudo pacman -Rns $(pacman -Qtdq)", f"Removing orphans ({b.name})", shell=True, heal=False)


def _autoremove_zypper(b: Backend) -> None:
    """zypper lists orphans but can't autoremove; show list and hint."""
    console.print("[bold yellow]zypper: listing orphaned packages (manual removal required):[/bold yellow]")
    run(["zypper", "packages", "--orphaned"], "Orphaned packages (zypper)", operation="list")
    console.print("[dim]Remove them with: rudra system remove <pkg> --with zypper[/dim]")


_AUTOREMOVE_DISPATCH: dict[str, Callable[[Backend], None]] = {
    "pacman": _autoremove_pacman_like,
    "yay":    _autoremove_pacman_like,
    "paru":   _autoremove_pacman_like,
    "zypper": _autoremove_zypper,
}


def _do_autoremove(b: Backend) -> None:
    handler = _AUTOREMOVE_DISPATCH.get(b.name)
    if handler:
        handler(b)
    elif b.autoremove:
        run(b.autoremove, f"Removing unused packages ({b.name})", operation="autoremove")
    else:
        console.print(f"[dim]{b.name}: no autoremove step.[/dim]")


# ── Commands ──────────────────────────────────────────────────────────────────

@app.command()
def update(with_: Annotated[Optional[str], with_option()] = None):
    """Refresh package databases (system + AUR)."""
    sysaur = system_and_aur(available_backends(probe=False))
    chosen = choose_backends(sysaur, with_, "update")
    for b in chosen:
        if b.update:
            run(b.update, f"Updating package database ({b.name})", operation="update")
        else:
            console.print(f"[dim]{b.name}: no separate update step.[/dim]")


@app.command()
def upgrade(
    with_: Annotated[Optional[str], with_option()] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Automatic yes to prompts / non-interactive mode.")] = False,
):
    """Upgrade all packages (system + AUR) with live interactive output. Refreshes DBs first."""
    sysaur = system_and_aur(available_backends(probe=False))
    chosen = choose_backends(sysaur, with_, "upgrade")
    for b in chosen:
        if b.update:
            run(b.update, f"Refreshing databases ({b.name})", operation="update", interactive=True)
        cmd = list(b.upgrade) if b.upgrade else []
        if yes and cmd:
            if b.name in ("pacman", "paru", "yay", "trizen", "pikaur"):
                if "--noconfirm" not in cmd:
                    cmd.append("--noconfirm")
            elif b.name in ("apt", "apt-get", "dnf", "dnf5", "yum", "zypper", "flatpak"):
                if "-y" not in cmd and "--yes" not in cmd:
                    cmd.append("-y")
        if cmd:
            run(cmd, f"Upgrading packages ({b.name})", operation="upgrade", interactive=True)
            _log_package_history("upgrade", ["all"], b.name, True)


@app.command()
def full_upgrade(
    with_: Annotated[Optional[str], with_option()] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Automatic yes to prompts / non-interactive mode.")] = False,
    include_language: bool = typer.Option(False, "--language", "-l", help="Also upgrade language-scoped packages (pip, cargo, gem, npm -g)."),
    skip_universal: bool = typer.Option(False, "--no-universal", help="Skip flatpak/snap/nix."),
):
    """Upgrade everything: system, AUR, universal, and optionally language packages with live interactive output."""
    backends = available_backends(probe=False)
    sysaur = system_and_aur(backends)

    # System + AUR — respects --with
    chosen = choose_backends(sysaur, with_, "full-upgrade") if with_ else sysaur
    for b in chosen:
        if b.update:
            run(b.update, f"Refreshing databases ({b.name})", operation="update", interactive=True)
        cmd = list(b.upgrade) if b.upgrade else []
        if yes and cmd:
            if b.name in ("pacman", "paru", "yay", "trizen", "pikaur"):
                if "--noconfirm" not in cmd:
                    cmd.append("--noconfirm")
            elif b.name in ("apt", "apt-get", "dnf", "dnf5", "yum", "zypper", "flatpak"):
                if "-y" not in cmd and "--yes" not in cmd:
                    cmd.append("-y")
        if cmd:
            run(cmd, f"Upgrading packages ({b.name})", operation="upgrade", interactive=True)
            _log_package_history("full-upgrade", ["all"], b.name, True)

    # Universal — always included unless explicitly skipped
    if not skip_universal:
        for b in universal_backends(backends):
            if b.update:
                run(b.update, f"Refreshing ({b.name})", operation="update", interactive=True)
            if b.upgrade:
                run(b.upgrade, f"Upgrading ({b.name})", operation="upgrade", interactive=True)
                _log_package_history("full-upgrade", ["universal"], b.name, True)

    # Language — opt-in
    if include_language:
        for b in language_backends(backends):
            if b.upgrade:
                run(b.upgrade, f"Upgrading global packages ({b.name})", operation="upgrade", interactive=True)
                _log_package_history("full-upgrade", ["language"], b.name, True)
            else:
                console.print(f"[dim]{b.name}: no bulk upgrade command.[/dim]")


@app.command()
def autoremove(with_: Annotated[Optional[str], with_option()] = None):
    """Remove unused/orphaned packages."""
    backends = system_and_aur(available_backends(probe=False))
    chosen = choose_backends(backends, with_, "autoremove")
    for b in chosen:
        _do_autoremove(b)


def _run_install_cmd(
    backend: Backend,
    packages: list[str],
    theme: Optional[str] = None,
    yes: bool = False,
) -> None:
    """Execute installation with direct live terminal streaming by default, or themed progress if requested."""
    if backend.install is None:
        console.print(f"[dim]{backend.name}: no install command.[/dim]")
        return

    cmd = backend.install(packages)
    if yes:
        if backend.name in ("pacman", "paru", "yay", "trizen", "pikaur"):
            if "--noconfirm" not in cmd:
                cmd.append("--noconfirm")
        elif backend.name in ("apt", "apt-get", "dnf", "dnf5", "yum", "zypper", "flatpak"):
            if "-y" not in cmd and "--yes" not in cmd:
                cmd.append("-y")

    if theme is not None:
        run_with_progress(
            cmd,
            backend=backend.name,
            description=f"Installing via {backend.name}: {', '.join(packages)}",
            theme=theme,
        )
    else:
        run(
            cmd,
            f"Installing via {backend.name}: {', '.join(packages)}",
            operation="install",
            interactive=True,
        )

    _log_package_history("install", packages, backend.name, True)


@app.command()
def install(
    packages: Annotated[Optional[list[str]], typer.Argument(help="Package name(s) to install.")] = None,
    with_: Annotated[Optional[str], with_option()] = None,
    smart: Annotated[bool, typer.Option("--smart/--no-smart", help="Auto-detect the best backend (PyPI/crates.io/flatpak heuristics). Use --no-smart to skip and fall back to the system package manager prompt.")] = True,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Automatic yes to prompts / non-interactive mode.")] = False,
    theme: Annotated[Optional[str], typer.Option("--theme", "-t", help="Progress bar theme: default, silly, sarcastic, dramatic, rpg")] = None,
    set_theme: Annotated[Optional[str], typer.Option("--set-theme", help="Persist a theme to ~/.rudra/config.toml as your default, then exit.")] = None,
):
    """Install one or more packages.

    Streams live terminal output natively (preserving colors, download bars,
    sudo prompts, and AUR compilation).

    Without --with, rudra queries PyPI, crates.io, and flatpak heuristics to
    pick the most appropriate backend and tells you why before installing.
    Use --with <backend> to override everything, or --no-smart to disable
    auto-detection and fall back to the default system-manager prompt.

    Set a persistent theme:
      rudra install --set-theme rpg

    ...or by hand in ~/.rudra/config.toml:
      [install]
      theme = "rpg"   # or: silly, sarcastic, dramatic, default
    """
    if set_theme is not None:
        from rudra.system.progress_themes import save_theme_to_config
        try:
            save_theme_to_config(set_theme)
        except ValueError as e:
            console.print(f"[bold red]{e}[/bold red]")
            raise typer.Exit(1)
        console.print(f"[bold green]Default theme set to '{set_theme.lower()}'[/bold green] [dim](~/.rudra/config.toml)[/dim]")
        raise typer.Exit(0)

    if not packages:
        from rudra.system.progress_themes import ALL_THEMES
        console.print("[bold]Available progress themes:[/bold]")
        for name, t in ALL_THEMES.items():
            console.print(f"  [cyan]{name:12}[/cyan] {t.label}")
        console.print("\nUsage: rudra install <pkg> --theme <name>")
        console.print('Persist: add [install] theme = "<name>" to ~/.rudra/config.toml')
        raise typer.Exit(0)
    all_b = available_backends(probe=False)

    # --with always overrides everything — bypass smart selection entirely
    if with_:
        if with_.lower() not in [b.name for b in system_and_aur(all_b)] + ["all"]:
            candidates = [b for b in all_b.values() if b.name == with_.lower()]
            if not candidates:
                console.print(f"[bold red]No backend named '{with_}' detected.[/bold red]")
                raise typer.Exit(1)
            chosen = candidates
        else:
            sysaur = system_and_aur(all_b)
            chosen = choose_backends(sysaur, with_, "install")

        failed: list[str] = []
        for b in chosen:
            try:
                _run_install_cmd(b, packages, theme=theme, yes=yes)
            except typer.Exit:
                failed.append(b.name)
        if failed:
            console.print(f"\n[bold red]Failed via: {', '.join(failed)}[/bold red]")
            raise typer.Exit(1)
        return

    # Smart backend selection
    if smart:
        from rudra.system.smart_install import (
            suggest_backends,
            print_suggestion_panel,
            pick_backend_for_package,
        )
        available_names = list(all_b.keys())
        sysaur = system_and_aur(all_b)
        system_fallback = sysaur[0].name if sysaur else "pacman"

        console.print("[bold cyan]Checking package registries...[/bold cyan]")
        suggestions_map = suggest_backends(packages, available_names, all_b)

        for pkg in packages:
            suggestions = suggestions_map.get(pkg, [])
            chosen_suggestion = pick_backend_for_package(pkg, suggestions, system_fallback)

            if chosen_suggestion is None:
                continue

            print_suggestion_panel(pkg, suggestions, chosen_suggestion)

            backend_name = chosen_suggestion.backend
            b = all_b.get(backend_name)

            if b is None:
                console.print(f"[bold red]Backend '{backend_name}' not available on this system.[/bold red]")
                continue

            _run_install_cmd(b, [pkg], theme=theme, yes=yes)
        return

    # --no-smart: original behaviour
    sysaur = system_and_aur(all_b)
    chosen = choose_backends(sysaur, None, "install")
    for b in chosen:
        _run_install_cmd(b, packages, theme=theme, yes=yes)


@app.command()
def remove(
    packages: list[str],
    with_: Annotated[Optional[str], with_option()] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Automatic yes to prompts / non-interactive mode.")] = False,
):
    """Remove one or more packages with live interactive output."""
    all_b = available_backends(probe=False)
    if with_ and with_.lower() not in [b.name for b in system_and_aur(all_b)] + ["all"]:
        candidates = [b for b in all_b.values() if b.name == with_.lower()]
        if not candidates:
            console.print(f"[bold red]No backend named '{with_}' detected.[/bold red]")
            raise typer.Exit(1)
        chosen = candidates
    else:
        chosen = choose_backends(system_and_aur(all_b), with_, "remove")

    for b in chosen:
        if b.remove is None:
            console.print(f"[dim]{b.name}: no remove command.[/dim]")
            continue
        cmd = b.remove(packages)
        if yes:
            if b.name in ("pacman", "paru", "yay", "trizen", "pikaur"):
                if "--noconfirm" not in cmd:
                    cmd.append("--noconfirm")
            elif b.name in ("apt", "apt-get", "dnf", "dnf5", "yum", "zypper", "flatpak"):
                if "-y" not in cmd and "--yes" not in cmd:
                    cmd.append("-y")
        run(cmd, f"Removing via {b.name}: {', '.join(packages)}", operation="remove", interactive=True)
        _log_package_history("remove", packages, b.name, True)


@app.command()
def search(
    term: str,
    with_: Annotated[Optional[str], with_option()] = None,
    all_managers: bool = typer.Option(False, "--all", "-a", help="Search across all detected backends (system, universal, language)."),
):
    """Search for a package by name or keyword.

    Defaults to system + AUR only. Pass --all to search flatpak, snap, pip, etc. too.
    """
    backends = available_backends(probe=False)
    if all_managers:
        candidates = all_backends(backends)
    else:
        candidates = system_and_aur(backends)

    chosen = choose_backends(candidates, with_, "search")
    for b in chosen:
        if b.search:
            run(b.search(term), f"Searching {b.name} for '{term}'", operation="search")
        else:
            console.print(f"[dim]{b.name}: search not supported.[/dim]")


@app.command()
def info(
    package: str,
    with_: Annotated[Optional[str], with_option()] = None,
):
    """Show detailed information about an installed or available package."""
    backends = available_backends(probe=False)
    sysaur = system_and_aur(backends)
    chosen = choose_backends(sysaur, with_, "info")
    for b in chosen:
        if b.info:
            run(b.info(package), f"Package info ({b.name}): {package}", operation="info")
        else:
            console.print(f"[dim]{b.name}: info not supported.[/dim]")


@app.command(name="list")
def list_installed(
    term: Optional[str] = typer.Argument(None, help="Optional filter substring — only show packages matching this."),
    with_: Annotated[Optional[str], with_option()] = None,
    universal: bool = typer.Option(False, "--universal", "-u", help="Also list universal packages (flatpak, snap, nix)."),
    language: bool = typer.Option(False, "--language", "-l", help="Also list language-scoped packages (pip, cargo, gem, npm -g)."),
):
    """List installed packages. Optionally filter by a search term."""
    backends = available_backends(probe=False)
    candidates = system_and_aur(backends)
    if universal:
        candidates += universal_backends(backends)
    if language:
        candidates += language_backends(backends)

    chosen = choose_backends(candidates, with_, "list")
    for b in chosen:
        if b.list_installed is None:
            console.print(f"[dim]{b.name}: list not supported.[/dim]")
            continue
        if term:
            # Pipe through grep for inline filtering
            cmd_str = " ".join(b.list_installed) + f" | grep -i {term}"
            run(cmd_str, f"Installed packages ({b.name}) matching '{term}'", shell=True, heal=False)
        else:
            run(b.list_installed, f"Installed packages ({b.name})", operation="list_installed")


@app.command()
def owns(
    path: str,
    with_: Annotated[Optional[str], with_option()] = None,
):
    """Find which package owns a given file path.

    Example: rudra system owns /usr/bin/ffmpeg
    """
    backends = available_backends(probe=False)
    sysaur = system_and_aur(backends)
    chosen = choose_backends(sysaur, with_, "owns")
    for b in chosen:
        if b.owns:
            run(b.owns(path), f"File ownership lookup ({b.name}): {path}", operation="owns")
        else:
            console.print(f"[dim]{b.name}: owns/file-query not supported.[/dim]")


@app.command()
def check(
    with_: Annotated[Optional[str], with_option()] = None,
    universal: bool = typer.Option(False, "--universal", "-u", help="Also check universal backends (flatpak, snap, nix)."),
    language: bool = typer.Option(False, "--language", "-l", help="Also check language-scoped backends (pip, cargo, gem)."),
):
    """List available updates without installing anything."""
    backends = available_backends(probe=False)
    candidates = system_and_aur(backends)
    if universal:
        candidates += universal_backends(backends)
    if language:
        candidates += language_backends(backends)

    chosen = choose_backends(candidates, with_, "check")
    found_any = False
    for b in chosen:
        if b.check_updates is None:
            console.print(f"[dim]{b.name}: check-updates not supported.[/dim]")
            continue
        run(b.check_updates, f"Available updates ({b.name})", check=False, operation="check_updates")  # check-update returns 100 on DNF when updates exist
        found_any = True

    if not found_any:
        console.print("[yellow]No backends with update-check support detected.[/yellow]")


@app.command()
def managers(
    kind: Optional[str] = typer.Option(None, "--kind", "-k", help="Filter by kind: system, aur, universal, language"),
    no_probe: bool = typer.Option(False, "--no-probe", help="Skip PATH scanning for unknown package managers (faster)."),
):
    """Show all detected package managers and their supported operations.

    Scans PATH for any binary that looks like a package manager, including ones
    rudra doesn't know about yet. Pass --no-probe to skip that scan.
    """
    backends = available_backends(probe=not no_probe)
    if not backends:
        console.print("[yellow]No supported package managers detected.[/yellow]")
        return

    filtered = {n: b for n, b in backends.items() if not kind or b.kind == kind}
    if not filtered:
        console.print(f"[yellow]No backends of kind '{kind}' detected.[/yellow]")
        return

    ops = ["update", "upgrade", "install", "remove", "search", "autoremove",
           "check_updates", "list_installed", "info", "owns"]
    op_labels = ["update", "upgrade", "install", "remove", "search", "autoremove",
                 "check", "list", "info", "owns"]

    KIND_COLORS = {"system": "green", "aur": "magenta", "universal": "cyan", "language": "yellow"}

    th = _t()
    table = Table(
        title=f"[{th.table_header}]{th.prompt_char} Detected package managers[/{th.table_header}]",
        show_lines=True,
        border_style=th.panel_border,
    )
    table.add_column("Backend", style=f"bold {th.primary}", no_wrap=True)
    table.add_column("Kind", no_wrap=True)
    table.add_column("Notes", style=th.dim)
    for label in op_labels:
        table.add_column(label, justify="center", no_wrap=True)

    discovered_count = 0
    for name, b in filtered.items():
        kind_color = KIND_COLORS.get(b.kind, "white")
        kind_cell = f"[{kind_color}]{b.kind}[/{kind_color}]"
        op_cells = []
        for op in ops:
            val = getattr(b, op)
            op_cells.append(f"[{th.success}]✓[/{th.success}]" if val is not None else f"[{th.dim}]·[/{th.dim}]")
        name_cell = f"[{th.dim}]{name} ?[/{th.dim}]" if getattr(b, "discovered", False) else name
        table.add_row(name_cell, kind_cell, b.notes, *op_cells)
        if getattr(b, "discovered", False):
            discovered_count += 1

    console.print(table)
    summary = f"{len(filtered)} backend(s) detected"
    if discovered_count:
        summary += f" ({discovered_count} discovered by PATH scan — commands are best-guess)"
    console.print(f"\n[dim]{summary}. Use --kind system/aur/universal/language to filter.[/dim]")
    if discovered_count:
        console.print("[dim]Discovered backends are marked with '?'. Commands may need adjustment.[/dim]")


# ── Healing management commands ───────────────────────────────────────────────

@app.command(name="fix")
def fix_command(
    tool: str = typer.Argument(..., help="Binary name, e.g. 'apt', 'dnf', 'flatpak'"),
    operation: str = typer.Argument(..., help="Operation: install, remove, update, upgrade, search, info, list, owns, autoremove, check_updates"),
    command: str = typer.Argument(..., help="The correct command to use, quoted. e.g. \"sudo apt install -y\""),
    version: Optional[str] = typer.Option(None, "--version", "-v", help="Pin to a specific version (default: autodetect installed version)"),
):
    """Manually pin a corrected command for a tool + operation.

    Use this when auto-healing couldn't find the right syntax and you know
    what the correct command is. The fix is cached and used automatically
    on all future runs until the tool is upgraded to a new version.

    Example:
      rudra system fix dnf upgrade "sudo dnf5 upgrade -y"
      rudra system fix apt install "sudo nala install -y"
    """
    from rudra.heal import cache_fix
    import shlex
    cmd_list = shlex.split(command)
    cache_fix(tool, operation, cmd_list, version=version)
    console.print(
        f"[bold green]Pinned:[/bold green] {tool} {operation} → [cyan]{command}[/cyan]\n"
        f"[dim]This will be used automatically whenever rudra runs {tool} {operation}.[/dim]"
    )


@app.command(name="heal-cache")
def heal_cache(
    tool: Optional[str] = typer.Argument(None, help="Clear cache for one tool only (default: clear everything)"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation"),
):
    """Clear the syntax heal cache.

    Without arguments, clears all cached command fixes.
    Pass a tool name to clear only that tool's entries.

    The cache lives at ~/.rudra/syntax_cache.json.
    """
    from rudra.heal import clear_cache
    scope = f"'{tool}'" if tool else "all tools"
    if not yes:
        confirm = typer.confirm(f"Clear heal cache for {scope}?")
        if not confirm:
            console.print("[yellow]Aborted.[/yellow]")
            raise typer.Exit(0)
    count = clear_cache(tool)
    console.print(f"[bold green]Cleared {count} cache entry(s) for {scope}.[/bold green]")


@app.command(name="heal-show")
def heal_show():
    """Show all cached command syntax fixes.

    Displays the heal cache — every (tool, operation, version) entry that
    rudra has learned or that you've pinned with 'rudra system fix'.
    """
    from rudra.heal import show_cache
    show_cache()


# ── Package History & Snapshots ───────────────────────────────────────────────

@app.command(name="history")
def package_history(
    limit: Annotated[int, typer.Option("--limit", "-n", help="Number of history records to show.")] = 25,
):
    """Show history of packages installed, removed, or upgraded via Rudra."""
    if not _PKG_HISTORY_FILE.exists():
        console.print("[dim]No package history recorded yet.[/dim]")
        return

    try:
        data = json.loads(_PKG_HISTORY_FILE.read_text(encoding="utf-8"))
    except Exception:
        console.print("[red]Could not parse package history file.[/red]")
        return

    if not data:
        console.print("[dim]No package history recorded yet.[/dim]")
        return

    th = _t()
    table = Table(
        title=f"[{th.table_header}]{th.prompt_char} Rudra Package Operation History[/{th.table_header}]",
        show_lines=True,
        border_style=th.panel_border,
    )
    table.add_column("Timestamp", style=th.dim, no_wrap=True)
    table.add_column("Action", style=f"bold {th.primary}")
    table.add_column("Backend", style=th.secondary)
    table.add_column("Packages", style="white")

    ACTION_COLORS = {
        "install": f"[{th.success}]install[/{th.success}]",
        "remove": f"[{th.error}]remove[/{th.error}]",
        "upgrade": f"[{th.primary}]upgrade[/{th.primary}]",
        "autoremove": f"[{th.warning}]autoremove[/{th.warning}]",
    }

    for item in data[-limit:]:
        action_str = ACTION_COLORS.get(item.get("action", ""), item.get("action", ""))
        pkgs_str = ", ".join(item.get("packages", []))
        table.add_row(
            item.get("timestamp", "-"),
            action_str,
            item.get("backend", "-"),
            pkgs_str,
        )

    console.print(table)


@app.command(name="export")
def export_snapshot(
    output: Annotated[Optional[Path], typer.Option("--output", "-o", help="Target output JSON file path.")] = None,
):
    """Export an explicit package snapshot (native, AUR, flatpak, pipx) for backup & replication."""
    console.print("[bold cyan]Gathering installed packages snapshot...[/bold cyan]")

    explicit_pkgs = []
    if have("pacman"):
        rc, out = capture(["pacman", "-Qqe"])
        if rc == 0:
            explicit_pkgs = [p.strip() for p in out.splitlines() if p.strip()]
    elif have("apt-mark"):
        rc, out = capture(["apt-mark", "showmanual"])
        if rc == 0:
            explicit_pkgs = [p.strip() for p in out.splitlines() if p.strip()]
    elif have("dnf"):
        rc, out = capture(["dnf", "repoquery", "--userinstalled", "-q"])
        if rc == 0:
            explicit_pkgs = [p.strip() for p in out.splitlines() if p.strip()]

    flatpaks = []
    if have("flatpak"):
        rc, out = capture(["flatpak", "list", "--app", "--columns=application"])
        if rc == 0:
            flatpaks = [p.strip() for p in out.splitlines() if p.strip() and not p.startswith("Application")]

    pipx_apps = []
    if have("pipx"):
        rc, out = capture(["pipx", "list", "--short"])
        if rc == 0:
            pipx_apps = [p.split()[0].strip() for p in out.splitlines() if p.strip()]

    snapshot_data = {
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "hostname": platform.node(),
        "os": platform.system(),
        "package_manager": "pacman" if have("pacman") else "apt" if have("apt") else "dnf" if have("dnf") else "unknown",
        "system_packages": explicit_pkgs,
        "flatpaks": flatpaks,
        "pipx": pipx_apps,
    }

    if output is None:
        snapshots_dir = Path.home() / ".rudra" / "packages" / "snapshots"
        snapshots_dir.mkdir(parents=True, exist_ok=True)
        date_str = time.strftime("%Y%m%d_%H%M%S")
        output = snapshots_dir / f"snapshot_{platform.node()}_{date_str}.json"

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(snapshot_data, indent=2), encoding="utf-8")

    console.print(
        Panel.fit(
            f"[bold green]✓ Package snapshot created successfully![/bold green]\n"
            f"[dim]File:[/dim] [cyan]{output}[/cyan]\n"
            f"[dim]Explicit System Packages:[/dim] [bold]{len(explicit_pkgs)}[/bold]\n"
            f"[dim]Flatpak Apps:[/dim] [bold]{len(flatpaks)}[/bold]\n"
            f"[dim]Pipx Tools:[/dim] [bold]{len(pipx_apps)}[/bold]\n\n"
            f"[dim]To restore on another machine, run:[/dim] [bold cyan]rudra import {output}[/bold cyan]",
            border_style="green",
        )
    )


@app.command(name="import")
def import_snapshot(
    snapshot_file: Annotated[Path, typer.Argument(help="Path to snapshot JSON file.")],
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip confirmation prompt.")] = False,
):
    """Import and install missing packages from a snapshot file."""
    if not snapshot_file.exists():
        console.print(f"[bold red]Snapshot file not found: {snapshot_file}[/bold red]")
        raise typer.Exit(1)

    try:
        data = json.loads(snapshot_file.read_text(encoding="utf-8"))
    except Exception as e:
        console.print(f"[bold red]Could not parse snapshot file: {e}[/bold red]")
        raise typer.Exit(1)

    pkgs = data.get("system_packages", [])
    flatpaks = data.get("flatpaks", [])
    pipx_apps = data.get("pipx", [])

    console.print(
        Panel.fit(
            f"[bold cyan]📦 Package Snapshot: {snapshot_file.name}[/bold cyan]\n"
            f"[dim]Created from:[/dim] {data.get('hostname', 'unknown')} on {data.get('created_at', 'unknown')}\n"
            f"[dim]System Packages to check:[/dim] {len(pkgs)}\n"
            f"[dim]Flatpak Apps:[/dim] {len(flatpaks)}\n"
            f"[dim]Pipx Apps:[/dim] {len(pipx_apps)}",
            border_style="cyan",
        )
    )

    if not yes:
        confirm = typer.confirm("Proceed with installing missing packages from snapshot?")
        if not confirm:
            console.print("[yellow]Aborted.[/yellow]")
            raise typer.Exit(0)

    if pkgs:
        all_b = available_backends(probe=False)
        sysaur = system_and_aur(all_b)
        if sysaur:
            b = sysaur[0]
            console.print(f"\n[bold cyan]Installing missing system packages via {b.name}...[/bold cyan]")
            if b.install:
                run_with_progress(b.install(pkgs), backend=b.name, description="Batch snapshot install")

    if flatpaks and have("flatpak"):
        console.print("\n[bold cyan]Installing Flatpak applications...[/bold cyan]")
        for fp in flatpaks:
            run(["flatpak", "install", "-y", fp], f"Flatpak install: {fp}")

    if pipx_apps and have("pipx"):
        console.print("\n[bold cyan]Installing Pipx applications...[/bold cyan]")
        for px in pipx_apps:
            run(["pipx", "install", px], f"Pipx install: {px}")

    console.print("\n[bold green]✓ Snapshot restore completed![/bold green]")


@app.command(name="clean")
def clean_caches():
    """Clean package manager download caches (pacman -Sc, apt clean, flatpak unused)."""
    from rudra.system.optimize import optimize_package_caches
    optimize_package_caches()
