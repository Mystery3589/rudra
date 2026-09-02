"""Resolving which package-manager backend(s) a command should act on."""

import typer

from rudra.pkgmanagers import Backend
from rudra.system._app import console


def with_option() -> typer.models.OptionInfo:
    """Return a fresh --with/-w OptionInfo.

    IMPORTANT: when a typer.Option()/typer.Argument() is embedded inside
    Annotated[...] (as this one is, at every call site), it must NOT also
    be given a `default` — the default belongs solely in the plain
    `= None` after the Annotated[...] type. Passing a default to both
    places at once (as the old module-level ``WITH_OPTION = typer.Option(
    None, "--with", "-w", ...)`` did) corrupts Typer/Click's declaration
    parsing and crashes every command with
    ``AttributeError: 'NoneType' object has no attribute 'isidentifier'``
    as soon as the CLI is built — see
    https://github.com/fastapi/typer/discussions/861.
    """
    return typer.Option(
        "--with", "-w",
        help=(
            "Which package manager(s) to use. "
            "Accepts a single name (pacman, yay, apt, flatpak, pip, cargo, …) "
            "or 'all' to use every detected backend. "
            "If omitted and multiple are available, you'll be prompted."
        ),
    )


def choose_backends(
    candidates: list[Backend],
    with_: str | None,
    prompt_label: str,
) -> list[Backend]:
    """Resolve which backend(s) to use.

    Resolution order:
      1. --with all            → every candidate
      2. --with <name>         → exact match; error if not in candidates
      3. only one candidate    → use it silently
      4. multiple candidates   → prompt with numbered list; default = first
    """
    if not candidates:
        console.print("[bold red]No supported package managers detected.[/bold red]")
        raise typer.Exit(1)

    if with_:
        w = with_.strip().lower()
        if w == "all":
            return candidates
        matched = [b for b in candidates if b.name == w]
        if not matched:
            names = ", ".join(b.name for b in candidates)
            console.print(
                f"[bold red]'{with_}' not found in this command's candidate set.\n"
                f"Available: {names}, all[/bold red]"
            )
            raise typer.Exit(1)
        return matched

    if len(candidates) == 1:
        return candidates

    # Interactive prompt
    console.print(f"\n[bold cyan]Multiple backends available for '{prompt_label}':[/bold cyan]")
    for i, b in enumerate(candidates, 1):
        console.print(f"  [cyan]{i}[/cyan]  {b.name} [dim]({b.kind})[/dim]  {b.notes}")
    console.print(f"  [cyan]{len(candidates) + 1}[/cyan]  all")
    console.print(f"[dim]Default: 1 ({candidates[0].name})[/dim]")

    raw = typer.prompt("Choice", default="1").strip()

    # Accept name directly (e.g. user types "yay" instead of "2")
    by_name = [b for b in candidates if b.name == raw.lower()]
    if by_name:
        return by_name

    if raw.lower() in ("all", "a"):
        return candidates

    try:
        idx = int(raw) - 1
    except ValueError:
        console.print(f"[yellow]Unrecognised choice '{raw}', using default ({candidates[0].name}).[/yellow]")
        return [candidates[0]]

    if idx == len(candidates):  # "all" index
        return candidates
    if 0 <= idx < len(candidates):
        return [candidates[idx]]

    console.print(f"[yellow]Index out of range, using default ({candidates[0].name}).[/yellow]")
    return [candidates[0]]
