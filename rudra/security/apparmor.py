"""AppArmor shortcuts."""

import typer

from rudra.shell import ensure_tool, have, run
from rudra.security._app import app, console

aa_app = typer.Typer(help="AppArmor shortcuts.")
app.add_typer(aa_app, name="apparmor")


@aa_app.command("status")
def apparmor_status():
    """Show AppArmor status summary."""
    if not ensure_tool("aa-status", "apparmor"):
        raise typer.Exit(1)
    run(["sudo", "aa-status"], "AppArmor status", check=False)


@aa_app.command("complain")
def apparmor_complain(profile: str):
    """Switch a profile to complain mode (log only, don't enforce)."""
    if not ensure_tool("aa-complain", "apparmor"):
        raise typer.Exit(1)
    run(["sudo", "aa-complain", profile], f"Setting {profile} to complain mode")


@aa_app.command("enforce")
def apparmor_enforce(profile: str):
    """Switch a profile to enforce mode."""
    if not ensure_tool("aa-enforce", "apparmor"):
        raise typer.Exit(1)
    run(["sudo", "aa-enforce", profile], f"Setting {profile} to enforce mode")


@aa_app.command("disable")
def apparmor_disable(profile: str):
    """Disable a profile entirely."""
    if not ensure_tool("aa-disable", "apparmor"):
        raise typer.Exit(1)
    run(["sudo", "aa-disable", profile], f"Disabling profile {profile}")
