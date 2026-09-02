"""Security shortcuts: firewall, fail2ban, AppArmor, malware scans, audits, secure DNS.

Importing each submodule here is what registers its commands onto the shared
`app` (the @app.command decorators only run on import) — this file is the
single place that wires the whole security package together. Import order
matches the original file's definition order, so 'rudra security --help'
lists commands in the same order as before.
"""

from rudra.security._app import app
from rudra.security import packages, firewall, fail2ban, apparmor, scans, dns, report, flatseal

from rudra.security.report import scan

__all__ = ["app", "scan"]
