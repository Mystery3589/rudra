"""Shared Typer app + console + marker filename for the project package, so
every submodule (storage, markers, classify, lifecycle, tasks, notes,
search, settings) can use the same instances without circular imports."""

import typer
from rich.console import Console

app = typer.Typer(help="Lightweight project & task management.")
console = Console()

MARKER_FILE = "project.toml"
