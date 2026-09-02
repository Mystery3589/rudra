"""Kanban Task Board: `rudra project board [project]`."""

from typing import Optional

import typer
from rich.columns import Columns
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from rudra.project._app import app, console
from rudra.project.storage import get_project, load
from rudra.project.tasks import _priority_label, _due_display


@app.command(name="board")
def project_board(
    project: Optional[str] = typer.Argument(None, help="Project name (or omit for cross-project task board)"),
):
    """View an interactive 3-column Kanban board (Todo → In Progress → Done)."""
    data = load()
    
    if project:
        proj = get_project(data, project)
        items = [(project, t) for t in proj.get("tasks", [])]
        title = f"Kanban Board: {project}"
    else:
        items = []
        for pname, pdata in data["projects"].items():
            if pdata.get("status") == "archived":
                continue
            for t in pdata.get("tasks", []):
                items.append((pname, t))
        title = "Global Cross-Project Kanban Board"

    if not items:
        console.print(f"[yellow]No tasks found on board.[/yellow]")
        return

    # Split into 3 columns
    todo_list = [item for item in items if item[1].get("task_status", "todo") == "todo"]
    in_prog_list = [item for item in items if item[1].get("task_status") == "in-progress"]
    done_list = [item for item in items if item[1].get("task_status") == "done"]

    def _render_column(name: str, task_items: list[tuple[str, dict]], border_color: str) -> Panel:
        lines = []
        if not task_items:
            lines.append("[dim]No tasks[/dim]")
        else:
            for pname, t in task_items:
                prio = _priority_label(t.get("priority", "medium"))
                due = f" [dim]({_due_display(t.get('due'))})[/dim]" if t.get("due") else ""
                proj_prefix = f"[bold cyan]{pname}[/bold cyan] " if not project else ""
                t_id = f"[dim]#{t.get('id', '-')}[/dim] "
                lines.append(f"{t_id}{proj_prefix}{prio}\n  {t['title']}{due}\n")

        content = "\n".join(lines).rstrip()
        header = f"[bold {border_color}]{name}[/bold {border_color}] ({len(task_items)})"
        return Panel(content, title=header, border_style=border_color, width=38)

    c1 = _render_column("○ TO DO", todo_list, "yellow")
    c2 = _render_column("◑ IN PROGRESS", in_prog_list, "cyan")
    c3 = _render_column("● COMPLETED", done_list, "green")

    console.print(Panel(Columns([c1, c2, c3], equal=True), title=f"[bold cyan]{title}[/bold cyan]", border_style="cyan"))
    console.print("[dim]Move a task:[/dim] [cyan]rudra project move-task <project> <id> in-progress[/cyan]")
