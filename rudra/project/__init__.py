"""Lightweight project & task management: track projects, tasks, and notes.

Importing each submodule here is what registers its commands onto the shared
`app` — this file is the single place that wires the whole project package
together. Import order matches the original file's definition order, so
'rudra project --help' lists commands in the same order as before.
"""

from rudra.project._app import app
from rudra.project import (
    activity,
    board,
    dashboard,
    env,
    init,
    lifecycle,
    notes,
    search,
    settings,
    sprint,
    tasks,
    timelog,
)  # noqa: F401

__all__ = ["app"]
