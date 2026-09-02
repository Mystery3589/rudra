"""Note commands: note, notes, remove-note — with search and pin support."""

from datetime import datetime
from typing import Optional

import typer

from rudra.project._app import app, console
from rudra.project.storage import get_project, load, save, _log_activity


@app.command(name="note")
def note(
    project: str,
    text: str,
    pin: bool = typer.Option(False, "--pin", help="Pin this note so it appears at the top"),
):
    """Add a note to a project."""
    data = load()
    proj = get_project(data, project)
    proj["notes"].append({
        "text": text,
        "created": datetime.now().isoformat(timespec="seconds"),
        "pinned": pin,
        "tags": [],
    })
    _log_activity(proj, "note_added", text[:60])
    save(data)
    pin_str = " (pinned)" if pin else ""
    console.print(f"[bold green]✓ Added note to '{project}'{pin_str}.[/bold green]")


@app.command(name="notes")
def notes(
    project: str,
    search: Optional[str] = typer.Option(None, "--search", "-s", help="Search notes for a keyword"),
    pinned_only: bool = typer.Option(False, "--pinned", help="Show only pinned notes"),
):
    """List notes for a project (supports --search and --pinned filters)."""
    data = load()
    proj = get_project(data, project)
    all_notes = proj.get("notes", [])

    if not all_notes:
        console.print("[yellow]No notes yet.[/yellow]")
        return

    # Sort: pinned first, then by created desc
    sorted_notes = sorted(all_notes, key=lambda n: (not n.get("pinned", False), n.get("created", "")))
    result = list(enumerate(sorted_notes))

    if pinned_only:
        result = [(i, n) for i, n in result if n.get("pinned")]
    if search:
        result = [(i, n) for i, n in result if search.lower() in n["text"].lower()]

    if not result:
        console.print("[yellow]No matching notes.[/yellow]")
        return

    for i, n in result:
        pin_icon = " [bold yellow]📌[/bold yellow]" if n.get("pinned") else ""
        console.print(f"[bold cyan]{i}.[/bold cyan]{pin_icon} {n['text']} [dim]({n['created'][:10]})[/dim]")


@app.command(name="remove-note")
def remove_note(
    project: str,
    note_index: int,
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation"),
):
    """Remove a note from a project by index."""
    data = load()
    proj = get_project(data, project)
    if not (0 <= note_index < len(proj["notes"])):
        console.print("[bold red]Invalid note index.[/bold red]")
        raise typer.Exit(1)
    note_data = proj["notes"][note_index]
    if not yes:
        preview = note_data["text"][:60]
        if not typer.confirm(f"Remove note {note_index}: '{preview}'?"):
            raise typer.Exit(0)
    removed = proj["notes"].pop(note_index)
    _log_activity(proj, "note_removed", removed["text"][:60])
    save(data)
    preview = removed["text"][:60] + ("…" if len(removed["text"]) > 60 else "")
    console.print(f"[bold green]Removed note {note_index}: {preview}[/bold green]")


@app.command(name="pin-note")
def pin_note(project: str, note_index: int):
    """Toggle the pinned state of a note."""
    data = load()
    proj = get_project(data, project)
    if not (0 <= note_index < len(proj["notes"])):
        console.print("[bold red]Invalid note index.[/bold red]")
        raise typer.Exit(1)
    note_data = proj["notes"][note_index]
    note_data["pinned"] = not note_data.get("pinned", False)
    save(data)
    state = "pinned" if note_data["pinned"] else "unpinned"
    console.print(f"[bold green]Note {note_index} {state}.[/bold green]")
