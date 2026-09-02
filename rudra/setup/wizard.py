"""Main setup wizard: walks through all sections in order."""

import platform
import shutil
from datetime import datetime
from pathlib import Path

import typer

from rudra.setup._app import app, console
from rudra.setup.helpers import section_header, ok, warn, info
from rudra.shell import capture, have


def _system_check() -> dict:
    """Gather basic system info to display at the start and inform suggestions."""
    info: dict = {}
    info["os"] = platform.system()
    info["distro"] = ""
    info["pkg_manager"] = ""

    try:
        code, out = capture(["cat", "/etc/os-release"])
        for line in out.splitlines():
            if line.startswith("PRETTY_NAME="):
                info["distro"] = line.split("=", 1)[1].strip().strip('"')
    except Exception:
        pass

    for mgr in ("pacman", "apt", "dnf", "zypper"):
        if have(mgr):
            info["pkg_manager"] = mgr
            break

    info["shell"] = capture(["bash", "-c", "echo $SHELL"])[1].strip()
    info["user"] = capture(["whoami"])[1].strip()
    info["hostname"] = capture(["hostname"])[1].strip()
    info["display_server"] = "Wayland" if capture(["bash", "-c", "echo $WAYLAND_DISPLAY"])[1].strip() else "X11 / unknown"

    return info


@app.command()
def wizard(
    skip_check: bool = typer.Option(False, "--skip-check", help="Skip the system info display at the start."),
):
    """Interactive setup wizard for a fresh Linux install.

    Walks through: system check → shell → core tools → git config → editor →
    fonts → dev environment → desktop/WM → dotfiles → security → rudra config.

    Each section asks before doing anything — skip any section you don't need.
    """
    console.print()
    console.print("[bold green]Rudra Setup Wizard[/bold green]")
    console.print("[dim]Fresh Linux setup — walks through every part of your system.[/dim]")
    console.print("[dim]Each section will ask before doing anything.[/dim]")
    console.print()

    # ── System check ─────────────────────────────────────────────────────────
    if not skip_check:
        section_header("System", "Your current environment.")
        sysinfo = _system_check()
        console.print(f"  Distro:         {sysinfo.get('distro') or 'unknown'}")
        console.print(f"  Package mgr:    {sysinfo.get('pkg_manager') or 'none detected'}")
        console.print(f"  Shell:          {sysinfo.get('shell') or 'unknown'}")
        console.print(f"  User:           {sysinfo.get('user') or 'unknown'}")
        console.print(f"  Hostname:       {sysinfo.get('hostname') or 'unknown'}")
        console.print(f"  Display server: {sysinfo.get('display_server')}")
        console.print()

        if not sysinfo.get("pkg_manager"):
            warn(
                "No supported package manager detected (pacman/apt/dnf/zypper). "
                "Some sections that install packages will be skipped automatically."
            )
            console.print()

    # ── Sections ─────────────────────────────────────────────────────────────
    from rudra.setup import shell, tools, editor, fonts, dev, desktop, dotfiles, security, rudra_config

    sections = [
        ("Shell",           shell.setup_shell),
        ("Core Tools",      tools.setup_core_tools),
        ("Git Config",      tools.setup_git),
        ("Editor",          editor.setup_editor),
        ("Fonts",           fonts.setup_fonts),
        ("Dev Environment", dev.setup_dev),
        ("Desktop / WM",    desktop.setup_desktop),
        ("Dotfiles",        dotfiles.setup_dotfiles),
        ("Security",        security.setup_security),
        ("Rudra Config",    rudra_config.setup_rudra),
    ]

    completed: list[str] = []
    skipped: list[str] = []
    failed: list[tuple[str, str]] = []

    for name, fn in sections:
        try:
            fn()
            completed.append(name)
        except (typer.Exit, SystemExit):
            skipped.append(name)
        except KeyboardInterrupt:
            console.print("\n[yellow]Interrupted. Stopping setup.[/yellow]")
            break
        except EOFError:
            # Non-interactive context (piped stdin) — stop gracefully
            console.print("\n[yellow]Non-interactive input detected — stopping wizard.[/yellow]")
            console.print("[dim]Run 'rudra setup wizard' in an interactive terminal.[/dim]")
            break
        except Exception as e:
            console.print(f"\n[bold red]Error in {name}: {e}[/bold red]")
            failed.append((name, str(e)))
            try:
                if not typer.confirm("  Continue with the remaining sections?", default=True):
                    break
            except EOFError:
                break

    # ── Summary ──────────────────────────────────────────────────────────────
    console.print()
    console.print(f"[bold cyan]{'─' * 60}[/bold cyan]")
    console.print("[bold cyan]  Setup complete[/bold cyan]")
    console.print(f"[bold cyan]{'─' * 60}[/bold cyan]")
    console.print()

    if completed:
        console.print("[bold green]Completed:[/bold green]")
        for s in completed:
            console.print(f"  ✔  {s}")

    if skipped:
        console.print()
        console.print("[dim]Skipped:[/dim]")
        for s in skipped:
            console.print(f"  [dim]-  {s}[/dim]")

    if failed:
        console.print()
        console.print("[bold red]Failed:[/bold red]")
        for name, reason in failed:
            console.print(f"  [red]✘  {name}[/red]  [dim]({reason})[/dim]")

    console.print()
    console.print("[dim]Restart your shell (or open a new terminal) for all changes to take effect.[/dim]")
    console.print("[dim]Run 'rudra project list' to see your registered projects.[/dim]")
    console.print("[dim]Run 'rudra security scan' for a quick security score.[/dim]")
    console.print()


@app.command()
def section(
    name: str = typer.Argument(
        ...,
        help="Which section to run: shell / tools / git / editor / fonts / dev / desktop / dotfiles / security / rudra",
    ),
):
    """Run a single setup section instead of the full wizard.

    Useful for re-running just one part (e.g. 'rudra setup section dotfiles')
    without going through the whole wizard again.
    """
    from rudra.setup import shell, tools, editor, fonts, dev, desktop, dotfiles, security, rudra_config

    handlers = {
        "shell":    shell.setup_shell,
        "tools":    tools.setup_core_tools,
        "git":      tools.setup_git,
        "editor":   editor.setup_editor,
        "fonts":    fonts.setup_fonts,
        "dev":      dev.setup_dev,
        "desktop":  desktop.setup_desktop,
        "dotfiles": dotfiles.setup_dotfiles,
        "security": security.setup_security,
        "rudra":    rudra_config.setup_rudra,
    }

    fn = handlers.get(name.lower())
    if fn is None:
        console.print(f"[bold red]Unknown section '{name}'.[/bold red]")
        console.print(f"Available: {', '.join(handlers)}")
        raise typer.Exit(1)

    fn()
