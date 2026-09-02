"""Shared Typer app + console for the security package, so every submodule
(packages, firewall, fail2ban, apparmor, scans, dns, report) can register
commands onto the same app without circular imports between them."""

import typer
from rich.console import Console

app = typer.Typer(help="Security stack: firewall, fail2ban, AppArmor, scans, audits, DNS.")
console = Console()
