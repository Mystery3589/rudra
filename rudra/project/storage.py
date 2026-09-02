"""Persistence: projects.json (tracked projects/tasks/notes) and config.json
(settings like the configured projects directory).

Backward-compatible: projects saved before the upgrade may be missing the
'tags', 'status', 'priority', 'due', 'id', 'task_status', 'sprints',
'activity', 'last_opened', 'pinned_notes' fields — _normalise_project()
fills in safe defaults on load so the rest of the code never has to guard.
"""

import json
import uuid
from datetime import datetime
from pathlib import Path

import typer

from rudra.project._app import console

DATA_DIR = Path.home() / ".rudra"
DATA_FILE = DATA_DIR / "projects.json"
CONFIG_FILE = DATA_DIR / "config.json"


def _short_id() -> str:
    """Generate a short 6-char task ID (e.g. 'a3f9c2')."""
    return uuid.uuid4().hex[:6]


def _normalise_task(task: dict) -> dict:
    """Fill in fields added to tasks after the initial release."""
    task.setdefault("priority", "medium")
    task.setdefault("due", None)
    task.setdefault("created", datetime.now().isoformat(timespec="seconds"))
    task.setdefault("done", False)
    task.setdefault("pinned", False)
    # Task status: todo / in-progress / done (richer than binary done flag)
    if task.get("done") and "task_status" not in task:
        task["task_status"] = "done"
    task.setdefault("task_status", "todo")
    # Stable short ID so tasks can be referenced by id instead of index
    task.setdefault("id", _short_id())
    return task


def _normalise_project(proj: dict) -> dict:
    """Fill in any fields added after the initial release."""
    proj.setdefault("tags", [])
    proj.setdefault("status", "active")
    proj.setdefault("tasks", [])
    proj.setdefault("notes", [])
    proj.setdefault("lang", None)
    proj.setdefault("last_opened", None)
    proj.setdefault("sprints", [])
    proj.setdefault("activity", [])

    # Normalise tasks
    for task in proj["tasks"]:
        _normalise_task(task)

    # Normalise notes: add pinned flag
    for note in proj["notes"]:
        note.setdefault("pinned", False)
        note.setdefault("tags", [])

    return proj


def _log_activity(proj: dict, event: str, detail: str = "") -> None:
    """Append an activity event to a project's activity log."""
    proj.setdefault("activity", [])
    proj["activity"].append({
        "event": event,
        "detail": detail,
        "at": datetime.now().isoformat(timespec="seconds"),
    })
    # Cap at 200 most recent events
    if len(proj["activity"]) > 200:
        proj["activity"] = proj["activity"][-200:]


def load() -> dict:
    if not DATA_FILE.exists():
        return {"projects": {}}
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    for proj in data.get("projects", {}).values():
        _normalise_project(proj)
    return data


def save(data: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DATA_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        return {}
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def save_config(config: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")


def get_projects_dir() -> str | None:
    """The directory rudra treats as the parent folder for projects, if configured."""
    return load_config().get("projects_dir")


def get_project(data: dict, name: str) -> dict:
    if name in data["projects"]:
        return data["projects"][name]

    # Try case-insensitive / short name prefix match
    name_l = name.lower()
    for pname, pdata in data["projects"].items():
        if pname.lower() == name_l or pname.lower().startswith(f"{name_l}-"):
            return pdata

    # Check discovered projects live
    try:
        from rudra.project.search import _all_projects
        all_p = _all_projects()
        if name in all_p:
            data["projects"][name] = all_p[name]
            _normalise_project(data["projects"][name])
            save(data)
            return data["projects"][name]
        for pname, pdata in all_p.items():
            if pname.lower() == name_l or pname.lower().startswith(f"{name_l}-"):
                data["projects"][pname] = pdata
                _normalise_project(data["projects"][pname])
                save(data)
                return data["projects"][pname]
    except Exception:
        pass

    console.print(f"[bold red]No project named '{name}'.[/bold red]")
    raise typer.Exit(1)


def find_task_by_id(proj: dict, task_id: str) -> tuple[int, dict] | None:
    """Find a task by its short ID. Returns (index, task) or None."""
    for i, t in enumerate(proj["tasks"]):
        if t.get("id", "") == task_id:
            return i, t
    return None
