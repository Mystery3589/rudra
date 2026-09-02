"""Project activity feed: `rudra project activity [project]`."""

from typing import Optional
from datetime import datetime

import typer
from rich.table import Table
from rich.panel import Panel

from rudra.project._app import app, console
from rudra.project.storage import get_project, load

EVENT_ICONS = {
    "task_added": "[cyan]+task[/cyan]",
    "task_done": "[green]✓done[/green]",
    "task_removed": "[red]-task[/red]",
    "task_edited": "[yellow]~task[/yellow]",
    "task_moved": "[blue]→board[/blue]",
    "note_added": "[magenta]+note[/magenta]",
    "note_removed": "[red]-note[/red]",
    "project_opened": "[dim]open[/dim]",
    "status_changed": "[yellow]status[/yellow]",
    "sprint_created": "[purple]sprint[/purple]",
}


@app.command(name="activity")
def project_activity(
    project: Optional[str] = typer.Argument(None, help="Project name to inspect (or omit to see global activity)"),
    limit: int = typer.Option(20, "--limit", "-n", help="Number of activity entries to show"),
):
    """View chronological activity history for a project (or across all projects)."""
    data = load()

    if project:
        proj = get_project(data, project)
        events = proj.get("activity", [])
        if not events:
            console.print(f"[yellow]No activity recorded for '{project}' yet.[/yellow]")
            return

        table = Table(title=f"Activity Feed: {project}", show_lines=False)
        table.add_column("Time", style="dim", no_wrap=True)
        table.add_column("Event", no_wrap=True)
        table.add_column("Detail")

        for entry in reversed(events[-limit:]):
            icon = EVENT_ICONS.get(entry.get("event"), entry.get("event"))
            at = entry.get("at", "")[:19].replace("T", " ")
            table.add_row(at, icon, entry.get("detail", ""))
        console.print(table)
        return

    # Global activity feed across all projects
    global_events = []
    for pname, pinfo in data["projects"].items():
        for entry in pinfo.get("activity", []):
            global_events.append((entry.get("at", ""), pname, entry))

    if not global_events:
        console.print("[yellow]No project activity recorded yet.[/yellow]")
        return

    global_events.sort(key=lambda x: x[0], reverse=True)

    table = Table(title="Global Project Activity Feed", show_lines=False)
    table.add_column("Time", style="dim", no_wrap=True)
    table.add_column("Project", style="bold cyan", no_wrap=True)
    table.add_column("Event", no_wrap=True)
    table.add_column("Detail")

    for at, pname, entry in global_events[:limit]:
        icon = EVENT_ICONS.get(entry.get("event"), entry.get("event"))
        time_str = at[:19].replace("T", " ")
        table.add_row(time_str, pname, icon, entry.get("detail", ""))

    console.print(table)
