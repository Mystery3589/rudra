"""Shared Typer app + console for the recon package, so each tool wrapper
(ports, dns, whois, http, tls, traceroute) and the aggregate report command
can register onto the same app without circular imports."""

import typer
from rich.console import Console

app = typer.Typer(
    help="Recon: run information-gathering tools against a target and get one report. "
    "Use only against systems you own or are authorized to test."
)
console = Console()
