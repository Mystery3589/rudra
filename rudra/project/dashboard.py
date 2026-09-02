"""Morning briefing & project overview dashboard: `rudra project dashboard`."""

from datetime import date, datetime
from typing import Optional

import typer
from rich.columns import Columns
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from rudra.project._app import app, console
from rudra.project.storage import load
from rudra.project.tasks import PRIORITIES, _priority_label, _status_label, _due_display


@app.command(name="dashboard")
@app.command(name="dash")
def project_dashboard():
    """Morning briefing and executive overview of all projects, urgent tasks, and sprints."""
    data = load()
    projects = data.get("projects", {})
    today_str = date.today().isoformat()

    if not projects:
        console.print("[yellow]No projects registered in Rudra yet.[/yellow]\n[dim]Get started: rudra project new <name>[/dim]")
        return

    active_projects = {n: p for n, p in projects.items() if p.get("status", "active") != "archived"}
    
    # ── 1. Aggregate Metrics ──
    total_projects = len(active_projects)
    all_tasks = []
    for pname, pdata in active_projects.items():
        for t in pdata.get("tasks", []):
            all_tasks.append((pname, t))

    open_tasks = [item for item in all_tasks if item[1].get("task_status") != "done"]
    in_prog_tasks = [item for item in all_tasks if item[1].get("task_status") == "in-progress"]
    overdue_tasks = [item for item in open_tasks if item[1].get("due") and item[1]["due"] < today_str]
    today_tasks = [item for item in open_tasks if item[1].get("due") == today_str]
    high_tasks = [item for item in open_tasks if item[1].get("priority") == "high"]

    # ── 2. Stat Cards ──
    cards = [
        f"[bold cyan]{total_projects}[/bold cyan]\n[dim]Active Projects[/dim]",
        f"[bold]{len(open_tasks)}[/bold]\n[dim]Open Tasks[/dim]",
        f"[bold blue]{len(in_prog_tasks)}[/bold blue]\n[dim]In Progress[/dim]",
        f"[bold {'red' if overdue_tasks else 'green'}]{len(overdue_tasks)}[/bold {'red' if overdue_tasks else 'green'}]\n[dim]Overdue[/dim]",
        f"[bold yellow]{len(today_tasks)}[/bold yellow]\n[dim]Due Today[/dim]",
    ]
    panels = [Panel(c, border_style="cyan" if "Overdue" not in c or not overdue_tasks else "red", padding=(0, 2)) for c in cards]
    console.print(Panel(Columns(panels, equal=True), title="[bold cyan]⚡ RUDRA PROJECT COMMAND CENTER[/bold cyan]", border_style="cyan"))

    # ── 3. Urgent Action Items ──
    urgent = overdue_tasks + [t for t in today_tasks if t not in overdue_tasks]
    if urgent:
        u_table = Table(title="[bold red]🚨 Action Required: Overdue & Due Today[/bold red]", show_lines=False)
        u_table.add_column("Project", style="bold cyan", no_wrap=True)
        u_table.add_column("Priority", no_wrap=True)
        u_table.add_column("Due", no_wrap=True)
        u_table.add_column("Task")
        for pname, t in urgent[:8]:
            u_table.add_row(pname, _priority_label(t.get("priority", "medium")), _due_display(t.get("due")), t["title"])
        console.print(u_table)
        console.print()

    # ── 4. In Progress Work ──
    if in_prog_tasks:
        ip_table = Table(title="[bold blue]◑ In Progress Tasks[/bold blue]", show_lines=False)
        ip_table.add_column("Project", style="bold cyan", no_wrap=True)
        ip_table.add_column("Priority", no_wrap=True)
        ip_table.add_column("Task")
        for pname, t in in_prog_tasks[:6]:
            ip_table.add_row(pname, _priority_label(t.get("priority", "medium")), t["title"])
        console.print(ip_table)
        console.print()

    # ── 5. Recently Active Projects ──
    recently_opened = [
        (n, p) for n, p in active_projects.items() if p.get("last_opened")
    ]
    recently_opened.sort(key=lambda x: x[1].get("last_opened", ""), reverse=True)

    if recently_opened:
        r_table = Table(title="Recent Activity", show_lines=False)
        r_table.add_column("Project", style="bold cyan", no_wrap=True)
        r_table.add_column("Last Active", style="dim", no_wrap=True)
        r_table.add_column("Open Tasks", justify="right")
        r_table.add_column("Path", style="dim")

        for pname, pdata in recently_opened[:5]:
            p_open = len([t for t in pdata.get("tasks", []) if t.get("task_status") != "done"])
            r_table.add_row(pname, pdata.get("last_opened", "")[:16].replace("T", " "), str(p_open), pdata.get("path") or "-")
        console.print(r_table)

    console.print("\n[dim]Quick commands:[/dim] [cyan]rudra project board[/cyan]  ·  [cyan]rudra project log start <p>[/cyan]  ·  [cyan]rudra project open <p>[/cyan]")
