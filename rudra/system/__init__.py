"""System shortcuts: package management (multi-backend) & systemd services."""

from rudra.system._app import app
from rudra.system.packages import (
    autoremove,
    clean_caches,
    export_snapshot,
    full_upgrade,
    import_snapshot,
    install,
    managers,
    package_history,
    remove,
    search,
    update,
    upgrade,
)
from rudra.system.services import service_app
from rudra.system.optimize import optimize
from rudra.system.firmware import reboot_to_firmware
from rudra.system.net import net_app
from rudra.system.bench import bench_app

# Attach firmware commands onto system.app
app.command(name="firmware", help="Reboot directly into UEFI/BIOS firmware settings.")(reboot_to_firmware)
app.command(name="bios", help="Reboot directly into UEFI/BIOS firmware settings (alias).")(reboot_to_firmware)
app.command(name="uefi", help="Reboot directly into UEFI/BIOS firmware settings (alias).")(reboot_to_firmware)

# Attach net and bench subcommands onto system.app
app.add_typer(net_app, name="net", help="Network tools — ports, port killer, speed test.")
app.add_typer(bench_app, name="bench", help="Hardware benchmarks — SSD speed, battery health, thermals & CPU.")

__all__ = [
    "app",
    "update",
    "upgrade",
    "full_upgrade",
    "autoremove",
    "install",
    "remove",
    "search",
    "managers",
    "service_app",
    "optimize",
    "export_snapshot",
    "import_snapshot",
    "package_history",
    "clean_caches",
    "reboot_to_firmware",
    "net_app",
    "bench_app",
]

