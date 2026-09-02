"""'rudra project init': scan a directory for projects and register them.

Key improvements over the original:
- Rich table preview showing detected language/stack per project
- Auto-tags from language detection flow into projects.json
- --select mode: pick individual projects instead of all-or-nothing
- --path: scan any directory without changing global config
- --refresh: re-scan to update paths of already-registered projects
- Duplicate name collision handling (warns and suffixes with folder name)
- sudo fallback for permission-denied folders
"""

import os
import stat
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional

import typer
from rich.table import Table

from rudra.project._app import app, console
from rudra.project.classify import (
    _candidate_init_dirs,
    _detect_language,
    _detect_tags,
    _read_native_project_name,
)
from rudra.project.markers import scaffold_project_files, write_marker_file
from rudra.project.storage import get_projects_dir, load, save


# ---------------------------------------------------------------------------
# Permission helpers
# ---------------------------------------------------------------------------

import getpass
import platform

def _folder_owner(folder: Path) -> str:
    try:
        s = folder.stat()
        import pwd, grp  # type: ignore
        return f"{pwd.getpwuid(s.st_uid).pw_name}:{grp.getgrgid(s.st_gid).gr_name}"
    except Exception:
        try:
            return getpass.getuser()
        except Exception:
            return "?"


def _folder_mode(folder: Path) -> str:
    try:
        return oct(stat.S_IMODE(folder.stat().st_mode))[2:]
    except Exception:
        return "?"


def _diagnose_permission(folder: Path) -> str:
    if platform.system() == "Windows":
        return f"Access denied to '{folder}'. Run terminal as Administrator or check folder security settings."
    owner = _folder_owner(folder)
    mode = _folder_mode(folder)
    me = os.getenv("USER") or os.getenv("LOGNAME") or "you"
    return f"owned by {owner}, mode {mode} — run: sudo chown -R {me}:{me} {folder}"


def _write_with_sudo(folder: Path, name: str, group: str | None, scaffold: bool) -> tuple[bool, str]:
    marker = folder / "project.toml"
    if marker.exists():
        return True, ""
    lines = ["[project]", f'name = "{name}"']
    if group:
        lines.append(f'group = "{group}"')
    lines.append(f'created = "{datetime.now().isoformat(timespec="seconds")}"')
    lines.append("")
    result = subprocess.run(
        ["sudo", "tee", str(marker)],
        input="\n".join(lines),
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        return False, result.stderr.strip() or "sudo tee failed"
    if scaffold:
        for fname, content in [
            ("README.md", f"# {name}\n\n"),
            (".gitignore", "__pycache__/\n*.pyc\n.venv/\nvenv/\nnode_modules/\ndist/\nbuild/\n*.egg-info/\n.DS_Store\n"),
        ]:
            f = folder / fname
            if not f.exists():
                subprocess.run(["sudo", "tee", str(f)], input=content, capture_output=True, text=True)
    return True, ""


# ---------------------------------------------------------------------------
# Preview table
# ---------------------------------------------------------------------------

_LANG_COLORS: dict[str, str] = {
    "python": "yellow",
    "node": "green",
    "typescript": "cyan",
    "rust": "red",
    "go": "cyan",
    "java": "red",
    "kotlin": "magenta",
    "scala": "red",
    "swift": "yellow",
    "elixir": "magenta",
    "ruby": "red",
    "php": "blue",
    "haskell": "magenta",
    "lua": "blue",
    "c": "dim",
    "cpp": "dim",
    "dotnet": "magenta",
    "flutter": "cyan",
    "dart": "cyan",
    "go": "cyan",
    "docker": "blue",
    "terraform": "magenta",
    "git": "dim",
}


def _lang_badge(lang: str | None) -> str:
    if not lang:
        return "[dim]?[/dim]"
    color = _LANG_COLORS.get(lang, "white")
    return f"[{color}]{lang}[/{color}]"


def _action_label(has_indicator: bool, writable: bool) -> str:
    if has_indicator:
        return "[green]register[/green]"
    if not writable:
        return "[yellow]register + sudo[/yellow]"
    return "[green]register + marker[/green]"


def _build_preview_table(
    candidates: list[tuple[Path, str | None, bool, list[str]]],
    existing_names: set[str],
    existing_paths: set[str],
) -> Table:
    table = Table(title="Projects found", show_lines=False, box=None, padding=(0, 1))
    table.add_column("#", justify="right", style="dim", no_wrap=True)
    table.add_column("Name", style="bold cyan", no_wrap=True)
    table.add_column("Language", no_wrap=True)
    table.add_column("Tags", no_wrap=True)
    table.add_column("Action", no_wrap=True)
    table.add_column("Path", style="dim")

    for i, (folder, group, has_indicator, tags) in enumerate(candidates, 1):
        name = _read_native_project_name(folder) if has_indicator else None
        name = name or folder.name
        lang = tags[0] if tags else None
        extra_tags = tags[1:] if len(tags) > 1 else []
        tags_str = " ".join(f"[dim]{t}[/dim]" for t in extra_tags) if extra_tags else "[dim]-[/dim]"

        writable = os.access(folder, os.W_OK)
        action = _action_label(has_indicator, writable)

        # Collision warning (name taken by a different path)
        display_name = name
        if name in existing_names:
            display_name = f"{name} [bold red](name clash!)[/bold red]"

        table.add_row(str(i), display_name, _lang_badge(lang), tags_str, action, str(folder))

    return table


# ---------------------------------------------------------------------------
# Selective picker
# ---------------------------------------------------------------------------

def _pick_indices(total: int) -> list[int] | None:
    """Prompt the user to pick a subset of candidates by number.
    Returns a list of 0-based indices, or None if the user aborts."""
    console.print(
        "\n[bold]Enter numbers to register (e.g. [cyan]1 3 5[/cyan] or [cyan]1-5[/cyan] or [cyan]all[/cyan]):[/bold]"
    )
    raw = typer.prompt("Selection", default="all")
    raw = raw.strip().lower()
    if raw in ("", "all"):
        return list(range(total))
    if raw in ("none", "q", "quit", "abort"):
        return None

    indices: list[int] = []
    for part in raw.replace(",", " ").split():
        if "-" in part:
            try:
                a, b = part.split("-", 1)
                indices.extend(range(int(a) - 1, int(b)))
            except ValueError:
                console.print(f"[yellow]Skipping invalid range: {part}[/yellow]")
        else:
            try:
                indices.append(int(part) - 1)
            except ValueError:
                console.print(f"[yellow]Skipping invalid number: {part}[/yellow]")

    # Clamp to valid range and deduplicate
    return sorted(set(i for i in indices if 0 <= i < total))


# ---------------------------------------------------------------------------
# Refresh helpers
# ---------------------------------------------------------------------------

def _refresh_registered(root: Path, data: dict) -> tuple[int, int]:
    """Walk `root` looking for projects that are already registered but whose
    stored path no longer exists (moved). If we find the folder under `root`
    by name/marker, update the stored path.

    Returns (updated_count, not_found_count).
    """
    updated = 0
    not_found = 0

    # Build a map of folder name → new path for all folders under root
    folder_map: dict[str, Path] = {}
    for p in root.rglob("*"):
        if p.is_dir():
            folder_map[p.name] = p

    for proj_name, proj in data["projects"].items():
        stored_path = Path(proj.get("path", ""))
        if stored_path.exists():
            continue  # still good

        # Try to find the folder under root
        candidate = folder_map.get(proj_name) or folder_map.get(stored_path.name)
        if candidate and candidate.is_dir():
            old = proj["path"]
            proj["path"] = str(candidate)
            console.print(
                f"  [cyan]{proj_name}[/cyan]: path updated\n"
                f"    [dim]was: {old}[/dim]\n"
                f"    [dim]now: {candidate}[/dim]"
            )
            updated += 1
        else:
            console.print(f"  [yellow]{proj_name}[/yellow]: [dim]path gone, could not locate under root[/dim]")
            not_found += 1

    return updated, not_found


# ---------------------------------------------------------------------------
# Main command
# ---------------------------------------------------------------------------

@app.command()
def init(
    path: Optional[str] = typer.Option(
        None, "--path", "-p",
        help="Directory to scan (overrides the configured projects directory for this run only).",
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip all confirmation prompts."),
    clean: bool = typer.Option(
        False, "--clean", "--prune",
        help="Clean and prune stale/deleted project entries from the registry.",
    ),
    select: bool = typer.Option(
        False, "--select", "-s",
        help="Interactively pick which discovered projects to register instead of taking all.",
    ),
    scaffold: bool = typer.Option(
        False, "--scaffold",
        help="Also write .gitignore/README.md for code-only folders that don't have them.",
    ),
    include_empty: bool = typer.Option(
        False, "--include-empty",
        help="Also register folders with no manifest and no source code (asset/notes folders). Off by default.",
    ),
    use_sudo: bool = typer.Option(
        False, "--sudo",
        help="For folders without write permission, retry with sudo instead of skipping.",
    ),
    refresh: bool = typer.Option(
        False, "--refresh",
        help="Re-scan to find registered projects whose paths have moved, and update them.",
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run",
        help="Show what would be registered without actually writing anything.",
    ),
):
    """Scan your projects directory, detect languages/frameworks, and register everything.

    Shows a table with detected language/stack per project before asking for
    confirmation. Use --select to cherry-pick which projects to register.
    Use --clean to remove entries whose folders were deleted from disk.
    Use --refresh to fix paths of already-registered projects that have moved.
    """
    # --- resolve scan root ---
    if path:
        root = Path(path).expanduser().resolve()
    else:
        configured = get_projects_dir()
        if not configured:
            console.print(
                "[bold red]No projects directory configured.[/bold red]\n"
                "Set one with: [cyan]rudra project dir <path>[/cyan]\n"
                "Or pass [cyan]--path <dir>[/cyan] to scan a specific directory."
            )
            raise typer.Exit(1)
        root = Path(configured)

    if not root.is_dir():
        console.print(f"[bold red]Directory does not exist:[/bold red] {root}")
        raise typer.Exit(1)

    data = load()

    # --- prune/clean mode ---
    if clean:
        stale_keys = [k for k, p in data["projects"].items() if not Path(p.get("path", "")).exists()]
        if stale_keys:
            for k in stale_keys:
                del data["projects"][k]
            save(data)
            console.print(f"[bold green]✓ Pruned {len(stale_keys)} stale project(s) from registry:[/bold green] {', '.join(stale_keys)}")
        else:
            console.print("[green]✓ No stale projects to prune — all paths are valid.[/green]")

    # --- refresh mode ---
    if refresh:
        console.print(f"[bold cyan]Refreshing registered project paths under {root}…[/bold cyan]")
        stale = [n for n, p in data["projects"].items() if not Path(p.get("path", "")).exists()]
        if not stale:
            console.print("[green]All registered projects have valid paths — nothing to refresh.[/green]")
            return
        console.print(f"[yellow]{len(stale)} project(s) with missing paths:[/yellow]")
        updated, not_found = _refresh_registered(root, data)
        if updated and not dry_run:
            save(data)
        console.print()
        if updated:
            console.print(f"[bold green]{updated} path(s) updated.[/bold green]")
        if not_found:
            console.print(f"[yellow]{not_found} project(s) could not be located — remove them with 'rudra project remove <name>' if they're gone.[/yellow]")
        return

    # --- discover candidates ---
    all_candidates = _candidate_init_dirs(root, include_empty=include_empty)

    existing_names = set(data["projects"].keys())
    existing_paths = {p.get("path", "") for p in data["projects"].values()}

    # Split into new vs already-registered right away
    new_candidates = [c for c in all_candidates if str(c[0]) not in existing_paths]
    already_count = len(all_candidates) - len(new_candidates)

    if not all_candidates:
        console.print(
            "[green]Nothing to do[/green] — no project folders found under this directory.\n"
            "[dim](Use --include-empty to also register asset/notes folders, "
            "or --refresh to fix moved paths.)[/dim]"
        )
        return

    if not new_candidates:
        console.print(
            f"[bold green]✓ All {already_count} project(s) already registered.[/bold green]\n"
            f"[dim]Use --refresh to fix paths that have moved, or 'rudra project list' to see them.[/dim]"
        )
        return

    # Only show the table for genuinely new projects
    candidates = new_candidates
    if already_count:
        console.print(f"[dim]{already_count} already registered — not shown.[/dim]\n")

    # --- preview table ---
    console.print(f"[bold]Scanning:[/bold] {root}\n")
    table = _build_preview_table(candidates, existing_names, existing_paths)
    console.print(table)
    console.print()

    if dry_run:
        console.print(f"[dim]Dry run — {len(candidates)} new project(s) found, nothing written.[/dim]")
        return

    # --- selection ---
    if select:
        chosen_indices = _pick_indices(len(candidates))
        if chosen_indices is None:
            console.print("[yellow]Aborted.[/yellow]")
            raise typer.Exit(0)
        candidates = [candidates[i] for i in chosen_indices]
        if not candidates:
            console.print("[yellow]Nothing selected.[/yellow]")
            raise typer.Exit(0)
    elif not yes:
        confirm = typer.confirm(f"Register all {len(candidates)} project(s)?")
        if not confirm:
            console.print("[yellow]Aborted.[/yellow]")
            raise typer.Exit(0)

    # --- registration loop ---
    created = 0
    registered_native = 0
    sudo_created = 0
    skipped_already = 0
    name_collisions: list[str] = []
    skipped_perm: list[tuple[Path, str]] = []
    skipped_other: list[tuple[Path, str]] = []

    for folder, group, has_indicator, tags in candidates:
        # Skip if this exact path is already registered
        if str(folder) in existing_paths:
            skipped_already += 1
            continue

        name = (_read_native_project_name(folder) if has_indicator else None) or folder.name
        primary_lang = tags[0] if tags else None

        # Resolve name collision: suffix with parent folder name
        if name in data["projects"] and str(folder) not in existing_paths:
            original_name = name
            parent_suffix = folder.parent.name
            name = f"{name}-{parent_suffix}" if parent_suffix != root.name else f"{name}-{folder.name}"
            name_collisions.append(f"'{original_name}' → '{name}' (collision avoided)")

        if has_indicator:
            # Native manifest: just register in projects.json, no marker file
            data["projects"][name] = {
                "path": str(folder),
                "group": group,
                "tags": tags,
                "lang": primary_lang,
                "status": "active",
                "created": datetime.now().isoformat(timespec="seconds"),
                "tasks": [],
                "notes": [],
            }
            registered_native += 1
            continue

        # Code-only folder: needs a project.toml marker
        try:
            write_marker_file(folder, name, group, tags if tags else None)
            if scaffold:
                scaffold_project_files(folder, name)
            data["projects"][name] = {
                "path": str(folder),
                "group": group,
                "tags": tags,
                "lang": primary_lang,
                "status": "active",
                "created": datetime.now().isoformat(timespec="seconds"),
                "tasks": [],
                "notes": [],
            }
            created += 1

        except PermissionError:
            if use_sudo:
                ok, err = _write_with_sudo(folder, name, group, scaffold)
                if ok:
                    data["projects"][name] = {
                        "path": str(folder),
                        "group": group,
                        "tags": tags,
                        "lang": primary_lang,
                        "status": "active",
                        "created": datetime.now().isoformat(timespec="seconds"),
                        "tasks": [],
                        "notes": [],
                    }
                    sudo_created += 1
                else:
                    skipped_perm.append((folder, f"sudo also failed: {err}"))
            else:
                skipped_perm.append((folder, _diagnose_permission(folder)))

        except FileNotFoundError as e:
            skipped_other.append((folder, f"folder disappeared: {e}"))

        except OSError as e:
            skipped_other.append((folder, f"OS error {e.errno}: {e.strerror}"))

    if registered_native or created or sudo_created:
        save(data)

    # --- summary ---
    console.print()

    if name_collisions:
        console.print("[bold yellow]Name collisions resolved:[/bold yellow]")
        for msg in name_collisions:
            console.print(f"  [yellow]→ {msg}[/yellow]")
        console.print()

    total_registered = registered_native + created + sudo_created
    if total_registered:
        parts = [f"[bold green]{total_registered} project(s) registered[/bold green]"]
        details = []
        if registered_native:
            details.append(f"{registered_native} native manifest")
        if created:
            details.append(f"{created} marker written")
        if sudo_created:
            details.append(f"{sudo_created} via sudo")
        if details:
            parts.append(f"[dim]({', '.join(details)})[/dim]")
        console.print(" ".join(parts))
        console.print("[dim]Run 'rudra project list' to see them.[/dim]")

    if skipped_already:
        console.print(f"[dim]{skipped_already} already registered — skipped.[/dim]")

    if skipped_perm:
        console.print(f"\n[bold yellow]{len(skipped_perm)} folder(s) skipped — permission denied:[/bold yellow]")
        for folder, diag in skipped_perm:
            console.print(f"  [yellow]{folder.name}[/yellow]  [dim]{diag}[/dim]")
        if not use_sudo:
            console.print(
                "\n[dim]Re-run with [cyan]--sudo[/cyan] to write these with elevated permissions, "
                "or fix ownership first: [cyan]sudo chown -R $USER:$USER <folder>[/cyan][/dim]"
            )

    if skipped_other:
        console.print(f"\n[bold red]{len(skipped_other)} folder(s) skipped — unexpected error:[/bold red]")
        for folder, reason in skipped_other:
            console.print(f"  [red]{folder.name}[/red]  [dim]{reason}[/dim]")

    if not (total_registered or skipped_perm or skipped_other or skipped_already):
        console.print("[yellow]Nothing was written — all candidates may already have markers.[/yellow]")
