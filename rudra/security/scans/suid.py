"""SUID/SGID binary audit, flagging anything outside common known locations."""

from rudra.shell import capture
from rudra.security._app import console
from rudra.security.scans._app import scan_app

import typer

KNOWN_SAFE_DIRS = ("/usr/bin", "/usr/sbin", "/usr/lib", "/bin", "/sbin")


def run_suid_audit(path: str = "/") -> None:
    """Search for SUID/SGID binaries under path and flag anything unusual."""
    console.print(f"[bold cyan]==> Searching for SUID/SGID binaries under {path}[/bold cyan]")
    code, out = capture([
        "bash", "-c",
        f"find {path} -xdev -type f \\( -perm -4000 -o -perm -2000 \\) 2>/dev/null"
    ])
    found = [l for l in out.splitlines() if l.strip()]

    if not found:
        console.print("[bold green]No SUID/SGID binaries found.[/bold green]")
        return

    unusual = [f for f in found if not f.startswith(KNOWN_SAFE_DIRS)]

    console.print(f"Found {len(found)} SUID/SGID binaries total.")
    if unusual:
        console.print(f"[bold yellow]{len(unusual)} in unusual locations (worth reviewing):[/bold yellow]")
        for f in unusual:
            console.print(f"  [yellow]{f}[/yellow]")
    else:
        console.print("[dim]All are in standard system directories.[/dim]")


@scan_app.command("suid")
def scan_suid(
    path: str = typer.Argument("/", help="Root path to search (default: /)"),
):
    """Audit SUID/SGID binaries on the system, flagging anything outside common known locations."""
    run_suid_audit(path)
