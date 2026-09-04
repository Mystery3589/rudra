"""Firmware / UEFI / BIOS setup reboot utility for Rudra System."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel

console = Console()


def _t():
    try:
        from rudra.theme import get_current_theme
        return get_current_theme()
    except Exception:
        from rudra.theme import ThemeConfig
        return ThemeConfig()


def is_efi_supported() -> tuple[bool, str]:
    """Check if the system supports rebooting directly into UEFI/BIOS settings."""
    os_type = platform.system()
    if os_type == "Linux":
        efi_dir = Path("/sys/firmware/efi")
        if not efi_dir.exists():
            return False, "System was booted in legacy BIOS/CSM mode. UEFI firmware interface is not available."

        if not shutil.which("systemctl"):
            return False, "systemctl is not found on this system."

        return True, "UEFI firmware setup is supported on this system."

    elif os_type == "Windows":
        return True, "Windows UEFI firmware setup is supported via shutdown.exe."

    return False, f"Firmware setup reboot is not supported on {os_type}."


def reboot_to_firmware(
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip confirmation prompt and reboot immediately.")] = False,
    check: Annotated[bool, typer.Option("--check", "-c", help="Check if booting to firmware is supported without rebooting.")] = False,
):
    """Reboot the system directly into UEFI/BIOS firmware settings."""
    th = _t()
    supported, msg = is_efi_supported()

    if check:
        if supported:
            console.print(
                Panel(
                    f"[bold {th.success}]✓ {msg}[/bold {th.success}]\n\n"
                    f"[{th.dim}]You can boot into firmware settings with: [bold]rudra system firmware[/bold] or [bold]rudra bios[/bold][/{th.dim}]",
                    title=f"[{th.primary}]{th.prompt_char} Firmware Setup Capability[/{th.primary}]",
                    border_style=th.panel_border,
                )
            )
        else:
            console.print(
                Panel(
                    f"[bold {th.error}]✖ {msg}[/bold {th.error}]",
                    title=f"[{th.error}]Firmware Setup Capability[/{th.error}]",
                    border_style=th.error,
                )
            )
        return

    if not supported:
        console.print(f"[bold {th.error}]✖ Cannot reboot to firmware: {msg}[/bold {th.error}]")
        raise typer.Exit(1)

    if not yes:
        confirm = typer.confirm(
            "⚠️  Reboot into UEFI/BIOS firmware settings now?",
            default=False,
        )
        if not confirm:
            console.print(f"[{th.dim}]Cancelled.[/{th.dim}]")
            return

    console.print(f"[bold {th.warning}]{th.prompt_char} Rebooting into UEFI/BIOS firmware settings...[/bold {th.warning}]")

    os_type = platform.system()
    if os_type == "Linux":
        res = subprocess.run(["systemctl", "reboot", "--firmware-setup"])
        if res.returncode != 0:
            console.print(f"[{th.dim}]Requesting privileges via sudo...[/{th.dim}]")
            subprocess.run(["sudo", "systemctl", "reboot", "--firmware-setup"])
    elif os_type == "Windows":
        subprocess.run(["shutdown", "/r", "/fw", "/t", "0"])
