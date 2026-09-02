"""Rudra Smart Oracle & Natural Language Intent Resolver.

Translates plain-English requests and cryptic system/compiler error messages
into exact Rudra CLI commands with 1-click execution.
"""

from __future__ import annotations

import os
import platform
import re
import subprocess
from typing import Optional, Tuple
import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm
from rich.table import Table

console = Console()
app = typer.Typer(
    name="oracle",
    help="🔮 Rudra Smart Oracle — Natural language command assistant & error explainer.",
    no_args_is_help=True,
)

KNOWLEDGE_BASE: list[dict] = [
    # Drivers & Hardware
    {
        "keywords": ["driver", "audio", "sound", "speaker", "mic", "rfkill", "wifi", "bluetooth", "hardware", "fix driver"],
        "command": "rudra driver doctor",
        "desc": "Diagnose and auto-repair hardware drivers, audio hangs, and rfkill blocks",
    },
    {
        "keywords": ["install driver", "auto driver", "best driver", "graphics driver", "gpu driver", "nvidia", "amd", "vulkan", "microcode"],
        "command": "rudra driver auto",
        "desc": "Auto-detect all connected hardware and install optimal driver suite & microcode",
    },
    {
        "keywords": ["backup driver", "export driver", "save driver"],
        "command": "rudra driver backup ./drivers_backup",
        "desc": "Export all 3rd-party and OEM hardware drivers to a backup folder",
    },
    {
        "keywords": ["firmware", "bios", "uefi", "update bios"],
        "command": "rudra driver firmware --update",
        "desc": "Check and install UEFI, BIOS, and peripheral firmware updates",
    },

    # Windows Overlord (rudra win)
    {
        "keywords": ["debloat", "remove bloat", "uninstall junk", "candy crush", "xbox app"],
        "command": "rudra win debloat",
        "desc": "Purge preinstalled Windows bloatware and sponsored apps",
    },
    {
        "keywords": ["privacy", "telemetry", "tracking", "advertising id", "spyware"],
        "command": "rudra win privacy",
        "desc": "Disable Windows Telemetry, Diagnostic Tracking, and Advertising ID",
    },
    {
        "keywords": ["copilot", "recall", "ai recall", "turn off ai", "kill copilot"],
        "command": "rudra win copilot off",
        "desc": "Disable Windows Copilot and Recall AI data harvesting",
    },
    {
        "keywords": ["classic menu", "context menu", "right click menu", "windows 11 menu"],
        "command": "rudra win classic-menu on",
        "desc": "Restore classic Windows 10 right-click menu on Windows 11",
    },
    {
        "keywords": ["explorer", "show extension", "hidden file", "this pc"],
        "command": "rudra win explorer",
        "desc": "Show file extensions, reveal hidden files, and open to 'This PC'",
    },
    {
        "keywords": ["godmode", "control panel folder"],
        "command": "rudra win godmode",
        "desc": "Create GodMode Master Control Panel folder on Desktop",
    },
    {
        "keywords": ["ultimate performance", "power plan", "fast power", "gaming power"],
        "command": "rudra win perf ultimate-plan",
        "desc": "Unlock and activate the hidden Ultimate Performance power scheme",
    },
    {
        "keywords": ["pause update", "stop update", "freeze update", "block update"],
        "command": "rudra win update pause --years 50",
        "desc": "Pause Windows updates indefinitely (up to year 2099)",
    },
    {
        "keywords": ["block reboot", "stop reboot", "auto restart"],
        "command": "rudra win update block-reboot",
        "desc": "Prevent Windows from restarting automatically while user is logged on",
    },
    {
        "keywords": ["wsl", "wsl ram", "wsl memory", "kill wsl", "wsl shutdown"],
        "command": "rudra win wsl shutdown",
        "desc": "Terminate all WSL2 virtual machines to reclaim 100% host RAM",
    },
    {
        "keywords": ["game dvr", "input lag", "game bar"],
        "command": "rudra win perf game-dvr off",
        "desc": "Disable Xbox Game DVR background recording for zero input lag",
    },

    # System & Optimization
    {
        "keywords": ["update", "upgrade", "update system", "update packages", "pacman -syu", "apt update"],
        "command": "rudra system upgrade",
        "desc": "Upgrade all system packages across native package managers, Flatpaks & toolchains",
    },
    {
        "keywords": ["clean", "disk space", "free space", "clear cache", "optimize", "trim", "ram free"],
        "command": "rudra system optimize",
        "desc": "Clean package caches, vacuum journal logs, release RAM, and TRIM SSDs",
    },
    {
        "keywords": ["doctor", "heal", "broken package", "keyring", "dpkg locked", "pacman db lock"],
        "command": "rudra heal doctor",
        "desc": "Scan and self-heal broken package managers, database locks, and keyrings",
    },

    # Git
    {
        "keywords": ["git audit", "leaked secret", "api key leak", "secret scan", "git doctor"],
        "command": "rudra git audit",
        "desc": "Scan git repository for leaked API keys, tokens, and tracked .env files",
    },
    {
        "keywords": ["git panic", "boss is coming", "hide work", "emergency stash"],
        "command": "rudra git panic",
        "desc": "Emergency hide: safely stashes all work, switches to dummy branch, and wipes screen",
    },
    {
        "keywords": ["git graph", "git tree", "branch tree"],
        "command": "rudra git graph",
        "desc": "Display visual colored ASCII git commit tree",
    },
    {
        "keywords": ["prune branch", "clean branch", "delete merged branches"],
        "command": "rudra git prune",
        "desc": "Prune local branches that have been merged and deleted on remote",
    },

    # Lab
    {
        "keywords": ["sandbox", "isolate", "run safely", "test untrusted", "lab run"],
        "command": "rudra lab isolate ./path",
        "desc": "One-shot safe containerized/sandboxed execution with traffic analysis",
    },
    {
        "keywords": ["lab clean", "clean lab", "remove dead containers", "prune lab"],
        "command": "rudra lab cleanup",
        "desc": "Purge expired lab workspaces, temporary mounts, and old run logs",
    },
    {
        "keywords": ["quick sandbox", "quick python", "quick node", "scratchpad"],
        "command": "rudra lab quick python",
        "desc": "Instant throwaway scratchpad environment in an isolated sandbox",
    },
]

ERROR_DATABASE: list[dict] = [
    {
        "patterns": [r"could not lock database", r"/var/lib/pacman/db\.lck", r"Could not get lock /var/lib/dpkg/lock"],
        "title": "Package Manager Database Lock",
        "explanation": "Another package manager process crashed or is running in the background, leaving a lock file behind.",
        "fix_cmd": "rudra heal system",
    },
    {
        "patterns": [r"invalid or corrupted package \(PGP signature\)", r"keyring is not valid", r"GPG error"],
        "title": "Corrupted GPG Keyring / Signatures",
        "explanation": "Arch or Debian package signing keys are outdated or corrupted.",
        "fix_cmd": "rudra heal keyring",
    },
    {
        "patterns": [r"permission denied", r"EACCES", r"Operation not permitted"],
        "title": "Permission Denied",
        "explanation": "Current user lacks filesystem or administrative privileges for this resource.",
        "fix_cmd": "rudra heal doctor",
    },
    {
        "patterns": [r"fatal: not a git repository", r"fatal: Pathspec.*is in submodule"],
        "title": "Git Context Missing",
        "explanation": "Command was executed outside of a valid git repository working directory.",
        "fix_cmd": "git init",
    },
    {
        "patterns": [r"port already in use", r"EADDRINUSE", r"address already in use"],
        "title": "Port Collision (Address In Use)",
        "explanation": "Another process or daemon is already listening on the requested port.",
        "fix_cmd": "rudra recon-tools ports",
    },
    {
        "patterns": [r"No soundcards found", r"Connection to PulseAudio failed", r"PipeWire error"],
        "title": "Audio Subsystem Freeze",
        "explanation": "Audio daemon or soundcard kernel driver failed to initialize.",
        "fix_cmd": "rudra driver doctor",
    },
]


def resolve_intent(query: str) -> list[dict]:
    """Score and match knowledge base commands based on user query."""
    q_tokens = set(re.findall(r"\w+", query.lower()))
    matches = []

    for item in KNOWLEDGE_BASE:
        score = 0
        for kw in item["keywords"]:
            kw_tokens = set(kw.lower().split())
            if kw_tokens.issubset(q_tokens):
                score += 3
            elif any(t in q_tokens for t in kw_tokens):
                score += 1
        if score > 0:
            matches.append((score, item))

    matches.sort(key=lambda x: x[0], reverse=True)
    return [m[1] for m in matches[:3]]


def explain_error_text(error_text: str) -> Optional[dict]:
    """Match error output against diagnostic database."""
    for err in ERROR_DATABASE:
        for pat in err["patterns"]:
            if re.search(pat, error_text, re.IGNORECASE):
                return err
    return None


@app.command(name="ask")
def ask_command(
    query: str = typer.Argument(..., help="What do you want to accomplish? (e.g. 'my audio is broken', 'turn off copilot', 'clean disk')"),
    execute: bool = typer.Option(False, "--yes", "-y", help="Auto-execute the top suggested command"),
):
    """Ask Rudra what command to run using plain human language."""
    console.print(Panel.fit(f"[bold cyan]🔮 Rudra Oracle — Intent Resolution[/bold cyan]\n[dim]Query: \"{query}\"[/dim]", border_style="cyan"))

    results = resolve_intent(query)
    if not results:
        console.print("[yellow]Could not find a direct match. Try asking differently, or run [bold cyan]rudra --help[/bold cyan].[/yellow]")
        return

    top_match = results[0]
    console.print(f"\n[bold green]Recommended Command:[/bold green] [bold cyan]{top_match['command']}[/bold cyan]")
    console.print(f"[dim]Purpose: {top_match['desc']}[/dim]\n")

    if len(results) > 1:
        console.print("[bold]Other related options:[/bold]")
        for r in results[1:]:
            console.print(f"  • [cyan]{r['command']}[/cyan] — [dim]{r['desc']}[/dim]")
        console.print()

    run_now = execute
    if not execute:
        run_now = Confirm.ask("Execute this command now?", default=True)

    if run_now:
        cmd_parts = top_match["command"].split()
        console.print(f"[bold green]▶ Running: {top_match['command']}[/bold green]\n")
        subprocess.run(cmd_parts)


@app.command(name="explain")
def explain_command(
    error_text: str = typer.Argument(..., help="Paste error message or diagnostic snippet to explain"),
):
    """Explain a cryptic system/compiler/package error and provide instant fixes."""
    console.print(Panel.fit("[bold cyan]🩺 Rudra Error Diagnostician[/bold cyan]", border_style="cyan"))

    explanation = explain_error_text(error_text)
    if explanation:
        console.print(f"\n[bold red]Detected Issue:[/bold red] [bold]{explanation['title']}[/bold]")
        console.print(f"[bold]Root Cause:[/bold] {explanation['explanation']}")
        console.print(f"\n[bold green]Suggested Resolution:[/bold green] [bold cyan]{explanation['fix_cmd']}[/bold cyan]\n")

        if Confirm.ask(f"Run '{explanation['fix_cmd']}' to fix this now?", default=True):
            subprocess.run(explanation["fix_cmd"].split())
    else:
        console.print(f"[yellow]No exact match found in error catalog. Analyzing snippet general traits...[/yellow]")
        if "lock" in error_text.lower():
            console.print("  • Looks like a concurrency lock. Try running: [bold cyan]rudra heal system[/bold cyan]")
        elif "driver" in error_text.lower() or "audio" in error_text.lower() or "firmware" in error_text.lower():
            console.print("  • Looks like a hardware driver failure. Try running: [bold cyan]rudra driver doctor[/bold cyan]")
        else:
            console.print("  • Run [bold cyan]rudra heal doctor[/bold cyan] for general system diagnosis.")
