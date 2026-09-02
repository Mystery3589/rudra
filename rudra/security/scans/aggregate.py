"""Aggregate scan commands: run everything in sequence, or schedule it."""

import shutil

import typer

from rudra.shell import have, run
from rudra.security._app import console
from rudra.security.scans._app import scan_app
from rudra.security.scans.integrity import run_integrity_check
from rudra.security.scans.lynis import run_lynis_audit
from rudra.security.scans.rootkit import run_rootkit_scans
from rudra.security.scans.suid import run_suid_audit
from rudra.security.scans.virus import quick_scan_paths, run_clamscan_parallel, update_virus_definitions


@scan_app.command("all")
def scan_all(
    quick_virus: bool = typer.Option(True, "--quick-virus/--full-virus", help="Use a quick (home-dirs) or full ClamAV scan."),
):
    """Run rootkit, virus, and Lynis scans in sequence (skips any tools not installed)."""
    console.print("[bold cyan]Running full scan: rootkit -> virus -> lynis[/bold cyan]")
    ran_rootkit = run_rootkit_scans()

    ran_virus = False
    if have("clamscan"):
        update_virus_definitions()
        if quick_virus:
            run_clamscan_parallel("quick", quick_scan_paths())
        else:
            run_clamscan_parallel("full", ["/"])
        ran_virus = True
    else:
        console.print("[dim]clamscan not installed, skipping.[/dim]")

    ran_lynis = run_lynis_audit()

    console.print()
    run_integrity_check()

    console.print()
    run_suid_audit("/")

    if not (ran_rootkit or ran_virus or ran_lynis):
        console.print("[yellow]No security scan tools are installed (rkhunter, chkrootkit, clamav, lynis).[/yellow]")
        raise typer.Exit(1)


@scan_app.command("schedule")
def scan_schedule(
    frequency: str = typer.Option("weekly", "--frequency", "-f", help="daily, weekly, or monthly"),
):
    """Set up a systemd timer to run 'rudra security scan all' periodically."""
    if frequency not in ("daily", "weekly", "monthly"):
        console.print("[bold red]Frequency must be daily, weekly, or monthly.[/bold red]")
        raise typer.Exit(1)

    rudra_path = shutil.which("rudra") or "/usr/local/bin/rudra"

    service_content = f"""[Unit]
Description=Rudra scheduled security scan

[Service]
Type=oneshot
ExecStart={rudra_path} security scan-tools all
"""

    timer_content = f"""[Unit]
Description=Run rudra security scan {frequency}

[Timer]
OnCalendar={frequency}
Persistent=true

[Install]
WantedBy=timers.target
"""

    console.print("[bold cyan]==> Writing /etc/systemd/system/rudra-security-scan.service[/bold cyan]")
    run(f"sudo tee /etc/systemd/system/rudra-security-scan.service > /dev/null << 'EOF'\n{service_content}EOF", shell=True)

    console.print("[bold cyan]==> Writing /etc/systemd/system/rudra-security-scan.timer[/bold cyan]")
    run(f"sudo tee /etc/systemd/system/rudra-security-scan.timer > /dev/null << 'EOF'\n{timer_content}EOF", shell=True)

    run(["sudo", "systemctl", "daemon-reload"], "Reloading systemd")
    run(["sudo", "systemctl", "enable", "--now", "rudra-security-scan.timer"], "Enabling scan timer")

    console.print(f"[bold green]Scheduled '{frequency}' security scans via systemd timer.[/bold green]")
    console.print("[dim]Check next run with: systemctl list-timers rudra-security-scan.timer[/dim]")
