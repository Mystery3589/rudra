"""'rudra project dir': set/show the directory rudra treats as your projects root."""

from pathlib import Path

import typer

from rudra.project._app import app, console
from rudra.project.storage import load_config, save_config

# ---------------- Settings ----------------

@app.command()
def dir(
    path: str = typer.Argument(None, help="Directory to use as the projects root. Omit to show the current setting."),
    clear: bool = typer.Option(False, "--clear", help="Clear the configured projects directory."),
):
    """Set or show the directory rudra considers as your projects folder."""
    config = load_config()

    if clear:
        config.pop("projects_dir", None)
        save_config(config)
        console.print("[bold green]Cleared projects directory setting.[/bold green]")
        return

    if path is None:
        current = config.get("projects_dir")
        if current:
            console.print(f"Projects directory: [bold cyan]{current}[/bold cyan]")
        else:
            console.print("[yellow]No projects directory set. Use 'rudra project dir <path>' to set one.[/yellow]")
        return

    resolved = str(Path(path).expanduser().resolve())
    if not Path(resolved).is_dir():
        console.print(f"[bold red]'{resolved}' is not a directory.[/bold red]")
        raise typer.Exit(1)

    config["projects_dir"] = resolved
    save_config(config)
    console.print(f"[bold green]Projects directory set to {resolved}[/bold green]")
    console.print("[dim]'rudra project new <name>' will now default its path under this directory.[/dim]")


