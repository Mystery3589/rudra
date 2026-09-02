"""Shared Typer app + console for the system package, so packages.py and
services.py can both register commands onto the same app without circular
imports between them."""

import typer
from rich.console import Console

app = typer.Typer(help="System shortcuts: update, upgrade, services, etc.")
console = Console()
