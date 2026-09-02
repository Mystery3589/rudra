"""Shared Typer app for the scans subpackage, so rootkit/virus/lynis/
integrity/suid/aggregate can each register commands onto the same
'scan-tools' app without circular imports between them."""

import typer

from rudra.security._app import app as _security_app

scan_app = typer.Typer(help="Run raw security scan tools (verbose output) or schedule them.")
_security_app.add_typer(scan_app, name="scan-tools")
