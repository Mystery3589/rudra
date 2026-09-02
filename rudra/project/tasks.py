"""Task commands: add-task, tasks, done, remove-task, edit-task, move-task, all-tasks."""

from datetime import datetime, date
from typing import Optional, Annotated

import typer
from rich.table import Table
from rich.panel import Panel

from rudra.project._app import app, console
from rudra.project.storage import (
    find_task_by_id, get_project, load, save, _log_activity, _short_id
)

PRIORITIES = {"low": 0, "medium": 1, "high": 2}
PRIORITY_COLORS = {"low": "dim", "medium": "yellow", "high": "bold red"}
TASK_STATUSES = {"todo", "in-progress", "done"}
STATUS_COLORS = {"todo": "dim", "in-progress": "cyan", "done": "green"}
STATUS_LABELS = {"todo": "○ todo", "in-progress": "◑ in-prog", "done": "● done"}


def _priority_label(p: str) -> str:
    color = PRIORITY_COLORS.get(p, "white")
    return f"[{color}]{p}[/{color}]"


def _status_label(s: str) -> str:
    color = STATUS_COLORS.get(s, "dim")
    label = STATUS_LABELS.get(s, s)
    return f"[{color}]{label}[/{color}]"


def _parse_due(due_str: str) -> str:
    """Accept YYYY-MM-DD or relative shortcuts: today, tomorrow, +Nd."""
    s = due_str.strip().lower()
    if s == "today":
        return date.today().isoformat()
    if s == "tomorrow":
        from datetime import timedelta
        return (date.today() + timedelta(days=1)).isoformat()
    if s.startswith("+") and s.endswith("d"):
        try:
            from datetime import timedelta
            days = int(s[1:-1])
            return (date.today() + timedelta(days=days)).isoformat()
        except ValueError:
            pass
    try:
        date.fromisoformat(due_str)
        return due_str
    except ValueError:
        raise typer.BadParameter(f"Invalid date '{due_str}'. Use YYYY-MM-DD, 'today', 'tomorrow', or +Nd.")


def _due_display(due: str | None) -> str:
    if not due:
        return "-"
    try:
        d = date.fromisoformat(due)
        today = date.today()
        delta = (d - today).days
        if delta < 0:
            return f"[bold red]{due} (overdue)[/bold red]"
        if delta == 0:
            return f"[bold yellow]{due} (today)[/bold yellow]"
        if delta <= 3:
            return f"[yellow]{due} (in {delta}d)[/yellow]"
        return due
    except ValueError:
        return due


def _resolve_task(proj: dict, task_ref: str) -> tuple[int, dict]:
    """Resolve a task by short ID or integer index. Returns (index, task)."""
    # Try as short ID first
    result = find_task_by_id(proj, task_ref)
    if result:
        return result
    # Try as integer index
    try:
        idx = int(task_ref)
        if 0 <= idx < len(proj["tasks"]):
            return idx, proj["tasks"][idx]
    except ValueError:
        pass
    console.print(f"[bold red]No task with ID or index '{task_ref}'.[/bold red]")
    raise typer.Exit(1)


# ────────────────────────── Commands ──────────────────────────────────────────

@app.command(name="add-task")
def add_task(
    project: str,
    title: str,
    priority: str = typer.Option("medium", "--priority", "-p", help="Task priority: low, medium, high"),
    due: Optional[str] = typer.Option(None, "--due", "-d", help="Due date: YYYY-MM-DD, today, tomorrow, +Nd"),
    status: str = typer.Option("todo", "--status", "-s", help="Initial status: todo, in-progress"),
):
    """Add a task to a project."""
    data = load()
    proj = get_project(data, project)
    priority_l = priority.lower()
    if priority_l not in PRIORITIES:
        console.print(f"[bold red]Invalid priority '{priority}'. Choose: low, medium, high[/bold red]")
        raise typer.Exit(1)
    if status not in TASK_STATUSES:
        console.print(f"[bold red]Invalid status '{status}'. Choose: todo, in-progress[/bold red]")
        raise typer.Exit(1)
    due_val = _parse_due(due) if due else None
    task_id = _short_id()
    proj["tasks"].append({
        "id": task_id,
        "title": title,
        "done": False,
        "task_status": status,
        "priority": priority_l,
        "due": due_val,
        "created": datetime.now().isoformat(timespec="seconds"),
        "pinned": False,
    })
    _log_activity(proj, "task_added", f"[{priority_l}] {title}")
    save(data)
    due_info = f", due {due_val}" if due_val else ""
    console.print(f"[bold green]✓ Added [{priority_l}] task to '{project}':[/bold green] {title}{due_info}  [dim]id: {task_id}[/dim]")


@app.command(name="tasks")
def tasks(
    project: Optional[str] = typer.Argument(None, help="Project name (omit to see --all-projects)"),
    show_all: bool = typer.Option(False, "--all", "-a", help="Include completed tasks"),
    all_projects: bool = typer.Option(False, "--all-projects", help="Show tasks across ALL projects"),
    overdue: bool = typer.Option(False, "--overdue", help="Show only overdue tasks"),
    today: bool = typer.Option(False, "--today", help="Show only tasks due today"),
    sort_by: str = typer.Option("priority", "--sort", "-s", help="Sort by: priority, due, created, status"),
):
    """List tasks for a project (or across all projects with --all-projects)."""
    data = load()
    today_str = date.today().isoformat()

    if all_projects:
        # ── Cross-project view ──
        table = Table(title="All Tasks — All Projects", show_lines=True)
        table.add_column("Project", style="bold cyan", no_wrap=True)
        table.add_column("ID", style="dim", no_wrap=True)
        table.add_column("Status", no_wrap=True)
        table.add_column("Priority", no_wrap=True)
        table.add_column("Due", no_wrap=True)
        table.add_column("Task")

        all_rows = []
        for pname, pdata in data["projects"].items():
            if pdata.get("status") == "archived":
                continue
            for t in pdata.get("tasks", []):
                if not show_all and t.get("task_status") == "done":
                    continue
                due = t.get("due")
                if overdue and (not due or due >= today_str):
                    continue
                if today and due != today_str:
                    continue
                all_rows.append((pname, t))

        def sort_key_all(item):
            _, t = item
            if sort_by == "due":
                return (t.get("due") or "9999-99-99", -PRIORITIES.get(t.get("priority", "medium"), 1))
            if sort_by == "status":
                order = {"in-progress": 0, "todo": 1, "done": 2}
                return order.get(t.get("task_status", "todo"), 1)
            if sort_by == "created":
                return t.get("created", "")
            return (-PRIORITIES.get(t.get("priority", "medium"), 1), t.get("due") or "9999-99-99")

        all_rows.sort(key=sort_key_all)
        for pname, t in all_rows:
            due_str = _due_display(t.get("due"))
            prio = _priority_label(t.get("priority", "medium"))
            st = _status_label(t.get("task_status", "todo"))
            table.add_row(pname, t.get("id", "-"), st, prio, due_str, t["title"])

        if not all_rows:
            console.print("[yellow]No tasks to show.[/yellow]")
        else:
            console.print(table)
        return

    if not project:
        console.print("[yellow]Provide a project name or use --all-projects.[/yellow]")
        raise typer.Exit(1)

    proj = get_project(data, project)
    task_list = list(enumerate(proj["tasks"]))

    # Filter
    if not show_all:
        task_list = [(i, t) for i, t in task_list if t.get("task_status") != "done"]
    if overdue:
        task_list = [(i, t) for i, t in task_list if t.get("due") and t["due"] < today_str]
    if today:
        task_list = [(i, t) for i, t in task_list if t.get("due") == today_str]

    if not task_list:
        console.print("[yellow]No tasks to show.[/yellow]")
        return

    def sort_key(item):
        _, t = item
        if sort_by == "due":
            return (t.get("due") or "9999-99-99", -PRIORITIES.get(t.get("priority", "medium"), 1))
        if sort_by == "status":
            order = {"in-progress": 0, "todo": 1, "done": 2}
            return order.get(t.get("task_status", "todo"), 1)
        if sort_by == "created":
            return t.get("created", "")
        return (-PRIORITIES.get(t.get("priority", "medium"), 1), t.get("due") or "9999-99-99")

    task_list.sort(key=sort_key)

    table = Table(title=f"Tasks: {project}")
    table.add_column("ID", style="dim", no_wrap=True)
    table.add_column("Status", no_wrap=True)
    table.add_column("Priority", no_wrap=True)
    table.add_column("Due", no_wrap=True)
    table.add_column("Task")
    for _, t in task_list:
        st = _status_label(t.get("task_status", "todo"))
        prio = _priority_label(t.get("priority", "medium"))
        due_str = _due_display(t.get("due"))
        table.add_row(t.get("id", "-"), st, prio, due_str, t["title"])
    console.print(table)
    console.print(f"[dim]Use task ID or index for done/edit/move commands.[/dim]")


@app.command(name="done")
def done(
    project: str,
    task_ref: str = typer.Argument(..., help="Task ID (e.g. 'a3f9c2') or index number"),
):
    """Mark a task as done."""
    data = load()
    proj = get_project(data, project)
    idx, task = _resolve_task(proj, task_ref)
    task["done"] = True
    task["task_status"] = "done"
    task["completed"] = datetime.now().isoformat(timespec="seconds")
    _log_activity(proj, "task_done", task["title"])
    save(data)
    console.print(f"[bold green]✓ Done:[/bold green] {task['title']}")


@app.command(name="move-task")
def move_task(
    project: str,
    task_ref: str = typer.Argument(..., help="Task ID or index"),
    status: str = typer.Argument(..., help="New status: todo, in-progress, done"),
):
    """Move a task to a different board status (todo → in-progress → done)."""
    if status not in TASK_STATUSES:
        console.print(f"[bold red]Invalid status '{status}'. Choose: todo, in-progress, done[/bold red]")
        raise typer.Exit(1)
    data = load()
    proj = get_project(data, project)
    idx, task = _resolve_task(proj, task_ref)
    old_status = task.get("task_status", "todo")
    task["task_status"] = status
    if status == "done":
        task["done"] = True
        task["completed"] = datetime.now().isoformat(timespec="seconds")
    else:
        task["done"] = False
        task.pop("completed", None)
    _log_activity(proj, "task_moved", f"{task['title']}: {old_status} → {status}")
    save(data)
    console.print(f"[bold cyan]Moved:[/bold cyan] '{task['title']}' → {_status_label(status)}")


@app.command(name="remove-task")
def remove_task(
    project: str,
    task_ref: str = typer.Argument(..., help="Task ID or index"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation"),
):
    """Remove a task from a project."""
    data = load()
    proj = get_project(data, project)
    idx, task = _resolve_task(proj, task_ref)
    if not yes:
        if not typer.confirm(f"Remove task '{task['title']}'?"):
            raise typer.Exit(0)
    removed = proj["tasks"].pop(idx)
    _log_activity(proj, "task_removed", removed["title"])
    save(data)
    console.print(f"[bold green]Removed task:[/bold green] {removed['title']}")


@app.command(name="edit-task")
def edit_task(
    project: str,
    task_ref: str = typer.Argument(..., help="Task ID or index"),
    title: Optional[str] = typer.Option(None, "--title", "-t", help="New task title"),
    priority: Optional[str] = typer.Option(None, "--priority", "-p", help="New priority: low, medium, high"),
    due: Optional[str] = typer.Option(None, "--due", "-d", help="New due date (YYYY-MM-DD, today, tomorrow, +Nd, or 'none' to clear)"),
    status: Optional[str] = typer.Option(None, "--status", "-s", help="New status: todo, in-progress, done"),
):
    """Edit a task's title, priority, due date, or status."""
    data = load()
    proj = get_project(data, project)
    idx, task = _resolve_task(proj, task_ref)
    changed = []
    if title:
        task["title"] = title
        changed.append("title")
    if priority:
        priority_l = priority.lower()
        if priority_l not in PRIORITIES:
            console.print(f"[bold red]Invalid priority. Choose: low, medium, high[/bold red]")
            raise typer.Exit(1)
        task["priority"] = priority_l
        changed.append("priority")
    if due is not None:
        if due.lower() == "none":
            task["due"] = None
            changed.append("due (cleared)")
        else:
            task["due"] = _parse_due(due)
            changed.append("due")
    if status is not None:
        if status not in TASK_STATUSES:
            console.print(f"[bold red]Invalid status. Choose: todo, in-progress, done[/bold red]")
            raise typer.Exit(1)
        task["task_status"] = status
        task["done"] = (status == "done")
        changed.append(f"status → {status}")
    if not changed:
        console.print("[yellow]Nothing to change — pass at least one option.[/yellow]")
        return
    _log_activity(proj, "task_edited", f"{task['title']}: {', '.join(changed)}")
    save(data)
    console.print(f"[bold green]Updated task '{task['title']}':[/bold green] {', '.join(changed)}")
