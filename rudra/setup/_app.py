"""Shared Typer app + console for the setup package."""

import typer
from rich.console import Console

app = typer.Typer(help="Fresh Linux setup wizard — walks through shell, tools, editor, fonts, dev stacks, dotfiles, and security.")
console = Console()
