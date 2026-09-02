"""Work session timer and time logging: `rudra project log <subcommand>`."""

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

import typer
from rich.panel import Panel
from rich.table import Table

from rudra.project._app import app, console
from rudra.project.storage import get_project, load, _log_activity

TIMELOG_FILE = Path.home() / ".rudra" / "timelog.json"

log_app = typer.Typer(name="log", help="Work session timer & time tracking per project.", no_args_is_help=False)
app.add_typer(log_app, name="log")


def _load_timelog() -> dict:
    if not TIMELOG_FILE.exists():
        return {"active": None, "sessions": []}
    try:
        return json.loads(TIMELOG_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"active": None, "sessions": []}


def _save_timelog(data: dict) -> None:
    TIMELOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    TIMELOG_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


@log_app.callback(invoke_without_command=True)
def log_main(ctx: typer.Context):
    """Show active timer or session summary."""
    if ctx.invoked_subcommand is None:
        log_status()


@log_app.command(name="start")
def log_start(
    project: str = typer.Argument(..., help="Project name to log time for"),
    note: Optional[str] = typer.Option(None, "--note", "-n", help="Note/task description for this work session"),
):
    """Start a live work session timer on a project."""
    data = load()
    proj = get_project(data, project)
    tdata = _load_timelog()

    if tdata.get("active"):
        curr = tdata["active"]
        console.print(f"[bold yellow]Timer is already running on '{curr['project']}' since {curr['start'][:19].replace('T', ' ')}.[/bold yellow]")
        console.print("[dim]Stop it first with: rudra project log stop[/dim]")
        raise typer.Exit(1)

    now = datetime.now()
    tdata["active"] = {
        "project": project,
        "note": note or "",
        "start": now.isoformat(timespec="seconds"),
    }
    _save_timelog(tdata)
    _log_activity(proj, "timer_started", f"Work session on {project}" + (f": {note}" if note else ""))
    
    console.print(
        Panel.fit(
            f"[bold green]⏱ Work Timer Started on '{project}'[/bold green]\n"
            f"[dim]Started at:[/dim] {now.strftime('%Y-%m-%d %H:%M:%S')}" + (f"\n[cyan]Task:[/cyan] {note}" if note else "") + "\n"
            f"[dim]Run 'rudra project log stop' when you're done.[/dim]",
            border_style="green",
        )
    )


@log_app.command(name="stop")
def log_stop():
    """Stop the currently active work timer and record the session."""
    tdata = _load_timelog()
    active = tdata.get("active")
    if not active:
        console.print("[yellow]No active work timer running.[/yellow]")
        return

    now = datetime.now()
    start_dt = datetime.fromisoformat(active["start"])
    duration_secs = int((now - start_dt).total_seconds())
    mins = duration_secs // 60
    hours = mins // 60
    rem_mins = mins % 60

    session = {
        "project": active["project"],
        "note": active.get("note", ""),
        "start": active["start"],
        "end": now.isoformat(timespec="seconds"),
        "seconds": duration_secs,
    }
    tdata["sessions"].append(session)
    tdata["active"] = None
    _save_timelog(tdata)

    dur_str = f"{hours}h {rem_mins}m" if hours else f"{mins}m {duration_secs % 60}s"

    try:
        data = load()
        if active["project"] in data["projects"]:
            proj = data["projects"][active["project"]]
            _log_activity(proj, "timer_stopped", f"Logged {dur_str} session")
    except Exception:
        pass

    console.print(
        Panel.fit(
            f"[bold cyan]✓ Work Session Recorded[/bold cyan]\n"
            f"[bold]Project:[/bold]  {active['project']}\n"
            f"[bold]Duration:[/bold] [green]{dur_str}[/green] ({duration_secs}s)\n"
            + (f"[bold]Note:[/bold]     {active['note']}\n" if active.get("note") else ""),
            border_style="cyan",
        )
    )


@log_app.command(name="status")
def log_status():
    """Check the status of the current work timer."""
    tdata = _load_timelog()
    active = tdata.get("active")
    if not active:
        console.print("[dim]No timer active. Start one: rudra project log start <project>[/dim]")
        return

    now = datetime.now()
    start_dt = datetime.fromisoformat(active["start"])
    elapsed = int((now - start_dt).total_seconds())
    mins = elapsed // 60
    secs = elapsed % 60

    console.print(
        Panel.fit(
            f"[bold green]⏱ Timer Running on '{active['project']}'[/bold green]\n"
            f"[bold]Elapsed:[/bold] [yellow]{mins}m {secs}s[/yellow]\n"
            f"[dim]Started:[/dim] {active['start'][:19].replace('T', ' ')}" + (f"\n[cyan]Task:[/cyan] {active['note']}" if active.get("note") else ""),
            border_style="green",
        )
    )


@log_app.command(name="cancel")
def log_cancel():
    """Cancel and discard the currently active timer."""
    tdata = _load_timelog()
    if not tdata.get("active"):
        console.print("[yellow]No active timer to cancel.[/yellow]")
        return
    tdata["active"] = None
    _save_timelog(tdata)
    console.print("[bold red]Active timer cancelled and discarded.[/bold red]")


@log_app.command(name="show")
def log_show(
    project: Optional[str] = typer.Argument(None, help="Project name to filter sessions by"),
):
    """View logged work sessions and total time spent."""
    tdata = _load_timelog()
    sessions = tdata.get("sessions", [])
    if project:
        sessions = [s for s in sessions if s["project"] == project]

    if not sessions:
        console.print("[yellow]No work sessions logged yet.[/yellow]")
        return

    table = Table(title=f"Logged Work Sessions" + (f": {project}" if project else ""), show_lines=False)
    table.add_column("Date", style="dim", no_wrap=True)
    if not project:
        table.add_column("Project", style="bold cyan", no_wrap=True)
    table.add_column("Duration", style="green", no_wrap=True)
    table.add_column("Note")

    total_secs = 0
    for s in reversed(sessions[-30:]):
        total_secs += s.get("seconds", 0)
        dur_mins = s.get("seconds", 0) // 60
        dur_str = f"{dur_mins // 60}h {dur_mins % 60}m" if dur_mins >= 60 else f"{dur_mins}m"
        dt_str = s.get("start", "")[:10]
        row = [dt_str]
        if not project:
            row.append(s["project"])
        row.extend([dur_str, s.get("note", "")])
        table.add_row(*row)

    tot_hours = total_secs // 3600
    tot_mins = (total_secs % 3600) // 60
    console.print(table)
    console.print(f"[bold cyan]Total Logged Time:[/bold cyan] [bold green]{tot_hours}h {tot_mins}m[/bold green] across {len(sessions)} session(s)")
