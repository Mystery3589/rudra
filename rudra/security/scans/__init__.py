"""Security scan tools: rootkit (rkhunter/chkrootkit), virus (ClamAV),
Lynis audit, package integrity, SUID/SGID audit, plus 'all' and 'schedule'.

Importing each submodule here is what actually registers its @scan_app
command (the decorator only runs once the module is imported), so this file
doubles as the single place that wires the whole scans subpackage together.
Import order matches the original file's command order, so 'rudra security
scan-tools --help' lists commands in the same order as before.
"""

from rudra.security.scans._app import scan_app
from rudra.security.scans import rootkit, virus, lynis, integrity, suid, aggregate
from rudra.security.scans.virus import (
    quick_scan_paths,
    run_clamscan_parallel,
    run_clamscan_single,
    update_virus_definitions,
)
from rudra.security.scans.rootkit import run_rootkit_scans
from rudra.security.scans.lynis import run_lynis_audit
from rudra.security.scans.integrity import run_integrity_check
from rudra.security.scans.suid import run_suid_audit

__all__ = [
    "scan_app",
    "quick_scan_paths",
    "run_clamscan_parallel",
    "run_clamscan_single",
    "update_virus_definitions",
    "run_rootkit_scans",
    "run_lynis_audit",
    "run_integrity_check",
    "run_suid_audit",
]
