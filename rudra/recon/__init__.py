"""Recon: information-gathering tools (ports, DNS, WHOIS, HTTP, TLS,
traceroute, ping), exposed as 'rudra recon-tools <tool> <target>', plus
'recon()' — a single direct report combining all of them, registered as the
top-level 'rudra recon <target>' command in main.py.

Importing tools here is what registers its commands onto the shared `app`
('recon-tools') — this file is the single place that wires the recon
package together.
"""

from rudra.recon._app import app
from rudra.recon import tools
from rudra.recon.report import recon

__all__ = ["app", "recon"]
