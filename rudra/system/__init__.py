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
]
