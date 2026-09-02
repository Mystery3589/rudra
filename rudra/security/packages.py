"""Install and set up the security stack: firewall, fail2ban, AppArmor,
rkhunter, chkrootkit, ClamAV, Lynis, Flatpak."""

from typing import Annotated, Callable, Optional

import typer

from rudra.shell import capture, have, run
from rudra.security._app import app, console
from rudra.system.backends import with_option

# Package names per package-manager backend. "default" used as a fallback.
SECURITY_PACKAGES = {
    "firewall": {
        "pacman": ["firewalld"], "apt": ["firewalld"], "dnf": ["firewalld"],
        "zypper": ["firewalld"], "default": ["firewalld"],
    },
    "fail2ban": {
        "default": ["fail2ban"],
    },
    "apparmor": {
        "pacman": ["apparmor"], "apt": ["apparmor", "apparmor-utils"],
        "dnf": ["apparmor"], "zypper": ["apparmor-parser"], "default": ["apparmor"],
    },
    "rkhunter": {
        "default": ["rkhunter"],
    },
    "chkrootkit": {
        "default": ["chkrootkit"],
    },
    "clamav": {
        "pacman": ["clamav"], "apt": ["clamav", "clamav-daemon"],
        "dnf": ["clamav", "clamav-update"], "zypper": ["clamav"], "default": ["clamav"],
    },
    "lynis": {
        "default": ["lynis"],
    },
    "flatpak": {
        "default": ["flatpak"],
    },
}

TOOL_ORDER = ["firewall", "fail2ban", "apparmor", "rkhunter", "chkrootkit", "clamav", "lynis", "flatpak"]


def _packages_for(tool: str) -> list[str]:
    """Return the package list for a tool using the 'default' mapping.

    The actual backend-specific resolution happens inside rudra install's
    smart detection — we just pass the canonical package names.
    """
    table = SECURITY_PACKAGES.get(tool, {})
    return table.get("default", [tool])


# ---------------- Post-install setup ----------------

def _setup_firewall() -> None:
    if have("firewall-cmd"):
        run(["sudo", "systemctl", "enable", "--now", "firewalld"], "Enabling firewalld")
    elif have("ufw"):
        run(["sudo", "ufw", "--force", "enable"], "Enabling ufw")


def _setup_fail2ban() -> None:
    run(["sudo", "systemctl", "enable", "--now", "fail2ban"], "Enabling fail2ban")


def _setup_apparmor() -> None:
    run(["sudo", "systemctl", "enable", "--now", "apparmor"], "Enabling AppArmor", check=False)


def _setup_rkhunter() -> None:
    if have("rkhunter"):
        run(["sudo", "rkhunter", "--propupd"], "Building rkhunter baseline database", check=False)


def _setup_chkrootkit() -> None:
    pass  # one-shot scanner, no daemon or database seeding needed


def _setup_clamav() -> None:
    if have("freshclam"):
        run(["sudo", "freshclam"], "Downloading initial virus definitions", check=False)
    run(["sudo", "systemctl", "enable", "--now", "clamav-freshclam"], "Enabling automatic definition updates", check=False)


def _setup_lynis() -> None:
    pass  # no daemon/setup needed


def _setup_flatpak() -> None:
    code, out = capture(["flatpak", "remotes"])
    if "flathub" not in out:
        run(
            ["sudo", "flatpak", "remote-add", "--if-not-exists", "flathub",
             "https://dl.flathub.org/repo/flathub.flatpakrepo"],
            "Adding Flathub remote",
        )


_TOOL_SETUP_HANDLERS: dict[str, Callable[[], None]] = {
    "firewall":   _setup_firewall,
    "fail2ban":   _setup_fail2ban,
    "apparmor":   _setup_apparmor,
    "rkhunter":   _setup_rkhunter,
    "chkrootkit": _setup_chkrootkit,
    "clamav":     _setup_clamav,
    "lynis":      _setup_lynis,
    "flatpak":    _setup_flatpak,
}


def _setup_tool(tool: str) -> None:
    handler = _TOOL_SETUP_HANDLERS.get(tool)
    if handler:
        handler()


@app.command()
def install(
    tools: list[str] = typer.Argument(
        None,
        help=f"Which tools to install: {', '.join(TOOL_ORDER)}. Omit to install everything.",
    ),
    with_: Annotated[Optional[str], with_option()] = None,
    setup: bool = typer.Option(True, "--setup/--no-setup", help="Run post-install setup (enable services, seed databases)."),
):
    """Install and set up the security stack: firewall, fail2ban, AppArmor, rkhunter, chkrootkit, ClamAV, Lynis, Flatpak.

    Package installation is fully handled by `rudra install` — smart backend
    detection, already-installed prompts, --with support, progress themes,
    all of it. This command just collects the right packages and hands off,
    then runs the security-specific post-install setup.
    """
    from rudra.system.packages import install as sys_install

    selected = tools if tools else TOOL_ORDER

    unknown = [t for t in selected if t not in TOOL_ORDER]
    if unknown:
        console.print(f"[bold red]Unknown tool(s): {', '.join(unknown)}. Choose from: {', '.join(TOOL_ORDER)}[/bold red]")
        raise typer.Exit(1)

    # Collect all canonical package names across selected tools
    packages = []
    for tool in selected:
        packages.extend(_packages_for(tool))

    # Delegate entirely to rudra install
    sys_install(packages=packages, with_=with_)

    if setup:
        console.print()
        console.print("[bold cyan]Running post-install setup...[/bold cyan]")
        for tool in selected:
            _setup_tool(tool)

    console.print()
    console.print("[bold green]Security stack install/setup complete.[/bold green]")
    console.print("[dim]Run 'rudra scan' to see your current security score.[/dim]")
