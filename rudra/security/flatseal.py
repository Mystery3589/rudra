"""Flatseal (Flatpak permissions manager) launcher."""

import typer

from rudra.shell import capture, ensure_tool, have, run
from rudra.security._app import app, console


@app.command()
def flatseal():
    """Launch Flatseal (Flatpak permissions manager), installing it if missing."""
    if not ensure_tool("flatpak", "flatpak"):
        raise typer.Exit(1)

    code, out = capture(["flatpak", "list", "--app", "--columns=application"])
    if "com.github.tchx84.Flatseal" not in out:
        run(["flatpak", "install", "-y", "flathub", "com.github.tchx84.Flatseal"], "Installing Flatseal")

    run(["flatpak", "run", "com.github.tchx84.Flatseal"], "Launching Flatseal")
