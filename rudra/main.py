"""Rudra: shortcuts for system maintenance + lightweight project management."""

import shutil

import typer
from rich.console import Console

from rudra import archive, project, security, setup, system
from rudra.shell import run

console = Console()

REPO_URL = "https://github.com/Mystery3589/rudra"
GIT_INSTALL_URL = "git+https://github.com/Mystery3589/rudra.git"

app = typer.Typer(
    name="rudra",
    help="Rudra - shortcuts for system maintenance and lightweight project management.",
    no_args_is_help=True,
)

# ── Core sub-apps ─────────────────────────────────────────────────────────────
app.add_typer(system.app, name="system", help="System update/upgrade/service shortcuts.")
app.add_typer(project.app, name="project", help="Project & task management.")
app.add_typer(archive.app, name="archive", help="Extract/create/list archives.")
app.add_typer(security.app, name="security", help="Firewall, fail2ban, AppArmor, scans, audits, DNS.")
app.add_typer(setup.app, name="setup", help="Fresh Linux setup wizard — shell, tools, editor, fonts, dev, dotfiles, security.")
from rudra.heal import heal_app  # noqa: E402
app.add_typer(heal_app, name="heal", help="Self-healing engine for broken commands, system locks, keyrings & syntax.")

from rudra.driver import app as driver_app  # noqa: E402
app.add_typer(driver_app, name="driver", help="Hardware driver management — GPU, kernel modules, PnPUtil & firmware.")
app.add_typer(driver_app, name="drivers", help="Hardware driver management.")

from rudra.oracle import app as oracle_app  # noqa: E402
app.add_typer(oracle_app, name="oracle", help="🔮 Smart oracle — natural language assistant and error explainer.")
# Hoist ask / explain as top-level rudra commands
for _oracle_cmd in oracle_app.registered_commands:
    app.registered_commands.append(_oracle_cmd)

from rudra.cheat import cheat_app  # noqa: E402
app.add_typer(cheat_app, name="cheat", help="📚 Interactive practical cheatsheets for CLI tools and languages.")

from rudra.web.server import web_cli_app  # noqa: E402
app.add_typer(web_cli_app, name="web", help="🌐 Rudra Terminal Web UI Server.")

# ── Plugin management (always available, even with zero plugins installed) ────
from rudra.plugins.commands import app as plugin_app  # noqa: E402
app.add_typer(plugin_app, name="plugin", help="Manage rudra plugins.")

# ── Load installed plugins ────────────────────────────────────────────────────
# Each plugin calls register(app) to attach its own sub-commands.
# Runs after all core typers so plugins cannot shadow core names.
from rudra.plugins.loader import load_plugins, set_loaded_plugins  # noqa: E402
set_loaded_plugins(load_plugins(app))

# ── Convenience top-level aliases ─────────────────────────────────────────────
app.command(name="update")(system.update)
app.command(name="upgrade")(system.upgrade)
app.command(name="full-upgrade")(system.full_upgrade)
app.command(name="autoremove")(system.autoremove)
app.command(name="install")(system.install)
app.command(name="remove")(system.remove)
app.command(name="search")(system.search)
app.command(name="managers")(system.managers)
app.command(name="optimize")(system.optimize)
app.command(name="export")(system.export_snapshot)
app.command(name="import")(system.import_snapshot)
app.command(name="history")(system.package_history)
app.command(name="clean")(system.clean_caches)
app.add_typer(system.app, name="pkg", help="Package management shortcuts.")
app.add_typer(system.app, name="packages", help="Package management shortcuts.")
app.add_typer(system.service_app, name="service", help="Manage systemd services.")

# Archive aliases: `rudra extract foo.tar.gz`, `rudra unzip foo.zip`
app.command(name="extract")(archive.extract)
app.command(name="unzip")(archive.extract)

# Security alias
app.command(name="scan")(security.scan)

# Network and Hardware benchmark top-level typers
app.add_typer(system.net_app, name="net", help="🌐 Network tools — ports, port killer, speed test.")
app.add_typer(system.bench_app, name="bench", help="⚡ Hardware benchmarks — SSD speed, battery health, thermals & CPU.")

# Firmware / BIOS reboot aliases
app.command(name="bios", help="Reboot directly into UEFI/BIOS firmware settings.")(system.reboot_to_firmware)
app.command(name="uefi", help="Reboot directly into UEFI/BIOS firmware settings (alias).")(system.reboot_to_firmware)
app.command(name="firmware", help="Reboot directly into UEFI/BIOS firmware settings (alias).")(system.reboot_to_firmware)



@app.command()
def version():
    """Show rudra version."""
    typer.echo("rudra 0.1.0")


@app.command(name="self-upgrade")
@app.command(name="self-update")
def self_upgrade(
    branch: str = typer.Option("master", "--branch", "-b", help="Install a specific branch/tag (default: master)."),
    use_ssh: bool = typer.Option(False, "--ssh", help="Use SSH (git@github.com:Mystery3589/rudra.git) instead of HTTPS."),
):
    """Upgrade Rudra itself to the latest version from GitHub."""
    repo = "git@github.com:Mystery3589/rudra.git" if use_ssh else "https://github.com/Mystery3589/rudra.git"
    install_url = f"git+{repo}@{branch}"

    console.print(f"[bold cyan]⚡ Upgrading Rudra from {repo} (branch: {branch})...[/bold cyan]")

    pipx_bin = shutil.which("pipx")
    if pipx_bin:
        run([pipx_bin, "install", "--force", install_url], f"Installing via pipx: {install_url}")
        for pkg in ["cryptography", "python-multipart", "fastapi", "uvicorn", "websockets", "pydantic"]:
            run([pipx_bin, "inject", "rudra", pkg], f"Injecting {pkg}")
    else:
        console.print("[yellow]pipx not found. Upgrading via pip in active environment...[/yellow]")
        run(["pip", "install", "--force-reinstall", install_url], f"Installing via pip: {install_url}")

    console.print("\n[bold green]✓ Rudra upgraded successfully![/bold green]")
    console.print("[dim]Run 'rudra --help' to confirm everything loaded correctly.[/dim]")



if __name__ == "__main__":
    app()
