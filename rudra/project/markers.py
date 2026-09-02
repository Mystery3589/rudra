"""Reading and writing project.toml marker files, plus generic project scaffolding
(.gitignore/README.md) shared by both 'project new' and 'project init'."""

from datetime import datetime
from pathlib import Path

try:
    import tomllib
except ImportError:
    import tomli as tomllib

from rudra.project._app import MARKER_FILE


def write_marker_file(folder: Path, name: str, group: str | None, tags: list[str] | None = None) -> None:
    """Write a project.toml marker file identifying `folder` as a rudra project.
    Never overwrites an existing project.toml — if one is already present, this
    is a no-op. The filter in _candidate_init_dirs should have already excluded
    such folders, but this guard makes it impossible regardless of call path."""
    marker = folder / MARKER_FILE
    if marker.exists():
        return
    lines = ["[project]", f'name = "{name}"']
    if group:
        lines.append(f'group = "{group}"')
    lines.append(f'created = "{datetime.now().isoformat(timespec="seconds")}"')
    if tags:
        tags_str = ", ".join(f'"{t}"' for t in tags)
        lines.append(f"tags = [{tags_str}]")
    lines.append("")
    (folder / MARKER_FILE).write_text("\n".join(lines))


def read_marker_file(path: Path) -> dict | None:
    """Parse a project.toml marker file. Returns the [project] table, or None if invalid."""
    try:
        data = tomllib.loads(path.read_text())
        return data.get("project")
    except Exception:
        return None


def scaffold_project_files(folder: Path, name: str) -> None:
    """Create a .gitignore and README.md alongside the marker file, if they don't already exist."""
    readme = folder / "README.md"
    if not readme.exists():
        readme.write_text(f"# {name}\n\n")

    gitignore = folder / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(
            "__pycache__/\n*.pyc\n.venv/\nvenv/\nnode_modules/\ndist/\nbuild/\n*.egg-info/\n.DS_Store\n"
        )
