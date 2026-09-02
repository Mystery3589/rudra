"""Shared helpers for the setup wizard: section headers, prompts, pickers,
install wrappers. Kept separate so each section module stays focused on
what it installs rather than how to ask questions."""

from rudra.setup._app import console
from rudra.shell import have, run, capture
from rudra.pkgmanagers import available_backends, system_and_aur


# ── display ──────────────────────────────────────────────────────────────────

def section_header(title: str, description: str = "") -> None:
    """Print a bold section separator with an optional one-liner description."""
    console.print()
    console.print(f"[bold cyan]{'─' * 60}[/bold cyan]")
    console.print(f"[bold cyan]  {title}[/bold cyan]")
    if description:
        console.print(f"[dim]  {description}[/dim]")
    console.print(f"[bold cyan]{'─' * 60}[/bold cyan]")
    console.print()


def section_skip(title: str) -> None:
    console.print(f"  [dim]Skipping {title}.[/dim]")


def ok(msg: str) -> None:
    console.print(f"  [bold green]✔[/bold green]  {msg}")


def info(msg: str) -> None:
    console.print(f"  [dim]{msg}[/dim]")


def warn(msg: str) -> None:
    console.print(f"  [yellow]⚠[/yellow]  {msg}")


# ── prompts ───────────────────────────────────────────────────────────────────

def ask_section(title: str) -> bool:
    """Ask whether to run this setup section. Returns True if yes."""
    import typer
    return typer.confirm(f"  Set up {title}?", default=True)


def ask_choice(prompt: str, choices: list[str], default: int = 0) -> str:
    """Present a numbered list and return the chosen item."""
    console.print(f"  {prompt}")
    for i, choice in enumerate(choices):
        marker = "[cyan]>[/cyan]" if i == default else " "
        console.print(f"    {marker} [{i + 1}] {choice}")
    while True:
        raw = console.input(f"  Enter number [1-{len(choices)}] (default {default + 1}): ").strip()
        if not raw:
            return choices[default]
        try:
            idx = int(raw) - 1
            if 0 <= idx < len(choices):
                return choices[idx]
        except ValueError:
            pass
        console.print(f"  [red]Please enter a number between 1 and {len(choices)}.[/red]")


def ask_multi(prompt: str, choices: list[str], defaults: list[int] | None = None) -> list[str]:
    """Present a numbered list for multi-select. Returns list of chosen items."""
    console.print(f"  {prompt}")
    defaults = defaults or []
    for i, choice in enumerate(choices):
        mark = "[cyan]✔[/cyan]" if i in defaults else "○"
        console.print(f"    {mark} [{i + 1}] {choice}")
    console.print("  [dim]Enter numbers separated by spaces, or 'all', or leave blank to skip.[/dim]")
    raw = console.input("  > ").strip().lower()
    if not raw:
        return []
    if raw == "all":
        return choices
    selected = []
    for token in raw.split():
        try:
            idx = int(token) - 1
            if 0 <= idx < len(choices):
                selected.append(choices[idx])
        except ValueError:
            pass
    return selected


def ask_text(prompt: str, default: str = "") -> str:
    default_hint = f" [dim](default: {default})[/dim]" if default else ""
    raw = console.input(f"  {prompt}{default_hint}: ").strip()
    return raw or default


# ── package install helper ─────────────────────────────────────────────────────

def install_packages(packages: list[str], label: str = "") -> bool:
    """Install packages using the first available system/AUR backend.
    Returns True on success."""
    backends = system_and_aur(available_backends())
    if not backends:
        warn("No supported package manager found (pacman/apt/dnf/zypper). Skipping.")
        return False
    backend = backends[0]
    label_str = f" ({label})" if label else ""
    run(backend.install(packages), f"Installing{label_str}: {', '.join(packages)}")
    return True
