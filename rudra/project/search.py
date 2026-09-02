"""Fuzzy project search and 'project open'."""

import difflib
import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from rudra.project._app import app, console
from rudra.project.classify import _discover_marker_projects
from rudra.project.storage import get_projects_dir, load, save

# ---------------- Fuzzy search / open ----------------

def _all_projects() -> dict[str, dict]:
    """Unified view of every known project: rudra-tracked entries merged with
    anything discovered live under the configured projects directory.

    Deduplicates entries that point to the exact same filesystem path,
    keeping the cleanest/shortest project name and merging tasks/notes.
    Prunes stale non-existent paths from projects.json.
    """
    data = load()
    by_path: dict[str, tuple[str, dict]] = {}
    stale: list[str] = []

    # 1. Process tracked projects from projects.json
    for name, proj in list(data.get("projects", {}).items()):
        raw_path = proj.get("path")
        if not raw_path:
            continue
        p = Path(raw_path).expanduser().resolve()
        if not p.exists():
            stale.append(name)
            continue

        canon_path = str(p)
        clean_name = p.name if not name.startswith("rudra-") else (name if name.startswith("rudra-") and p.name == "rudra" else p.name)
        if clean_name == "rudra" and name == "rudra-cmd_tool":
            clean_name = "rudra"

        item = {
            "name": name,
            "path": canon_path,
            "group": proj.get("group"),
            "tags": proj.get("tags", []),
            "status": proj.get("status", "active"),
            "tasks": proj.get("tasks", []),
            "notes": proj.get("notes", []),
            "created": proj.get("created", ""),
            "lang": proj.get("lang"),
            "last_opened": proj.get("last_opened"),
            "sprints": proj.get("sprints", []),
            "activity": proj.get("activity", []),
            "source": "tracked",
        }

        if canon_path in by_path:
            # Merge: keep the cleaner name and combine tasks/notes
            existing_name, existing_item = by_path[canon_path]
            # If the new name is cleaner (shorter or matches folder name)
            chosen_name = clean_name if len(clean_name) <= len(existing_name) else existing_name
            # Merge tasks without duplicate IDs
            existing_task_ids = {t.get("id") for t in existing_item["tasks"]}
            for t in item["tasks"]:
                if t.get("id") not in existing_task_ids:
                    existing_item["tasks"].append(t)
            # Combine tags
            existing_item["tags"] = sorted(list(set(existing_item["tags"] + item["tags"])))
            existing_item["name"] = chosen_name
            if item.get("last_opened") and not existing_item.get("last_opened"):
                existing_item["last_opened"] = item["last_opened"]
            by_path[canon_path] = (chosen_name, existing_item)
        else:
            by_path[canon_path] = (clean_name, item)

    # 2. Discover live markers / native projects under projects_dir
    projects_dir = get_projects_dir()
    if projects_dir:
        discovered = _discover_marker_projects(Path(projects_dir))
        for disc_name, info in discovered.items():
            dp = Path(info["path"]).expanduser().resolve()
            if not dp.exists():
                continue
            canon_path = str(dp)
            disc_tags = info.get("tags", [])
            disc_lang = disc_tags[0] if disc_tags else None
            disc_extra = disc_tags[1:] if len(disc_tags) > 1 else []

            if canon_path in by_path:
                curr_name, curr_item = by_path[canon_path]
                if not curr_item.get("lang") and disc_lang:
                    curr_item["lang"] = disc_lang
                for t in disc_extra:
                    if t not in curr_item["tags"]:
                        curr_item["tags"].append(t)
                if not curr_item.get("group") and info.get("group"):
                    curr_item["group"] = info.get("group")
            else:
                by_path[canon_path] = (
                    disc_name,
                    {
                        "name": disc_name,
                        "path": canon_path,
                        "group": info.get("group"),
                        "tags": disc_extra,
                        "lang": disc_lang,
                        "status": "active",
                        "tasks": [],
                        "notes": [],
                        "created": "",
                        "last_opened": None,
                        "sprints": [],
                        "activity": [],
                        "source": "marker",
                    },
                )

    # Clean up stale entries and normalize projects.json keys
    if stale:
        for s in stale:
            data["projects"].pop(s, None)
        save(data)

    merged: dict[str, dict] = {}
    for canon_path, (pname, pinfo) in by_path.items():
        merged[pname] = pinfo

    return merged


def _candidate_projects() -> dict[str, str]:
    """Map of name -> path, derived from the unified project view (for fuzzy search/open)."""
    return {name: info["path"] for name, info in _all_projects().items() if info.get("path")}


def _fuzzy_match(query: str, candidates: dict[str, str], limit: int = 5) -> list[tuple[str, str, float]]:
    """Rank candidates by fuzzy similarity to query. Returns (name, path, score) sorted best-first."""
    query_l = query.lower()
    scored = []
    for name, path in candidates.items():
        name_l = name.lower()
        if query_l in name_l:
            # Substring match: strong score, prefer shorter/closer names
            score = 0.9 + (len(query_l) / max(len(name_l), 1)) * 0.1
        else:
            score = difflib.SequenceMatcher(None, query_l, name_l).ratio()
        scored.append((name, path, score))
    scored.sort(key=lambda t: t[2], reverse=True)
    return [s for s in scored if s[2] > 0.3][:limit]


def get_user_shell() -> str:
    """Return the user's interactive shell across Linux, macOS, and Windows."""
    import platform
    if platform.system() == "Windows":
        for cand in ("pwsh.exe", "powershell.exe", "cmd.exe"):
            if shutil.which(cand):
                return cand
        return os.environ.get("COMSPEC", "cmd.exe")
    return os.environ.get("SHELL") or shutil.which("zsh") or shutil.which("bash") or "/bin/sh"


@app.command(name="open")
def open_project(
    query: str,
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation if there's a single strong match"),
    editor: Optional[str] = typer.Option(None, "--editor", "-e", help="Open project directory in an editor (e.g. code, nvim, zed, cursor, helix)"),
    print_path: bool = typer.Option(
        False, "--print-path",
        help="Print only the resolved path to stdout (for shell integration), instead of opening a subshell."
    ),
):
    """Fuzzy-search your projects and open the best match.

    By default this opens a new shell in that project's directory (type 'exit'
    to return). Pass --editor <cmd> (or -e code) to open in your editor.
    """
    err = Console(stderr=True)

    candidates = _candidate_projects()
    if not candidates:
        err.print("[yellow]No projects with a known path yet. Use 'rudra project new <name> -p <path>' or set 'rudra project dir'.[/yellow]")
        raise typer.Exit(1)

    matches = _fuzzy_match(query, candidates)
    if not matches:
        err.print(f"[yellow]No project matches '{query}'.[/yellow]")
        raise typer.Exit(1)

    name, path, score = matches[0]

    if not Path(path).is_dir():
        err.print(f"[bold red]'{name}' points to a missing path: {path}[/bold red]")
        raise typer.Exit(1)

    if len(matches) > 1 and not (yes and score > 0.9):
        err.print("[bold cyan]Multiple possible matches:[/bold cyan]")
        for i, (n, p, s) in enumerate(matches, 1):
            err.print(f"  [{i}] {n}  [dim]{p}[/dim]")
        choice = typer.prompt("Open which one? (number, or Enter for 1)", default="1", err=True)
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(matches):
                name, path, score = matches[idx]
        except ValueError:
            pass

    # Update last_opened and log activity
    from datetime import datetime
    from rudra.project.storage import load, save, _log_activity
    try:
        data = load()
        if name in data["projects"]:
            proj = data["projects"][name]
            proj["last_opened"] = datetime.now().isoformat(timespec="seconds")
            _log_activity(proj, "project_opened", f"Opened via {'editor (' + editor + ')' if editor else 'shell'}")
            save(data)
            
            # Show mini-briefing
            open_tasks = [t for t in proj.get("tasks", []) if t.get("task_status") != "done"]
            if open_tasks:
                err.print(f"[bold yellow]⚡ {len(open_tasks)} open task(s) on '{name}':[/bold yellow]")
                for t in open_tasks[:3]:
                    err.print(f"  • {t['title']}")
                if len(open_tasks) > 3:
                    err.print(f"  [dim]… and {len(open_tasks) - 3} more.[/dim]")
    except Exception:
        pass

    if print_path:
        typer.echo(path)
        return

    if editor:
        ed_bin = shutil.which(editor) or os.environ.get("EDITOR", "nano")
        err.print(f"[bold green]Opening '{name}' in {editor}...[/bold green] [dim]({path})[/dim]")
        subprocess.run([ed_bin, path])
        return

    err.print(f"[bold green]Opening '{name}'[/bold green] [dim]({path})[/dim]")
    err.print("[dim]You're now in a subshell. Type 'exit' to return.[/dim]")

    shell = get_user_shell()
    subprocess.run([shell], cwd=path)
