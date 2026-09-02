"""Core project lifecycle commands: new, list, remove, info, edit, tag."""

from datetime import datetime, date
from pathlib import Path
from typing import Optional

import typer
from rich.columns import Columns
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from rudra.project._app import app, console
from rudra.project.markers import scaffold_project_files, write_marker_file
from rudra.project.storage import get_project, get_projects_dir, load, save
from rudra.project.templates import _PROJECT_TEMPLATES, _scaffold_template

VALID_STATUSES = {"active", "paused", "archived"}
STATUS_COLORS = {"active": "green", "paused": "yellow", "archived": "dim"}


def _status_label(s: str) -> str:
    color = STATUS_COLORS.get(s, "white")
    return f"[{color}]{s}[/{color}]"


# ---------------- Projects ----------------

@app.command()
def new(
    name: str,
    path: str = typer.Option(None, "--path", "-p", help="Project directory path (defaults under the configured projects directory, if set)"),
    group: str = typer.Option(None, "--group", "-g", help="Group/category folder to nest this project under (e.g. 'web', 'scripts')"),
    tags: str = typer.Option(None, "--tags", "-t", help="Comma-separated tags, e.g. 'python,api'"),
    template: str = typer.Option(
        None, "--template", "-T",
        help=f"Scaffold a starter structure for a language or framework. Options: {', '.join(sorted(_PROJECT_TEMPLATES))}",
    ),
    scaffold: bool = typer.Option(False, "--scaffold", help="Write project.toml/.gitignore/README without a template"),
):
    """Create a new project. By default this just creates a blank folder and
    tracks it in rudra. Pass --template <name> to scaffold a real starter
    project, or --scaffold for a generic project.toml/.gitignore/README."""
    data = load()
    if name in data["projects"]:
        console.print(f"[bold red]Project '{name}' already exists.[/bold red]")
        raise typer.Exit(1)

    template_l = template.lower() if template else None
    if template_l and template_l not in _PROJECT_TEMPLATES:
        console.print(f"[bold red]Unknown template '{template}'. Options: {', '.join(sorted(_PROJECT_TEMPLATES))}[/bold red]")
        raise typer.Exit(1)

    if path:
        resolved_path = path
    else:
        projects_dir = get_projects_dir()
        if not projects_dir:
            console.print("[bold red]No --path given and no projects directory configured. Set one with 'rudra project dir <path>' or pass --path.[/bold red]")
            raise typer.Exit(1)
        base = Path(projects_dir) / group if group else Path(projects_dir)
        resolved_path = str(base / name)

    project_path = Path(resolved_path)
    project_path.mkdir(parents=True, exist_ok=True)

    tag_list = [t.strip() for t in tags.split(",")] if tags else []

    written_files: list[str] = []
    if template_l:
        written_files = _scaffold_template(project_path, name, template_l)

    if template_l or scaffold:
        write_marker_file(project_path, name, group, tag_list or None)
        scaffold_project_files(project_path, name)

    # Auto-detect language from the project folder if it already exists
    from rudra.project.classify import _detect_language
    detected_lang = _detect_language(project_path) if project_path.exists() else None

    data["projects"][name] = {
        "path": resolved_path,
        "group": group,
        "tags": tag_list,
        "lang": detected_lang,
        "status": "active",
        "created": datetime.now().isoformat(timespec="seconds"),
        "tasks": [],
        "notes": [],
    }
    save(data)

    console.print(f"[bold green]Created project '{name}'.[/bold green]")
    console.print(f"[dim]Path: {resolved_path}[/dim]")
    if group:
        console.print(f"[dim]Group: {group}[/dim]")
    if tag_list:
        console.print(f"[dim]Tags: {', '.join(tag_list)}[/dim]")
    if template_l:
        console.print(f"[dim]Template: {template_l} ({len(written_files)} file(s) scaffolded)[/dim]")
        console.print("[dim]Scaffolded: project.toml, .gitignore, README.md[/dim]")
    elif scaffold:
        console.print("[dim]Scaffolded: project.toml, .gitignore, README.md[/dim]")
    else:
        console.print("[dim]Blank project — tracked in rudra, no files written yet.[/dim]")


# ── Language colour map (shared with init.py) ────────────────────────────────

_LANG_COLORS: dict[str, str] = {
    "python": "yellow", "node": "green", "typescript": "cyan",
    "rust": "red", "go": "cyan", "java": "red", "kotlin": "magenta",
    "scala": "red", "swift": "yellow", "elixir": "magenta", "ruby": "red",
    "php": "blue", "haskell": "magenta", "lua": "blue", "c": "dim",
    "cpp": "dim", "dotnet": "magenta", "flutter": "cyan", "docker": "blue",
    "terraform": "magenta", "git": "dim",
}


def _lang_badge(lang: str | None) -> str:
    if not lang:
        return ""
    color = _LANG_COLORS.get(lang, "white")
    return f"[{color}]{lang}[/{color}]"


def _tasks_summary(info: dict) -> str:
    tasks = info.get("tasks", [])
    if not tasks:
        return ""
    open_tasks = [t for t in tasks if t.get("task_status") != "done"]
    if not open_tasks:
        return "[dim]all done[/dim]"
    high = sum(1 for t in open_tasks if t.get("priority") == "high")
    if high:
        return f"[bold red]↑{high}[/bold red] [dim]+{len(open_tasks) - high} open[/dim]"
    return f"[dim]{len(open_tasks)} open[/dim]"


def _project_health(info: dict) -> str:
    """Return clean status symbol: ● (green = clear), ▲ (yellow = due soon), ✖ (red = overdue)."""
    today_str = date.today().isoformat()
    tasks = info.get("tasks", [])
    open_tasks = [t for t in tasks if t.get("task_status") != "done"]
    if not open_tasks:
        return "[bold green]●[/bold green]"
    
    # Check overdue
    for t in open_tasks:
        due = t.get("due")
        if due and due < today_str:
            return "[bold red]✖[/bold red]"
            
    # Check due soon (within 3 days)
    for t in open_tasks:
        due = t.get("due")
        if due:
            try:
                d = date.fromisoformat(due)
                delta = (d - date.today()).days
                if 0 <= delta <= 3:
                    return "[bold yellow]▲[/bold yellow]"
            except Exception:
                pass
    return "[bold green]●[/bold green]"


def _build_unified_project_table(
    projects: dict[str, dict],
    show_path: bool = False,
    show_tags: bool = False,
    active_timer_project: str | None = None,
) -> Table:
    """Build a single, unified, perfectly aligned table with rounded borders and group sections."""
    from rich import box

    table = Table(
        show_header=True,
        header_style="bold cyan",
        box=box.ROUNDED,
        border_style="cyan",
        padding=(0, 1),
        show_edge=True,
    )
    table.add_column("●", justify="center", no_wrap=True, width=3)
    table.add_column("Project", style="bold cyan", no_wrap=True)
    table.add_column("Stack", no_wrap=True)
    table.add_column("Category", style="bold yellow", no_wrap=True)
    if show_tags:
        table.add_column("Frameworks / Tags")
    table.add_column("Tasks", no_wrap=True, justify="center")
    table.add_column("Status", no_wrap=True, justify="center")
    table.add_column("Active", style="dim", no_wrap=True)
    if show_path:
        table.add_column("Path", style="dim")

    # Sort projects primarily by group, then by name
    sorted_items = sorted(
        projects.items(),
        key=lambda x: (x[1].get("group") or " General", x[0].lower()),
    )

    last_group = None
    for i, (name, info) in enumerate(sorted_items):
        raw_group = info.get("group") or "General"
        # Shorten nested group display: e.g. python_projects/cmd_tool -> cmd_tool
        display_group = raw_group.split("/")[-1] if "/" in raw_group else raw_group

        if last_group is not None and raw_group != last_group:
            table.add_section()
        last_group = raw_group

        s = info.get("status", "active")
        lang = info.get("lang")
        if not lang:
            path = info.get("path")
            if path:
                from rudra.project.classify import _detect_language
                from pathlib import Path as _Path
                lang = _detect_language(_Path(path))
        tags = info.get("tags", [])

        status_cell = _status_label(s)
        tasks_cell = _tasks_summary(info) or "[dim]—[/dim]"
        health_cell = _project_health(info)
        
        last_opened = info.get("last_opened")
        active_cell = last_opened[:10] if last_opened else "[dim]—[/dim]"
        if active_timer_project and name == active_timer_project:
            active_cell = "[bold green]⏱ ACTIVE[/bold green]"

        group_cell = f"[bold yellow]{display_group}[/bold yellow]" if display_group != "General" else "[dim]General[/dim]"

        row = [
            health_cell,
            name,
            _lang_badge(lang) or "[dim]—[/dim]",
            group_cell,
        ]
        if show_tags:
            tags_cell = " ".join(f"[cyan]{t}[/cyan]" for t in tags) if tags else "[dim]—[/dim]"
            row.append(tags_cell)

        row.extend([tasks_cell, status_cell, active_cell])
        if show_path:
            row.append(info.get("path") or "—")
        table.add_row(*row)

    return table


@app.command(name="list")
def list_projects(
    flat: bool = typer.Option(False, "--flat", "-f", help="Plain table — one row per project, all columns. Good for piping or scripting."),
    tree_view: bool = typer.Option(False, "--tree", "-t", help="Display projects in a visual directory group tree structure."),
    sort_by: str = typer.Option("name", "--sort", "-s", help="Sort projects by: name, activity, tasks, created"),
    lang: Optional[str] = typer.Option(None, "--lang", "-l", help="Filter projects by language (e.g. python, node, flutter, rust)"),
    group: Optional[str] = typer.Option(None, "--group", "-g", help="Filter projects by group folder name"),
    format_out: Optional[str] = typer.Option(None, "--format", help="Output format: 'json' or 'plain'"),
    status: Optional[str] = typer.Option(None, "--status", help="Filter by status: active, paused, archived"),
    tag: Optional[str] = typer.Option(None, "--tag", help="Filter by tag"),
    show_tags: bool = typer.Option(False, "--tags", "-T", help="Show frameworks & tags column"),
    show_archived: bool = typer.Option(False, "--archived", "-a", help="Include archived projects (hidden by default)"),
    paths: bool = typer.Option(False, "--paths", "-p", help="Show filesystem path column"),
):
    """List all projects in a clean, unified, beautifully styled dashboard table.

    Archived projects are hidden unless --archived is passed.
    Use --tree for an ASCII tree view, or --flat for a plain scriptable table.
    """
    import json
    from rich.tree import Tree
    from rudra.project.search import _all_projects
    merged = _all_projects()

    if not merged:
        console.print("[yellow]No projects found.[/yellow]\n[dim]Create one with: rudra project new <name>[/dim]")
        return

    # ── Read active timer if any ──
    from rudra.project.timelog import _load_timelog
    active_timer_data = _load_timelog().get("active")
    active_timer_proj = active_timer_data.get("project") if active_timer_data else None

    # ── Filters ───────────────────────────────────────────────────────────────
    if status:
        if status not in VALID_STATUSES:
            console.print(f"[bold red]Invalid status '{status}'. Choose: {', '.join(VALID_STATUSES)}[/bold red]")
            raise typer.Exit(1)
        merged = {n: i for n, i in merged.items() if i.get("status", "active") == status}
    elif not show_archived:
        merged = {n: i for n, i in merged.items() if i.get("status", "active") != "archived"}

    if tag:
        merged = {n: i for n, i in merged.items() if tag in i.get("tags", [])}

    if lang:
        lang_l = lang.lower()
        merged = {n: i for n, i in merged.items() if (i.get("lang") or "").lower() == lang_l or lang_l in [t.lower() for t in i.get("tags", [])]}

    if group:
        group_l = group.lower()
        merged = {n: i for n, i in merged.items() if (i.get("group") or "").lower() == group_l or group_l in (i.get("group") or "").lower()}

    if not merged:
        console.print("[yellow]No projects match the given filters.[/yellow]")
        return

    # ── JSON Export ───────────────────────────────────────────────────────────
    if format_out == "json":
        print(json.dumps(merged, indent=2, ensure_ascii=False))
        return

    # ── Tree View ─────────────────────────────────────────────────────────────
    if tree_view:
        root_tree = Tree("📁 [bold cyan]Projects Workspace[/bold cyan]")
        groups: dict[str, list[tuple[str, dict]]] = {}
        for pname, pdata in merged.items():
            grp = pdata.get("group") or "General"
            groups.setdefault(grp, []).append((pname, pdata))

        for grp_name, projs in sorted(groups.items()):
            branch = root_tree.add(f"📂 [bold yellow]{grp_name}[/bold yellow] [dim]({len(projs)})[/dim]")
            for pname, pdata in sorted(projs, key=lambda x: x[0]):
                p_lang = _lang_badge(pdata.get("lang"))
                p_tasks = _tasks_summary(pdata)
                p_health = _project_health(pdata)
                timer_str = " [bold green]⏱ ACTIVE[/bold green]" if active_timer_proj and pname == active_timer_proj else ""
                branch.add(f"{p_health} [bold]{pname}[/bold] {p_lang} {p_tasks}{timer_str}")
        console.print(root_tree)
        _print_footer(merged, show_archived)
        return

    # ── Sorting ───────────────────────────────────────────────────────────────
    def _project_sort_key(item):
        name, info = item
        if sort_by == "activity":
            return info.get("last_opened") or "0000-00-00"
        if sort_by == "tasks":
            return len([t for t in info.get("tasks", []) if t.get("task_status") != "done"])
        if sort_by == "created":
            return info.get("created") or "0000-00-00"
        return name.lower()

    if sort_by in ("activity", "tasks", "created"):
        merged = dict(sorted(merged.items(), key=_project_sort_key, reverse=(sort_by in ("activity", "tasks", "created"))))

    # ── Stats for header ──────────────────────────────────────────────────────
    all_tasks = [t for info in merged.values() for t in info.get("tasks", []) if not t.get("done")]
    high_tasks = sum(1 for t in all_tasks if t.get("priority") == "high")
    paused_count = sum(1 for i in merged.values() if i.get("status") == "paused")

    # ── Flat table (scripting mode) ───────────────────────────────────────────
    if flat:
        table = Table(show_header=True, header_style="bold dim")
        table.add_column("Name", style="bold cyan")
        table.add_column("Lang")
        table.add_column("Status")
        table.add_column("Group")
        table.add_column("Tags")
        table.add_column("Tasks")
        table.add_column("Path", style="dim")
        for name, info in sorted(merged.items()):
            s = info.get("status", "active")
            tags = info.get("tags", [])
            p_lang = tags[0] if tags else "-"
            extra = ", ".join(tags[1:]) if len(tags) > 1 else "-"
            table.add_row(
                name, p_lang, s, info.get("group") or "-",
                extra, _tasks_summary(info) or "-",
                info.get("path") or "-",
            )
        console.print(table)
        _print_footer(merged, show_archived)
        return

    # ── Summary bar ───────────────────────────────────────────────────────────
    summary_parts = [f"[bold]{len(merged)}[/bold] projects"]
    if all_tasks:
        if high_tasks:
            summary_parts.append(f"[bold red]{high_tasks} high-priority[/bold red] tasks open")
        else:
            summary_parts.append(f"[dim]{len(all_tasks)} tasks open[/dim]")
    if paused_count:
        summary_parts.append(f"[yellow]{paused_count} paused[/yellow]")
    if active_timer_proj:
        summary_parts.append(f"[bold green]⏱ Timer active on '{active_timer_proj}'[/bold green]")
    console.print("  " + "  ·  ".join(summary_parts))
    console.print()

    # ── Unified Single Table View ─────────────────────────────────────────────
    unified_table = _build_unified_project_table(
        merged, show_path=paths, show_tags=show_tags, active_timer_project=active_timer_proj
    )
    console.print(unified_table)
    _print_footer(merged, show_archived)


def _print_footer(merged: dict, show_archived: bool) -> None:
    from rudra.project.search import _all_projects
    all_p = _all_projects()
    archived_count = sum(1 for i in all_p.values() if i.get("status", "active") == "archived")
    hints = []
    if archived_count and not show_archived:
        hints.append(f"{archived_count} archived hidden  [dim]--archived[/dim]")
    if hints:
        console.print("[dim]" + "  ·  ".join(hints) + "[/dim]")


@app.command()
def remove(name: str, yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation")):
    """Remove a project from rudra's tracking (does not delete the folder)."""
    data = load()
    get_project(data, name)
    if not yes:
        confirm = typer.confirm(f"Remove '{name}' from tracking?")
        if not confirm:
            console.print("[yellow]Aborted.[/yellow]")
            raise typer.Exit(0)
    del data["projects"][name]
    save(data)
    console.print(f"[bold green]Removed project '{name}'.[/bold green]")


@app.command()
def info(name: str):
    """Show details of a project."""
    data = load()
    proj = get_project(data, name)

    s = proj.get("status", "active")
    console.print(f"[bold cyan]{name}[/bold cyan]  {_status_label(s)}")
    console.print(f"  Path:    {proj.get('path') or '-'}")
    console.print(f"  Created: {proj.get('created', '-')}")
    if proj.get("group"):
        console.print(f"  Group:   {proj['group']}")
    tags = proj.get("tags", [])
    if tags:
        console.print(f"  Tags:    {', '.join(tags)}")

    # Tasks breakdown
    tasks = proj.get("tasks", [])
    open_tasks = [t for t in tasks if not t["done"]]
    done_tasks = [t for t in tasks if t["done"]]
    if tasks:
        console.print(f"\n  [bold]Tasks[/bold] ({len(open_tasks)} open, {len(done_tasks)} done)")
        # Show open tasks sorted by priority then due
        from rudra.project.tasks import PRIORITIES, _due_display, _priority_label
        open_sorted = sorted(
            open_tasks,
            key=lambda t: (-PRIORITIES.get(t.get("priority", "medium"), 1), t.get("due") or "9999-99-99"),
        )
        for t in open_sorted[:10]:  # cap at 10 in info view
            prio = _priority_label(t.get("priority", "medium"))
            due_str = f"  due {_due_display(t.get('due'))}" if t.get("due") else ""
            console.print(f"    • {prio} {t['title']}{due_str}")
        if len(open_sorted) > 10:
            console.print(f"    [dim]… and {len(open_sorted) - 10} more. Run 'rudra project tasks {name}' to see all.[/dim]")
    else:
        console.print(f"\n  [bold]Tasks[/bold] none")

    # Notes
    notes = proj.get("notes", [])
    if notes:
        console.print(f"\n  [bold]Notes[/bold] ({len(notes)})")
        for i, n in enumerate(notes[-3:]):  # show last 3
            idx = len(notes) - len(notes[-3:]) + i
            preview = n["text"][:80] + ("…" if len(n["text"]) > 80 else "")
            console.print(f"    {idx}. {preview} [dim]({n['created'][:10]})[/dim]")
        if len(notes) > 3:
            console.print(f"    [dim]… and {len(notes) - 3} more. Run 'rudra project notes {name}' to see all.[/dim]")
    else:
        console.print(f"\n  [bold]Notes[/bold] none")


@app.command()
def edit(
    name: str,
    rename: Optional[str] = typer.Option(None, "--rename", help="Rename the project"),
    path: Optional[str] = typer.Option(None, "--path", "-p", help="Update the project's path"),
    group: Optional[str] = typer.Option(None, "--group", "-g", help="Update the group (pass '' to clear)"),
    tags: Optional[str] = typer.Option(None, "--tags", "-t", help="Replace tags (comma-separated, or '' to clear)"),
    status: Optional[str] = typer.Option(None, "--status", "-s", help="Update status: active, paused, archived"),
):
    """Edit project metadata: rename, change path/group/tags/status."""
    data = load()
    proj = get_project(data, name)
    changed = []

    if rename and rename != name:
        if rename in data["projects"]:
            console.print(f"[bold red]A project named '{rename}' already exists.[/bold red]")
            raise typer.Exit(1)
        data["projects"][rename] = data["projects"].pop(name)
        proj = data["projects"][rename]
        changed.append(f"name → {rename}")
        name = rename

    if path is not None:
        resolved = str(Path(path).expanduser().resolve())
        proj["path"] = resolved
        changed.append(f"path → {resolved}")

    if group is not None:
        proj["group"] = group or None
        changed.append(f"group → {group or '(cleared)'}")

    if tags is not None:
        tag_list = [t.strip() for t in tags.split(",")] if tags.strip() else []
        proj["tags"] = tag_list
        changed.append(f"tags → {', '.join(tag_list) or '(cleared)'}")

    if status is not None:
        if status not in VALID_STATUSES:
            console.print(f"[bold red]Invalid status '{status}'. Choose: {', '.join(VALID_STATUSES)}[/bold red]")
            raise typer.Exit(1)
        proj["status"] = status
        changed.append(f"status → {status}")

    if not changed:
        console.print("[yellow]Nothing to change — pass at least one option.[/yellow]")
        return

    save(data)
    console.print(f"[bold green]Updated '{name}':[/bold green] {', '.join(changed)}")


@app.command()
def tag(
    name: str,
    add: Optional[str] = typer.Option(None, "--add", "-a", help="Tag(s) to add (comma-separated)"),
    remove: Optional[str] = typer.Option(None, "--remove", "-r", help="Tag(s) to remove (comma-separated)"),
):
    """Add or remove tags on a project without replacing the full tag list."""
    data = load()
    proj = get_project(data, name)
    current_tags: list[str] = proj.setdefault("tags", [])
    changed = []

    if add:
        new_tags = [t.strip() for t in add.split(",") if t.strip()]
        for t in new_tags:
            if t not in current_tags:
                current_tags.append(t)
                changed.append(f"+{t}")

    if remove:
        rm_tags = [t.strip() for t in remove.split(",") if t.strip()]
        for t in rm_tags:
            if t in current_tags:
                current_tags.remove(t)
                changed.append(f"-{t}")

    if not changed:
        console.print(f"[yellow]No changes. Current tags: {', '.join(current_tags) or '(none)'}[/yellow]")
        return

    save(data)
    console.print(f"[bold green]Tags updated for '{name}': {', '.join(changed)}[/bold green]")
    console.print(f"[dim]Current tags: {', '.join(current_tags) or '(none)'}[/dim]")
