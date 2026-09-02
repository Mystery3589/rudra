"""Package file integrity check (pacman -Qkk on Arch, debsums on Debian/Ubuntu)."""

import typer

from rudra.shell import capture, have, run
from rudra.security._app import console
from rudra.security.scans._app import scan_app


def run_integrity_check() -> bool:
    """Run package integrity check if a supported tool exists. Returns True if it ran."""
    if have("pacman"):
        console.print("[bold cyan]==> Checking package file integrity (pacman -Qkk)[/bold cyan]")
        code, out = capture(["bash", "-c", "pacman -Qkk 2>&1"])
        problem_lines = [l for l in out.splitlines() if l.strip() and not l.strip().endswith("0 missing files")]
        if not problem_lines:
            console.print("[bold green]No file integrity issues found.[/bold green]")
        else:
            console.print(f"[bold yellow]{len(problem_lines)} package(s) with modified/missing files:[/bold yellow]")
            for line in problem_lines[:30]:
                console.print(f"  {line}")
            if len(problem_lines) > 30:
                console.print(f"  [dim]... and {len(problem_lines) - 30} more[/dim]")
        return True
    elif have("debsums"):
        console.print("[bold cyan]==> Checking package file integrity (debsums)[/bold cyan]")
        run(["sudo", "debsums", "-c"], check=False)
        return True
    else:
        console.print("[dim]No supported integrity tool found (pacman -Qkk or debsums), skipping.[/dim]")
        return False


@scan_app.command("integrity")
def scan_integrity():
    """Check installed package file integrity (pacman -Qkk, or debsums on apt systems)."""
    if not run_integrity_check():
        raise typer.Exit(1)
