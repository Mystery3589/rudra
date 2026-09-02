"""Fail2ban shortcuts."""

import typer

from rudra.shell import capture, ensure_tool, have, run
from rudra.security._app import app, console

f2b_app = typer.Typer(help="Fail2ban shortcuts.")
app.add_typer(f2b_app, name="fail2ban")


@f2b_app.command("status")
def fail2ban_status(jail: str = typer.Argument(None, help="Specific jail name (optional)")):
    """Show fail2ban status (overall or for a specific jail)."""
    if not ensure_tool("fail2ban-client", "fail2ban"):
        raise typer.Exit(1)
    if jail:
        run(["sudo", "fail2ban-client", "status", jail], f"Status of jail '{jail}'", check=False)
    else:
        run(["sudo", "fail2ban-client", "status"], "fail2ban status", check=False)


@f2b_app.command("banned")
def fail2ban_banned():
    """List banned IPs across all jails."""
    if not ensure_tool("fail2ban-client", "fail2ban"):
        raise typer.Exit(1)
    code, out = capture(["sudo", "fail2ban-client", "status"])
    if code != 0:
        console.print(f"[bold red]{out}[/bold red]")
        raise typer.Exit(1)

    jails = []
    for line in out.splitlines():
        if "Jail list" in line:
            jails = [j.strip() for j in line.split(":", 1)[1].split(",") if j.strip()]

    if not jails:
        console.print("[yellow]No active jails.[/yellow]")
        return

    for jail in jails:
        code, out = capture(["sudo", "fail2ban-client", "status", jail])
        console.print(f"[bold cyan]{jail}[/bold cyan]")
        for line in out.splitlines():
            if "Banned IP" in line or "Currently banned" in line:
                console.print(f"  {line.strip()}")


@f2b_app.command("unban")
def fail2ban_unban(ip: str, jail: str = typer.Option(None, "--jail", "-j", help="Specific jail (default: all)")):
    """Unban an IP address."""
    if not ensure_tool("fail2ban-client", "fail2ban"):
        raise typer.Exit(1)
    if jail:
        run(["sudo", "fail2ban-client", "set", jail, "unbanip", ip], f"Unbanning {ip} from {jail}")
    else:
        run(["sudo", "fail2ban-client", "unban", ip], f"Unbanning {ip} from all jails")


@f2b_app.command("restart")
def fail2ban_restart():
    """Restart fail2ban."""
    run(["sudo", "systemctl", "restart", "fail2ban"], "Restarting fail2ban")
