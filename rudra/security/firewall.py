"""Firewall shortcuts (auto-detects firewalld/ufw).

The five commands below (status/allow/deny/enable/disable) each used to
repeat the same `if fw == "firewalld": ... elif fw == "ufw": ... else: ...`
dispatch. Replaced with a tiny backend strategy: detection picks one
FirewallBackend implementation, and each command just calls the matching
method on it — adding a third firewall later means adding one class, not a
new branch in five different functions.
"""

from abc import ABC, abstractmethod

import typer

from rudra.shell import have, run
from rudra.security._app import app, console

firewall_app = typer.Typer(help="Firewall shortcuts (auto-detects firewalld/ufw).")
app.add_typer(firewall_app, name="firewall")


class FirewallBackend(ABC):
    name: str

    @abstractmethod
    def status(self) -> None: ...

    @abstractmethod
    def allow(self, target: str) -> None: ...

    @abstractmethod
    def deny(self, target: str) -> None: ...

    @abstractmethod
    def enable(self) -> None: ...

    @abstractmethod
    def disable(self) -> None: ...


class FirewalldBackend(FirewallBackend):
    name = "firewalld"

    def status(self) -> None:
        run(["sudo", "firewall-cmd", "--state"], "firewalld state", check=False)
        run(["sudo", "firewall-cmd", "--list-all"], "firewalld rules", check=False)

    def allow(self, target: str) -> None:
        if "/" in target:
            run(["sudo", "firewall-cmd", "--add-port", target, "--permanent"], f"Allowing {target}")
        else:
            run(["sudo", "firewall-cmd", "--add-service", target, "--permanent"], f"Allowing service {target}")
        run(["sudo", "firewall-cmd", "--reload"], "Reloading firewalld")

    def deny(self, target: str) -> None:
        if "/" in target:
            run(["sudo", "firewall-cmd", "--remove-port", target, "--permanent"], f"Removing {target}")
        else:
            run(["sudo", "firewall-cmd", "--remove-service", target, "--permanent"], f"Removing service {target}")
        run(["sudo", "firewall-cmd", "--reload"], "Reloading firewalld")

    def enable(self) -> None:
        run(["sudo", "systemctl", "enable", "--now", "firewalld"], "Enabling firewalld")

    def disable(self) -> None:
        run(["sudo", "systemctl", "disable", "--now", "firewalld"], "Disabling firewalld")


class UfwBackend(FirewallBackend):
    name = "ufw"

    def status(self) -> None:
        run(["sudo", "ufw", "status", "verbose"], "ufw status", check=False)

    def allow(self, target: str) -> None:
        run(["sudo", "ufw", "allow", target], f"Allowing {target}")

    def deny(self, target: str) -> None:
        run(["sudo", "ufw", "deny", target], f"Denying {target}")

    def enable(self) -> None:
        run(["sudo", "ufw", "enable"], "Enabling ufw")

    def disable(self) -> None:
        run(["sudo", "ufw", "disable"], "Disabling ufw")


def _detect_firewall() -> str | None:
    """Name of the detected firewall ('firewalld'/'ufw'), or None. Kept as a
    plain string (rather than the backend object) since read-only status
    reporting elsewhere (rudra security details/scan) only needs the name,
    not the ability to act."""
    if have("firewall-cmd"):
        return "firewalld"
    if have("ufw"):
        return "ufw"
    return None


def _detect_firewall_backend() -> FirewallBackend | None:
    """Same detection as _detect_firewall(), but returns the backend object
    the action commands below delegate to."""
    name = _detect_firewall()
    if name == "firewalld":
        return FirewalldBackend()
    if name == "ufw":
        return UfwBackend()
    return None


_NOT_DETECTED_MSG = "[yellow]No supported firewall (firewalld/ufw) detected.[/yellow]"


@firewall_app.command("status")
def firewall_status():
    """Show firewall status."""
    backend = _detect_firewall_backend()
    if backend is None:
        console.print(_NOT_DETECTED_MSG)
        return
    backend.status()


@firewall_app.command("allow")
def firewall_allow(port_or_service: str):
    """Allow a port (e.g. 8080/tcp) or service (e.g. ssh)."""
    backend = _detect_firewall_backend()
    if backend is None:
        console.print(_NOT_DETECTED_MSG)
        raise typer.Exit(1)
    backend.allow(port_or_service)


@firewall_app.command("deny")
def firewall_deny(port_or_service: str):
    """Deny/remove a port (e.g. 8080/tcp) or service (e.g. ssh)."""
    backend = _detect_firewall_backend()
    if backend is None:
        console.print(_NOT_DETECTED_MSG)
        raise typer.Exit(1)
    backend.deny(port_or_service)


@firewall_app.command("enable")
def firewall_enable():
    """Enable the firewall."""
    backend = _detect_firewall_backend()
    if backend is None:
        console.print(_NOT_DETECTED_MSG)
        raise typer.Exit(1)
    backend.enable()


@firewall_app.command("disable")
def firewall_disable():
    """Disable the firewall."""
    backend = _detect_firewall_backend()
    if backend is None:
        console.print(_NOT_DETECTED_MSG)
        raise typer.Exit(1)
    backend.disable()
