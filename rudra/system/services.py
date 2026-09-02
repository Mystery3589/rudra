"""Systemd service shortcuts: start/stop/restart/status/enable/disable/toggle,
list/search, and create/edit/delete unit files (system-wide or --user)."""

import subprocess

import typer

from rudra.shell import run
from rudra.system._app import app, console

service_app = typer.Typer(help="Manage systemd services (start/stop/enable/disable/toggle).")
app.add_typer(service_app, name="service")

def user_option() -> typer.models.OptionInfo:
    """Return a fresh --user/-U OptionInfo (see comment on with_option() in
    rudra.system.backends for why this can't be a shared module-level constant)."""
    return typer.Option(
        False, "--user", "-U", help="Manage a systemd --user service instead of a system-wide one."
    )


def _systemctl_base(user: bool) -> list[str]:
    """Base systemctl invocation: adds sudo for system scope, --user for user scope."""
    if user:
        return ["systemctl", "--user"]
    return ["sudo", "systemctl"]


def _unit_dir(user: bool) -> str:
    if user:
        return "$HOME/.config/systemd/user"
    return "/etc/systemd/system"


@service_app.command("start")
def service_start(name: str, user: bool = user_option()):
    """Start a service."""
    run([*_systemctl_base(user), "start", name], f"Starting {name}")


@service_app.command("stop")
def service_stop(name: str, user: bool = user_option()):
    """Stop a service."""
    run([*_systemctl_base(user), "stop", name], f"Stopping {name}")


@service_app.command("restart")
def service_restart(name: str, user: bool = user_option()):
    """Restart a service."""
    run([*_systemctl_base(user), "restart", name], f"Restarting {name}")


@service_app.command("status")
def service_status(name: str, user: bool = user_option()):
    """Show service status."""
    base = ["systemctl", "--user"] if user else ["systemctl"]
    run([*base, "status", name, "--no-pager"], f"Status of {name}")


@service_app.command("enable")
def service_enable(
    name: str,
    now: bool = typer.Option(False, "--now", help="Also start it now"),
    user: bool = user_option(),
):
    """Enable a service to start on boot/login."""
    cmd = [*_systemctl_base(user), "enable", name]
    if now:
        cmd.append("--now")
    run(cmd, f"Enabling {name}")


@service_app.command("disable")
def service_disable(
    name: str,
    now: bool = typer.Option(False, "--now", help="Also stop it now"),
    user: bool = user_option(),
):
    """Disable a service from starting on boot/login."""
    cmd = [*_systemctl_base(user), "disable", name]
    if now:
        cmd.append("--now")
    run(cmd, f"Disabling {name}")


@service_app.command("toggle")
def service_toggle(name: str, user: bool = user_option()):
    """Toggle a service: start if stopped, stop if running."""
    base = ["systemctl", "--user"] if user else ["systemctl"]
    result = subprocess.run(
        [*base, "is-active", name],
        capture_output=True,
        text=True,
    )
    is_active = result.stdout.strip() == "active"
    if is_active:
        run([*_systemctl_base(user), "stop", name], f"{name} is running -> stopping it")
    else:
        run([*_systemctl_base(user), "start", name], f"{name} is stopped -> starting it")


@service_app.command("toggle-enable")
def service_toggle_enable(name: str, user: bool = user_option()):
    """Toggle whether a service is enabled on boot/login."""
    base = ["systemctl", "--user"] if user else ["systemctl"]
    result = subprocess.run(
        [*base, "is-enabled", name],
        capture_output=True,
        text=True,
    )
    is_enabled = result.stdout.strip() == "enabled"
    if is_enabled:
        run([*_systemctl_base(user), "disable", name], f"{name} is enabled -> disabling it")
    else:
        run([*_systemctl_base(user), "enable", name], f"{name} is disabled -> enabling it")


@service_app.command("list")
def service_list(
    running_only: bool = typer.Option(False, "--running", help="Show only running services"),
    user: bool = user_option(),
):
    """List systemd services."""
    base = ["systemctl", "--user"] if user else ["systemctl"]
    cmd = [*base, "list-units", "--type=service", "--no-pager"]
    if running_only:
        cmd.append("--state=running")
    run(cmd)


@service_app.command("search")
def service_search(
    term: str,
    all_units: bool = typer.Option(False, "--all", "-a", help="Include inactive/dead units too"),
    user: bool = typer.Option(False, "--user", "-U", help="Search only --user services (default: search both)"),
    system: bool = typer.Option(False, "--system", "-S", help="Search only system-wide services (default: search both)"),
):
    """Fuzzy-search service unit names across both system and user scope (unless --user/--system narrows it)."""
    term_l = term.lower()

    if user and system:
        console.print("[bold red]Use only one of --user or --system, or neither to search both.[/bold red]")
        raise typer.Exit(1)

    scopes: list[tuple[str, list[str]]] = []
    if user:
        scopes = [("user", ["systemctl", "--user"])]
    elif system:
        scopes = [("system", ["systemctl"])]
    else:
        scopes = [("system", ["systemctl"]), ("user", ["systemctl", "--user"])]

    # results: name -> {"scopes": {"system": status_or_None, "user": status_or_None}, "paths": {...}}
    results: dict[str, dict] = {}

    for scope_label, base in scopes:
        names: set[str] = set()

        cmd = [*base, "list-units", "--type=service", "--all", "--no-legend", "--plain"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        for line in result.stdout.splitlines():
            parts = line.split()
            if parts:
                names.add(parts[0])

        cmd2 = [*base, "list-unit-files", "--type=service", "--no-legend", "--plain"]
        result2 = subprocess.run(cmd2, capture_output=True, text=True)
        for line in result2.stdout.splitlines():
            parts = line.split()
            if parts:
                names.add(parts[0])

        for n in names:
            if term_l not in n.lower():
                continue
            entry = results.setdefault(n, {"system": None, "user": None, "system_path": None, "user_path": None})
            status = subprocess.run([*base, "is-active", n], capture_output=True, text=True).stdout.strip()
            path = subprocess.run([*base, "show", "-P", "FragmentPath", n], capture_output=True, text=True).stdout.strip()
            entry[scope_label] = status
            entry[f"{scope_label}_path"] = path or None

    if not results:
        console.print(f"[yellow]No services matching '{term}'.[/yellow]")
        return

    console.print(f"[bold cyan]Services matching '{term}':[/bold cyan]")
    for name in sorted(results):
        entry = results[name]
        any_active = entry["system"] == "active" or entry["user"] == "active"
        if not any_active and not all_units:
            base_color = "dim"
        else:
            base_color = "white"

        console.print(f"  [{base_color}]{name}[/{base_color}]")
        if entry["system"] is not None:
            status = entry["system"]
            color = "green" if status == "active" else "yellow"
            path = entry["system_path"] or "-"
            console.print(f"    [bold]\\[system][/bold] [{color}]{status}[/{color}]  {path}")
        if entry["user"] is not None:
            status = entry["user"]
            color = "green" if status == "active" else "yellow"
            path = entry["user_path"] or "-"
            console.print(f"    [bold]\\[user][/bold]   [{color}]{status}[/{color}]  {path}")


@service_app.command("create")
def service_create(
    name: str,
    exec_start: str = typer.Option(..., "--exec", "-e", help="Command the service should run"),
    description: str = typer.Option("", "--description", "-d", help="Service description"),
    run_as_user: str = typer.Option(None, "--run-as", help="User to run the service as (system services only; default: root)"),
    working_dir: str = typer.Option(None, "--workdir", "-w", help="Working directory"),
    restart_policy: str = typer.Option("on-failure", "--restart", help="Restart policy"),
    enable_now: bool = typer.Option(True, "--enable-now/--no-enable-now", help="Enable and start after creating"),
    user: bool = user_option(),
):
    """Create a new systemd service unit (system-wide, or --user for a per-user service)."""
    unit_name = name if name.endswith(".service") else f"{name}.service"

    target = "default.target" if user else "multi-user.target"
    lines = ["[Unit]", f"Description={description or name}", "After=network.target", "", "[Service]"]
    lines.append(f"ExecStart={exec_start}")
    if user and run_as_user:
        console.print("[yellow]Note: --run-as is ignored for --user services (they always run as the invoking user).[/yellow]")
    elif run_as_user:
        lines.append(f"User={run_as_user}")
    if working_dir:
        lines.append(f"WorkingDirectory={working_dir}")
    lines.append(f"Restart={restart_policy}")
    lines += ["", "[Install]", f"WantedBy={target}", ""]

    content = "\n".join(lines)

    if user:
        path = f"$HOME/.config/systemd/user/{unit_name}"
        run(f"mkdir -p $HOME/.config/systemd/user", shell=True)
        console.print(f"[bold cyan]==> Creating {path}[/bold cyan]")
        console.print(content)
        write_cmd = f"cat > {path} << 'EOF'\n{content}EOF"
        run(write_cmd, shell=True)
        run(["systemctl", "--user", "daemon-reload"], "Reloading systemd (user)")
        if enable_now:
            run(["systemctl", "--user", "enable", "--now", unit_name], f"Enabling and starting {unit_name}")
    else:
        path = f"/etc/systemd/system/{unit_name}"
        console.print(f"[bold cyan]==> Creating {path}[/bold cyan]")
        console.print(content)
        write_cmd = f"sudo tee {path} > /dev/null << 'EOF'\n{content}EOF"
        run(write_cmd, shell=True)
        run(["sudo", "systemctl", "daemon-reload"], "Reloading systemd")
        if enable_now:
            run(["sudo", "systemctl", "enable", "--now", unit_name], f"Enabling and starting {unit_name}")

    console.print(f"[bold green]Created {unit_name}{' (user service)' if user else ''}.[/bold green]")


@service_app.command("edit")
def service_edit(
    name: str,
    full: bool = typer.Option(False, "--full", help="Edit the full unit file instead of an override"),
    user: bool = user_option(),
):
    """Edit a service's unit file (uses $EDITOR via systemctl edit)."""
    cmd = list(_systemctl_base(user)) + ["edit", name]
    if full:
        cmd.append("--full")
    run(cmd, f"Editing {name}")
    run([*_systemctl_base(user), "daemon-reload"], "Reloading systemd")


@service_app.command("delete")
def service_delete(
    name: str,
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation"),
    user: bool = user_option(),
):
    """Delete a service unit file (stops & disables it first)."""
    unit_name = name if name.endswith(".service") else f"{name}.service"
    base = ["systemctl", "--user"] if user else ["systemctl"]
    scope_label = "user " if user else ""

    if not yes:
        confirm = typer.confirm(f"This will stop, disable, and delete the {scope_label}service {unit_name}. Continue?")
        if not confirm:
            console.print("[yellow]Aborted.[/yellow]")
            raise typer.Exit(0)

    run([*_systemctl_base(user), "stop", unit_name], f"Stopping {unit_name}")
    run([*_systemctl_base(user), "disable", unit_name], f"Disabling {unit_name}")

    # Find the unit file location
    result = subprocess.run(
        [*base, "show", "-P", "FragmentPath", unit_name],
        capture_output=True, text=True,
    )
    path = result.stdout.strip()

    if path:
        if user:
            run(["rm", "-f", path], f"Deleting unit file {path}")
        else:
            run(["sudo", "rm", "-f", path], f"Deleting unit file {path}")
    else:
        console.print(f"[yellow]Could not locate unit file for {unit_name} (may already be removed).[/yellow]")

    # Also remove any drop-in overrides
    override_dir = f"{_unit_dir(user)}/{unit_name}.d"
    if user:
        run(f"rm -rf {override_dir}", f"Removing overrides at {override_dir}", shell=True)
    else:
        run(["sudo", "rm", "-rf", override_dir], f"Removing overrides at {override_dir}")

    run([*_systemctl_base(user), "daemon-reload"], "Reloading systemd")
    console.print(f"[bold green]Deleted {unit_name}.[/bold green]")
