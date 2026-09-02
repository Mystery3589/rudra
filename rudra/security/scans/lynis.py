"""Lynis system audit."""

import typer

from rudra.shell import ensure_tool, have, run
from rudra.security._app import console
from rudra.security.scans._app import scan_app


def run_lynis_audit() -> bool:
    """Run Lynis audit if available. Returns True if it ran."""
    if not have("lynis"):
        console.print("[dim]lynis not installed, skipping.[/dim]")
        return False
    run(["sudo", "lynis", "audit", "system"], "Running Lynis audit", check=False)
    return True


@scan_app.command("lynis")
def scan_lynis():
    """Run a Lynis system audit."""
    if not have("lynis"):
        if not ensure_tool("lynis", "lynis"):
            raise typer.Exit(1)
    if not run_lynis_audit():
        raise typer.Exit(1)
