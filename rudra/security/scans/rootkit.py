"""Rootkit scanning via rkhunter and/or chkrootkit."""

import typer

from rudra.shell import have, run
from rudra.security._app import console
from rudra.security.scans._app import scan_app


def run_rootkit_scans() -> bool:
    """Run available rootkit scanners. Returns True if at least one ran."""
    ran_any = False
    if have("rkhunter"):
        run(["sudo", "rkhunter", "--check", "--sk"], "Running rkhunter", check=False)
        ran_any = True
    else:
        console.print("[dim]rkhunter not installed, skipping.[/dim]")

    if have("chkrootkit"):
        run(["sudo", "chkrootkit"], "Running chkrootkit", check=False)
        ran_any = True
    else:
        console.print("[dim]chkrootkit not installed, skipping.[/dim]")

    return ran_any


@scan_app.command("rootkit")
def scan_rootkit():
    """Run rkhunter and chkrootkit checks."""
    ran_any = run_rootkit_scans()
    if not ran_any:
        console.print("[yellow]Neither rkhunter nor chkrootkit is installed.[/yellow]")
        raise typer.Exit(1)
