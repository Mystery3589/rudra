"""Sprint and milestone tracking: `rudra project sprint <subcommand>`."""

from datetime import date, datetime
from typing import Optional

import typer
from rich.panel import Panel
from rich.progress import BarColumn, Progress, TextColumn
from rich.table import Table

from rudra.project._app import app, console
from rudra.project.storage import get_project, load, save, _log_activity, find_task_by_id
from rudra.project.tasks import _due_display, _priority_label, _status_label

sprint_app = typer.Typer(name="sprint", help="Sprint & milestone tracking per project.", no_args_is_help=False)
app.add_typer(sprint_app, name="sprint")


@sprint_app.callback(invoke_without_command=True)
def sprint_main(ctx: typer.Context):
    """Sprint management."""
    if ctx.invoked_subcommand is None:
        console.print("[dim]Run 'rudra project sprint list <project>' or 'rudra project sprint new <project> <name>'[/dim]")


@sprint_app.command(name="new")
def sprint_new(
    project: str = typer.Argument(..., help="Project name"),
    name: str = typer.Argument(..., help="Sprint name, e.g. 'v1.0-beta' or 'Sprint-1'"),
    due: Optional[str] = typer.Option(None, "--due", "-d", help="Target completion date (YYYY-MM-DD or +Nd)"),
    desc: Optional[str] = typer.Option(None, "--desc", help="Sprint description / goal"),
):
    """Create a new sprint milestone for a project."""
    data = load()
    proj = get_project(data, project)
    sprints = proj.setdefault("sprints", [])

    if any(s["name"] == name for s in sprints):
        console.print(f"[bold red]Sprint '{name}' already exists in '{project}'.[/bold red]")
        raise typer.Exit(1)

    sprints.append({
        "name": name,
        "due": due,
        "desc": desc or "",
        "status": "active",
        "created": datetime.now().isoformat(timespec="seconds"),
        "task_ids": [],
    })
    _log_activity(proj, "sprint_created", f"Sprint '{name}' created")
    save(data)
    console.print(f"[bold green]✓ Created sprint '{name}' on '{project}'.[/bold green]")


@sprint_app.command(name="add-task")
def sprint_add_task(
    project: str = typer.Argument(..., help="Project name"),
    sprint_name: str = typer.Argument(..., help="Sprint name"),
    task_ref: str = typer.Argument(..., help="Task ID or integer index"),
):
    """Assign an existing project task to a sprint milestone."""
    data = load()
    proj = get_project(data, project)
    sprints = proj.get("sprints", [])
    target_sprint = next((s for s in sprints if s["name"] == sprint_name), None)

    if not target_sprint:
        console.print(f"[bold red]Sprint '{sprint_name}' not found.[/bold red]")
        raise typer.Exit(1)

    idx_or_id = None
    res = find_task_by_id(proj, task_ref)
    if res:
        task_id = res[1].get("id")
    else:
        try:
            idx = int(task_ref)
            task_id = proj["tasks"][idx].get("id")
        except Exception:
            console.print(f"[bold red]Task '{task_ref}' not found.[/bold red]")
            raise typer.Exit(1)

    if task_id not in target_sprint["task_ids"]:
        target_sprint["task_ids"].append(task_id)
        save(data)
        console.print(f"[bold green]✓ Added task #{task_id} to sprint '{sprint_name}'.[/bold green]")
    else:
        console.print("[yellow]Task is already in this sprint.[/yellow]")


@sprint_app.command(name="status")
def sprint_status(
    project: str = typer.Argument(..., help="Project name"),
    sprint_name: Optional[str] = typer.Option(None, "--sprint", "-s", help="Specific sprint name (default: most recent active)"),
):
    """Check progress, completion rate, and tasks for a sprint."""
    data = load()
    proj = get_project(data, project)
    sprints = proj.get("sprints", [])
    if not sprints:
        console.print(f"[yellow]No sprints configured for '{project}'.[/yellow]")
        return

    if sprint_name:
        s = next((sp for sp in sprints if sp["name"] == sprint_name), None)
        if not s:
            console.print(f"[bold red]Sprint '{sprint_name}' not found.[/bold red]")
            raise typer.Exit(1)
    else:
        s = sprints[-1]

    # Calculate task stats
    task_id_set = set(s.get("task_ids", []))
    sprint_tasks = [t for t in proj.get("tasks", []) if t.get("id") in task_id_set]

    total = len(sprint_tasks)
    done_count = sum(1 for t in sprint_tasks if t.get("task_status") == "done")
    pct = int((done_count / total) * 100) if total > 0 else 0

    header = f"Sprint: [bold cyan]{s['name']}[/bold cyan]  Status: [green]{s.get('status', 'active')}[/green]"
    if s.get("due"):
        header += f"  Due: [yellow]{s['due']}[/yellow]"

    console.print(Panel(header, border_style="cyan"))

    bar_len = 30
    filled = int((pct / 100) * bar_len)
    bar_str = f"[{'█' * filled}{'░' * (bar_len - filled)}]"
    console.print(f"Progress: [green]{bar_str}[/green] [bold]{pct}%[/bold] ({done_count}/{total} tasks complete)\n")

    if sprint_tasks:
        table = Table(title=f"Sprint Tasks ({s['name']})", show_lines=False)
        table.add_column("ID", style="dim", no_wrap=True)
        table.add_column("Status", no_wrap=True)
        table.add_column("Priority", no_wrap=True)
        table.add_column("Task")

        for t in sprint_tasks:
            table.add_row(t.get("id", "-"), _status_label(t.get("task_status", "todo")), _priority_label(t.get("priority", "medium")), t["title"])
        console.print(table)


@sprint_app.command(name="list")
def sprint_list(
    project: str = typer.Argument(..., help="Project name"),
):
    """List all sprints for a project."""
    data = load()
    proj = get_project(data, project)
    sprints = proj.get("sprints", [])
    if not sprints:
        console.print(f"[yellow]No sprints for '{project}'. Create one with: rudra project sprint new {project} <name>[/yellow]")
        return

    table = Table(title=f"Sprints: {project}", show_lines=True)
    table.add_column("Sprint", style="bold cyan")
    table.add_column("Status")
    table.add_column("Due Date")
    table.add_column("Tasks Assigned")
    table.add_column("Goal / Description")

    for s in sprints:
        table.add_row(s["name"], s.get("status", "active"), s.get("due") or "-", str(len(s.get("task_ids", []))), s.get("desc", ""))

    console.print(table)
