"""Rudra Core Global Theme Engine.

Provides unified styling, semantic color roles, and themed Rich components
across the entire Rudra CLI and ecosystem.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.theme import Theme

THEME_FILE = Path.home() / ".rudra" / "theme.json"


@dataclass
class ThemeConfig:
    name: str = "default"
    label: str = "Rudra Classic"
    description: str = "Electric cyan and deep azure blue with clean modern borders."
    author: str = "Rudra Community"
    primary: str = "cyan"
    secondary: str = "blue"
    accent: str = "magenta"
    success: str = "green"
    warning: str = "yellow"
    error: str = "red"
    info: str = "cyan"
    dim: str = "dim"
    panel_border: str = "cyan"
    table_header: str = "bold cyan"
    banner_gradient: tuple[str, str] = ("cyan", "blue")
    prompt_char: str = "⚡"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_DEFAULT_THEME = ThemeConfig()


def get_current_theme() -> ThemeConfig:
    """Read the currently active theme from ~/.rudra/theme.json, or default to Classic."""
    if THEME_FILE.exists():
        try:
            data = json.loads(THEME_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict) and "name" in data:
                # Handle gradient conversion if needed
                grad = data.get("banner_gradient", ("cyan", "blue"))
                if isinstance(grad, list):
                    grad = tuple(grad)
                return ThemeConfig(
                    name=data.get("name", "default"),
                    label=data.get("label", "Rudra Classic"),
                    description=data.get("description", ""),
                    author=data.get("author", "Rudra Community"),
                    primary=data.get("primary", "cyan"),
                    secondary=data.get("secondary", "blue"),
                    accent=data.get("accent", "magenta"),
                    success=data.get("success", "green"),
                    warning=data.get("warning", "yellow"),
                    error=data.get("error", "red"),
                    info=data.get("info", "cyan"),
                    dim=data.get("dim", "dim"),
                    panel_border=data.get("panel_border", "cyan"),
                    table_header=data.get("table_header", "bold cyan"),
                    banner_gradient=grad,
                    prompt_char=data.get("prompt_char", "⚡"),
                )
        except Exception:
            pass
    return _DEFAULT_THEME


def get_rich_theme(theme: Optional[ThemeConfig] = None) -> Theme:
    """Build a Rich Theme mapping semantic styles to active theme colors."""
    t = theme or get_current_theme()
    return Theme({
        "theme.primary": t.primary,
        "theme.secondary": t.secondary,
        "theme.accent": t.accent,
        "theme.success": t.success,
        "theme.warning": t.warning,
        "theme.error": t.error,
        "theme.info": t.info,
        "theme.dim": t.dim,
        "theme.border": t.panel_border,
        "theme.header": t.table_header,
    })


def get_themed_console(theme: Optional[ThemeConfig] = None) -> Console:
    """Return a Rich Console instance configured with the active theme."""
    t = theme or get_current_theme()
    return Console(theme=get_rich_theme(t))


def themed_panel(
    renderable: Any,
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    theme: Optional[ThemeConfig] = None,
    **kwargs: Any,
) -> Panel:
    """Return a Rich Panel styled with the active theme's borders and colors."""
    t = theme or get_current_theme()
    border_style = kwargs.pop("border_style", t.panel_border)
    formatted_title = f"[{t.primary}]{title}[/{t.primary}]" if title else None
    formatted_subtitle = f"[{t.dim}]{subtitle}[/{t.dim}]" if subtitle else None
    return Panel(
        renderable,
        title=formatted_title,
        subtitle=formatted_subtitle,
        border_style=border_style,
        **kwargs,
    )


def themed_table(
    *columns: Any,
    title: Optional[str] = None,
    theme: Optional[ThemeConfig] = None,
    **kwargs: Any,
) -> Table:
    """Return a Rich Table styled with the active theme's borders and header styling."""
    t = theme or get_current_theme()
    border_style = kwargs.pop("border_style", t.panel_border)
    formatted_title = f"[{t.table_header}]{title}[/{t.table_header}]" if title else None
    return Table(
        *columns,
        title=formatted_title,
        border_style=border_style,
        **kwargs,
    )


def get_prompt_symbol() -> str:
    """Return the active theme's prompt character."""
    return get_current_theme().prompt_char
