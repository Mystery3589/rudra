"""Fresh Linux setup wizard: shell, tools, editor, fonts, dev environment,
desktop/WM, dotfiles, security, and rudra self-config — all in one guided
interactive run.

Importing wizard here is what registers its commands onto the shared `app`.
"""

from rudra.setup._app import app
from rudra.setup import wizard  # registers: wizard, section

__all__ = ["app"]
