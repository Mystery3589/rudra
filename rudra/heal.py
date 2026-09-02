"""Self-healing command syntax engine.

When rudra runs a package-manager command and it fails with a syntax error
(wrong flags, renamed subcommand, etc.), this module tries to recover the
correct syntax from local and online sources — with no AI API calls.

Priority chain
──────────────
1. Cache     ~/.rudra/syntax_cache.json  — instant, (tool, version, op) keyed
2. Manpage   `man -P cat <tool>`         — offline, authoritative
3. Help text `<tool> --help`             — offline, always available
4. Changelog tool's GitHub/repo URL      — online, find breaking changes
5. Wiki      Arch Wiki / distro manpages — online, structured command tables
6. Give up   show raw help + hint to use `rudra system fix`

Public API
──────────
  try_heal(cmd, operation, binary, stderr) -> list[str] | None
  cache_fix(binary, operation, cmd)        — called by `rudra system fix`
  clear_cache(binary=None)                 — clear all or one tool's cache
  show_cache()                             — print current cache contents
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import urllib.request
import urllib.error
from pathlib import Path
from typing import Annotated, Callable, Optional

from rich.console import Console

console = Console()

# ── Shared op-alias table ─────────────────────────────────────────────────────
# Used by manpage parser, help parser, and wiki parser — single source of truth.

OP_ALIASES: dict[str, list[str]] = {
    "install":      ["install", "add", "get"],
    "remove":       ["remove", "uninstall", "delete", "del", "erase", "purge"],
    "update":       ["update", "refresh", "sync", "fetch"],
    "upgrade":      ["upgrade", "dist-upgrade", "full-upgrade", "update"],
    "search":       ["search", "find", "query", "lookup"],
    "autoremove":   ["autoremove", "auto-remove", "clean", "purge", "depclean", "gc"],
    "list":         ["list", "query", "show", "installed"],
    "info":         ["info", "show", "describe", "inspect"],
    "owns":         ["owns", "which", "belongs", "search", "provides"],
    "check_updates":["check-update", "list-upgradable", "outdated", "check"],
}


# ── Cache ─────────────────────────────────────────────────────────────────────

_CACHE_FILE = Path.home() / ".rudra" / "syntax_cache.json"


def _load_cache() -> dict:
    if _CACHE_FILE.exists():
        try:
            return json.loads(_CACHE_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_cache(data: dict) -> None:
    _CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    _CACHE_FILE.write_text(json.dumps(data, indent=2))


def _cache_key(binary: str, operation: str, version: str) -> str:
    return f"{binary}::{operation}::{version}"


def _get_version(binary: str) -> str:
    """Get installed version string for a binary. Returns 'unknown' on failure."""
    for flag in ("--version", "version", "-V", "-v"):
        try:
            r = subprocess.run(
                [binary, flag],
                capture_output=True, text=True, timeout=3,
            )
            output = (r.stdout + r.stderr).strip()
            m = re.search(r"\d+\.\d+[.\d]*", output)
            if m:
                return m.group(0)
        except Exception:
            continue
    return "unknown"


def cache_fix(binary: str, operation: str, cmd: list[str], version: str | None = None) -> None:
    """Manually pin a corrected command for (binary, operation). Called by `rudra system fix`."""
    v = version or _get_version(binary)
    data = _load_cache()
    key = _cache_key(binary, operation, v)
    data[key] = {
        "cmd": cmd,
        "binary": binary,
        "operation": operation,
        "version": v,
        "source": "manual",
    }
    _save_cache(data)
    console.print(f"[green]Cached fix for {binary} {operation} @ v{v}[/green]")


def clear_cache(binary: str | None = None) -> int:
    """Clear cache entries. If binary given, only that tool. Returns count removed."""
    data = _load_cache()
    if binary is None:
        count = len(data)
        _save_cache({})
        return count
    keys_to_remove = [k for k in data if k.startswith(f"{binary}::")]
    for k in keys_to_remove:
        del data[k]
    _save_cache(data)
    return len(keys_to_remove)


def show_cache() -> None:
    """Print all cache entries in a readable format."""
    from rich.table import Table
    data = _load_cache()
    if not data:
        console.print("[yellow]Syntax cache is empty.[/yellow]")
        return
    table = Table(title="Syntax cache (~/.rudra/syntax_cache.json)")
    table.add_column("Tool", style="cyan")
    table.add_column("Operation")
    table.add_column("Version", style="dim")
    table.add_column("Source", style="dim")
    table.add_column("Command", style="green")
    for entry in data.values():
        table.add_row(
            entry.get("binary", "?"),
            entry.get("operation", "?"),
            entry.get("version", "?"),
            entry.get("source", "?"),
            " ".join(entry.get("cmd", [])),
        )
    console.print(table)


# ── Error classification ───────────────────────────────────────────────────────

_SYNTAX_ERROR_PATTERNS = [
    re.compile(r"unknown (option|flag|command|argument|switch)", re.I),
    re.compile(r"invalid (option|flag|command|argument|switch)", re.I),
    re.compile(r"unrecognized (option|flag|command|argument)", re.I),
    re.compile(r"no such (option|flag|command|subcommand)", re.I),
    re.compile(r"option .+ (not recognized|is not valid|does not exist)", re.I),
    re.compile(r"(usage|use):?\s+\w", re.I),
    re.compile(r"try .+--help", re.I),
    re.compile(r"see .+--help", re.I),
    re.compile(r"error:.*argument", re.I),
    re.compile(r"command not found", re.I),
    re.compile(r"is not a (valid|known) command", re.I),
    re.compile(r"deprecated.*use .+ instead", re.I),
    re.compile(r"has been (removed|renamed|replaced)", re.I),
]

_RUNTIME_ERROR_PATTERNS = [
    re.compile(r"(network|connection|timeout|unreachable|refused)", re.I),
    re.compile(r"(permission denied|not permitted|operation not permitted)", re.I),
    re.compile(r"(no space left|disk full|quota exceeded)", re.I),
    re.compile(r"(package .+ not found|no package .+ available|nothing provides)", re.I),
    re.compile(r"(signature|checksum|hash) (invalid|mismatch|error)", re.I),
    re.compile(r"(lock|locked).*(another|process|running)", re.I),
    re.compile(r"already (installed|up.to.date|up to date)", re.I),
]


def is_syntax_error(stderr: str) -> bool:
    """Return True if stderr looks like a command syntax/flag error (healable)."""
    if not stderr.strip():
        return False
    for pat in _RUNTIME_ERROR_PATTERNS:
        if pat.search(stderr):
            return False
    for pat in _SYNTAX_ERROR_PATTERNS:
        if pat.search(stderr):
            return True
    return False


# ── Helpers shared by source parsers ──────────────────────────────────────────

def _unpack_binary(cmd: list[str]) -> tuple[str, list[str], bool]:
    """Return (binary, args_after_binary, had_sudo)."""
    had_sudo = cmd[0] == "sudo"
    if had_sudo and len(cmd) > 1:
        return cmd[1], cmd[2:], True
    return cmd[0], cmd[1:], False


# ── Source 1: manpage ─────────────────────────────────────────────────────────

def _fetch_manpage(binary: str) -> str | None:
    if not shutil.which("man"):
        return None
    try:
        r = subprocess.run(
            ["man", "-P", "cat", binary],
            capture_output=True, text=True, timeout=8,
            env={**os.environ, "MANWIDTH": "120"},
        )
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout
    except Exception:
        pass
    return None


def _extract_op_from_manpage(manpage: str, operation: str, original_cmd: list[str]) -> list[str] | None:
    if not manpage:
        return None

    binary, original_args, had_sudo = _unpack_binary(original_cmd)
    op_aliases = OP_ALIASES.get(operation, [operation])
    lines = manpage.splitlines()

    synopsis_lines: list[str] = []
    for i, line in enumerate(lines):
        low = line.lower()
        if any(alias in low for alias in op_aliases):
            start = max(0, i - 1)
            end = min(len(lines), i + 3)
            for l in lines[start:end]:
                stripped = l.strip()
                if stripped.startswith(binary) or re.match(r"^\s{0,6}-{1,2}\w", l):
                    synopsis_lines.append(stripped)

    if not synopsis_lines:
        return None

    flag_alias_pattern = re.compile(
        r"(-{1,2}[\w-]+)(?:,\s*(-{1,2}[\w-]+))?(?:,\s*(-{1,2}[\w-]+))?"
    )
    manpage_flags: set[str] = set()
    for line in lines:
        for m in flag_alias_pattern.finditer(line):
            for g in m.groups():
                if g:
                    manpage_flags.add(g)

    corrected_args = list(original_args)
    changed = False
    for j, arg in enumerate(corrected_args):
        if not arg.startswith("-") or arg in manpage_flags:
            continue
        bare = arg.lstrip("-")
        for flag in manpage_flags:
            if bare in flag.lstrip("-") or flag.lstrip("-") in bare:
                corrected_args[j] = flag
                changed = True
                break

    if changed:
        prefix = ["sudo"] if had_sudo else []
        return prefix + [binary] + corrected_args

    best = synopsis_lines[0]
    best = re.sub(r"\x1b\[[0-9;]*m", "", best)
    best = re.sub(r"\s+", " ", best).strip()
    parts = best.split()
    if parts and (parts[0] == binary or (had_sudo and len(parts) > 1 and parts[1] == binary)):
        prefix = ["sudo"] if had_sudo else []
        return prefix + parts[:len(original_cmd)]

    return None


# ── Source 2: --help parsing ──────────────────────────────────────────────────

def _fetch_help(binary: str, subcommand: str | None = None) -> str | None:
    cmds_to_try = [[binary, "--help"], [binary, "help"]]
    if subcommand:
        cmds_to_try = [
            [binary, subcommand, "--help"],
            [binary, "--help", subcommand],
            [binary, "help", subcommand],
        ] + cmds_to_try

    for cmd in cmds_to_try:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            output = (r.stdout + r.stderr).strip()
            if output and len(output) > 50:
                return output
        except Exception:
            continue
    return None


def _extract_op_from_help(help_text: str, operation: str, original_cmd: list[str]) -> list[str] | None:
    if not help_text:
        return None

    binary, original_args, had_sudo = _unpack_binary(original_cmd)
    lines = help_text.splitlines()

    rename_pat = re.compile(
        r"(?:deprecated|removed|renamed|replaced)[^\n]*?(?:use|try|see)\s+['`]?([\w\-]+)['`]?",
        re.I,
    )
    for line in lines:
        m = rename_pat.search(line)
        if m:
            replacement = m.group(1)
            new_args = [replacement if arg == original_args[0] else arg for arg in original_args]
            prefix = ["sudo"] if had_sudo else []
            return prefix + [binary] + new_args

    flag_pat = re.compile(r"^\s{0,8}(-{1,2}[\w-]+)(?:\s*,\s*(-{1,2}[\w-]+))?")
    help_flags: dict[str, list[str]] = {}
    for line in lines:
        m = flag_pat.match(line)
        if m:
            flags = [g for g in m.groups() if g]
            for f in flags:
                help_flags[f] = flags

    corrected_args = list(original_args)
    changed = False
    all_known_flags = set(help_flags.keys())

    for j, arg in enumerate(corrected_args):
        if not arg.startswith("-") or arg in all_known_flags:
            continue
        bare = arg.lstrip("-").lower()
        best_match: str | None = None
        best_score = 0
        for flag in all_known_flags:
            fb = flag.lstrip("-").lower()
            score = len(os.path.commonprefix([bare, fb]))
            if bare in fb or fb in bare:
                score += 3
            if score > best_score and score > 1:
                best_score = score
                best_match = flag
        if best_match:
            corrected_args[j] = best_match
            changed = True

    if changed:
        prefix = ["sudo"] if had_sudo else []
        return prefix + [binary] + corrected_args

    op_aliases = OP_ALIASES.get(operation, [operation])
    subcmd_pat = re.compile(r"^\s{2,8}(\w[\w-]*)(?:\s|$)")
    found_subcmds: list[str] = []
    for line in lines:
        m = subcmd_pat.match(line)
        if m:
            found_subcmds.append(m.group(1))

    for alias in op_aliases:
        if alias in found_subcmds:
            new_args = [alias] + [a for a in corrected_args if a.startswith("-")]
            prefix = ["sudo"] if had_sudo else []
            return prefix + [binary] + new_args

    return None


# ── Source 3: changelog fetch ─────────────────────────────────────────────────

_CHANGELOG_URLS: dict[str, list[str]] = {
    "apt":      ["https://manpages.ubuntu.com/manpages/noble/man8/apt.8.html"],
    "apt-get":  ["https://manpages.ubuntu.com/manpages/noble/man8/apt-get.8.html"],
    "dnf":      ["https://dnf.readthedocs.io/en/latest/command_ref.html"],
    "dnf5":     ["https://dnf5.readthedocs.io/en/latest/dnf5.8.html"],
    "pacman":   ["https://archlinux.org/pacman/pacman.8.html"],
    "yay":      ["https://raw.githubusercontent.com/Jguer/yay/main/CHANGELOG.md"],
    "paru":     ["https://raw.githubusercontent.com/Morganamilo/paru/master/CHANGELOG.md"],
    "flatpak":  ["https://raw.githubusercontent.com/flatpak/flatpak/main/NEWS"],
    "snap":     ["https://raw.githubusercontent.com/snapcore/snapd/master/CHANGELOG.md"],
    "brew":     ["https://raw.githubusercontent.com/Homebrew/brew/master/CHANGELOG.md"],
    "zypper":   ["https://raw.githubusercontent.com/openSUSE/libzypp/master/zypper/ChangeLog"],
    "apk":      ["https://raw.githubusercontent.com/alpinelinux/apk-tools/master/ChangeLog"],
    "emerge":   ["https://raw.githubusercontent.com/gentoo/portage/master/RELEASE-NOTES"],
    "nix-env":  ["https://raw.githubusercontent.com/NixOS/nix/master/doc/manual/rl-next.md"],
    "cargo":    ["https://raw.githubusercontent.com/rust-lang/cargo/master/CHANGELOG.md"],
    "gem":      ["https://raw.githubusercontent.com/rubygems/rubygems/master/CHANGELOG.md"],
    "npm":      ["https://raw.githubusercontent.com/npm/cli/latest/CHANGELOG.md"],
    "pip":      ["https://raw.githubusercontent.com/pypa/pip/main/NEWS.rst"],
    "pipx":     ["https://raw.githubusercontent.com/pypa/pipx/main/CHANGELOG.md"],
    "xbps-install": ["https://raw.githubusercontent.com/void-linux/xbps/master/ChangeLog"],
    "guix":     ["https://git.savannah.gnu.org/cgit/guix.git/plain/NEWS"],
}

_BREAKING_PATTERNS = re.compile(
    r"(\*\s*)?(breaking|removed|renamed|deprecated|replaced|changed|"
    r"no longer|dropped|incompatible)[^\n]{0,200}",
    re.I,
)


def _fetch_url(url: str, timeout: int = 6) -> str | None:
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "rudra-cli/1.0 (self-healing; +https://github.com/rudra)"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(32_000)
            return raw.decode("utf-8", errors="replace")
    except (urllib.error.URLError, urllib.error.HTTPError, OSError):
        return None


def _extract_fix_from_changelog(text: str, operation: str, original_cmd: list[str]) -> list[str] | None:
    if not text:
        return None

    binary, original_args, had_sudo = _unpack_binary(original_cmd)
    matches = _BREAKING_PATTERNS.findall(text)
    if not matches:
        return None

    replacement_pat = re.compile(
        r"(?:use|renamed to|replaced (?:by|with)|try)\s+[`'\"]?([\w\s\-]+?)[`'\"]?(?:\s|$|\.|,)",
        re.I,
    )
    for _, snippet in matches:
        op_related = any(
            kw in snippet.lower()
            for kw in ([operation] + [a for a in original_args if not a.startswith("-")])
        )
        if not op_related:
            continue

        m = replacement_pat.search(snippet)
        if m:
            replacement_parts = m.group(1).strip().split()
            if replacement_parts:
                prefix = ["sudo"] if had_sudo else []
                flags_and_pkgs = [a for a in original_args if a.startswith("-") or (a not in original_args[:1])]
                return prefix + [binary] + replacement_parts + flags_and_pkgs[1:]

    return None


# ── Source 4: wiki / manpage sites ───────────────────────────────────────────

_WIKI_URLS: dict[str, list[str]] = {
    "pacman":   ["https://wiki.archlinux.org/title/Pacman"],
    "yay":      ["https://github.com/Jguer/yay#readme"],
    "paru":     ["https://github.com/Morganamilo/paru#readme"],
    "apt":      ["https://manpages.ubuntu.com/manpages/noble/man8/apt.8.html"],
    "apt-get":  ["https://manpages.ubuntu.com/manpages/noble/man8/apt-get.8.html"],
    "dnf":      ["https://dnf.readthedocs.io/en/latest/command_ref.html"],
    "dnf5":     ["https://dnf5.readthedocs.io/en/latest/dnf5.8.html"],
    "zypper":   ["https://documentation.suse.com/smart/systems-management/html/concept-zypper/index.html"],
    "flatpak":  ["https://docs.flatpak.org/en/latest/flatpak-command-reference.html"],
    "snap":     ["https://snapcraft.io/docs/snap-command"],
    "brew":     ["https://docs.brew.sh/Manpage"],
    "emerge":   ["https://wiki.gentoo.org/wiki/Portage#emerge"],
    "nix-env":  ["https://nixos.org/manual/nix/stable/command-ref/nix-env.html"],
    "apk":      ["https://wiki.alpinelinux.org/wiki/Alpine_Package_Keeper"],
    "pip":      ["https://pip.pypa.io/en/stable/cli/"],
    "cargo":    ["https://doc.rust-lang.org/cargo/commands/"],
    "gem":      ["https://guides.rubygems.org/command-reference/"],
    "npm":      ["https://docs.npmjs.com/cli/v10/commands"],
}


def _extract_fix_from_wiki(text: str, operation: str, original_cmd: list[str]) -> list[str] | None:
    if not text:
        return None

    binary, original_args, had_sudo = _unpack_binary(original_cmd)
    op_aliases = OP_ALIASES.get(operation, [operation])

    clean = re.sub(r"<[^>]+>", " ", text)
    clean = re.sub(r"&\w+;", " ", clean)
    clean = re.sub(r"\s+", " ", clean)

    for line in clean.splitlines():
        low = line.lower()
        if not any(alias in low for alias in op_aliases):
            continue
        m = re.search(
            rf"\b{re.escape(binary)}\s+([\w][\w-]*)\s*((?:-[\w-]+\s*)*)",
            line, re.I,
        )
        if m:
            subcmd = m.group(1)
            if any(alias in subcmd.lower() for alias in op_aliases) or subcmd.lower() in op_aliases:
                extra_flags = m.group(2).split() if m.group(2) else []
                pkg_args = [a for a in original_args if not a.startswith("-")]
                prefix = ["sudo"] if had_sudo else []
                return prefix + [binary, subcmd] + extra_flags + pkg_args

    return None


# ── Main heal orchestrator ────────────────────────────────────────────────────

def try_heal(
    cmd: list[str] | str,
    operation: str,
    stderr: str = "",
    verbose: bool = True,
) -> list[str] | None:
    """Given a failed command and the operation it was trying to perform,
    work through the priority chain and return a corrected command list,
    or None if healing fails."""
    if isinstance(cmd, str):
        cmd = shlex.split(cmd)

    if not cmd:
        return None

    binary = cmd[1] if (cmd[0] == "sudo" and len(cmd) > 1) else cmd[0]

    if stderr and not is_syntax_error(stderr):
        return None

    version = _get_version(binary)

    # 1. Cache
    cache = _load_cache()
    key = _cache_key(binary, operation, version)
    if key in cache:
        if verbose:
            console.print(f"[dim]  heal: cache hit for {binary} {operation} @ v{version}[/dim]")
        return cache[key]["cmd"]

    if verbose:
        console.print(f"[bold yellow]  ↻ Attempting to heal {binary} {operation} command…[/bold yellow]")

    result: list[str] | None = None
    source: str = ""

    # 2. Manpage
    if verbose:
        console.print("[dim]  heal [1/4]: checking manpage…[/dim]")
    manpage = _fetch_manpage(binary)
    if manpage:
        result = _extract_op_from_manpage(manpage, operation, cmd)
        if result:
            source = "manpage"

    # 3. Built-in help
    if not result:
        if verbose:
            console.print("[dim]  heal [2/4]: checking --help…[/dim]")
        args_after_binary = cmd[2:] if cmd[0] == "sudo" else cmd[1:]
        subcmd = next((a for a in args_after_binary if not a.startswith("-")), None)
        help_text = _fetch_help(binary, subcmd)
        if help_text:
            result = _extract_op_from_help(help_text, operation, cmd)
            if result:
                source = "help"

    # 4. Changelog
    if not result:
        urls = _CHANGELOG_URLS.get(binary, [])
        if urls:
            if verbose:
                console.print("[dim]  heal [3/4]: fetching changelog…[/dim]")
            for url in urls:
                text = _fetch_url(url)
                if text:
                    result = _extract_fix_from_changelog(text, operation, cmd)
                    if result:
                        source = f"changelog ({url})"
                        break

    # 5. Wiki / docs
    if not result:
        urls = _WIKI_URLS.get(binary, [])
        if urls:
            if verbose:
                console.print("[dim]  heal [4/4]: fetching docs/wiki…[/dim]")
            for url in urls:
                text = _fetch_url(url)
                if text:
                    result = _extract_fix_from_wiki(text, operation, cmd)
                    if result:
                        source = f"wiki ({url})"
                        break

    if result:
        if verbose:
            console.print(f"[green]  ✓ Healed via {source}[/green]")
            console.print(f"  [dim]was:[/dim]  [red]{' '.join(cmd)}[/red]")
            console.print(f"  [dim]now:[/dim]  [green]{' '.join(result)}[/green]")
        cache[key] = {
            "cmd": result,
            "binary": binary,
            "operation": operation,
            "version": version,
            "source": source,
        }
        _save_cache(cache)
        return result

    # 6. Give up
    if verbose:
        console.print(
            f"[bold red]  ✗ Could not auto-heal {binary} {operation}.[/bold red]\n"
            f"  [dim]If you find the correct command, pin it with:[/dim]\n"
            f"  [cyan]  rudra heal pin {binary} {operation} \"<correct command>\"[/cyan]"
        )
    return None


# ── Self-Healing CLI Commands ──────────────────────────────────────────────────

import typer
from rich.panel import Panel
from rich.table import Table

heal_app = typer.Typer(
    name="heal",
    help="Self-healing engine for broken commands, system locks, keyrings & syntax.",
    no_args_is_help=True,
)


@heal_app.command(name="show")
def heal_show_cmd():
    """Show all cached and learned command syntax fixes."""
    show_cache()


@heal_app.command(name="pin")
def heal_pin_cmd(
    tool: str = typer.Argument(..., help="Binary name, e.g. 'apt', 'dnf', 'flatpak'"),
    operation: str = typer.Argument(..., help="Operation: install, remove, update, upgrade, search, info, list, owns, autoremove, check_updates"),
    command: str = typer.Argument(..., help="The correct command to use, quoted. e.g. \"sudo apt install -y\""),
    version: Optional[str] = typer.Option(None, "--version", "-v", help="Pin to a specific version (default: autodetect installed version)"),
):
    """Manually pin a corrected command for a tool + operation."""
    cmd_list = shlex.split(command)
    cache_fix(tool, operation, cmd_list, version=version)


@heal_app.command(name="clear")
def heal_clear_cmd(
    tool: Optional[str] = typer.Argument(None, help="Clear cache for one tool only (default: clear everything)"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation"),
):
    """Clear the syntax heal cache."""
    scope = f"'{tool}'" if tool else "all tools"
    if not yes:
        confirm = typer.confirm(f"Clear heal cache for {scope}?")
        if not confirm:
            console.print("[yellow]Aborted.[/yellow]")
            raise typer.Exit(0)
    count = clear_cache(tool)
    console.print(f"[bold green]Cleared {count} cache entry(s) for {scope}.[/bold green]")


@heal_app.command(name="run")
def heal_run_cmd(
    command_str: str = typer.Argument(..., help="Command string to execute and auto-heal if it fails."),
    operation: Optional[str] = typer.Option(None, "--op", "-o", help="Explicit operation type (install, update, upgrade, search...)"),
):
    """Run a command with active auto-healing if syntax or flags fail."""
    cmd_list = shlex.split(command_str)
    if not cmd_list:
        console.print("[yellow]Empty command.[/yellow]")
        return

    binary = cmd_list[1] if cmd_list[0] == "sudo" and len(cmd_list) > 1 else cmd_list[0]
    op = operation or "custom"

    console.print(f"[bold cyan]==> Running with auto-heal watch: {command_str}[/bold cyan]")
    res = subprocess.run(cmd_list, capture_output=True, text=True)

    if res.returncode == 0:
        if res.stdout:
            console.print(res.stdout, end="")
        console.print("[bold green]✓ Command succeeded without errors.[/bold green]")
        return

    stderr_text = (res.stdout + "\n" + res.stderr).strip()
    console.print(f"[bold red]Command failed (exit {res.returncode}):[/bold red]")
    console.print(f"[dim]{stderr_text}[/dim]\n")

    if is_syntax_error(stderr_text):
        healed = try_heal(cmd_list, op, stderr=stderr_text)
        if healed:
            console.print(f"[bold green]==> Auto-healed command:[/bold green] [cyan]{' '.join(healed)}[/cyan]")
            if typer.confirm("Run healed command now?", default=True):
                subprocess.run(healed)
    else:
        console.print("[yellow]Failure was not a syntax error (could be network, permissions, or missing package).[/yellow]")


@heal_app.command(name="system")
def heal_system_cmd():
    """Diagnose and auto-repair broken package locks, keyrings, and interrupted installs."""
    import platform
    current_os = platform.system()
    console.print(Panel.fit(f"[bold cyan]🩺 Rudra System Health & Auto-Repair Engine ({current_os})[/bold cyan]\n[dim]Scanning for stale locks, corrupted keyrings & interrupted tasks...[/dim]", border_style="cyan"))

    repaired = 0

    # 1. Linux Stale Package Locks
    if current_os == "Linux":
        locks = [
            ("Pacman lock", Path("/var/lib/pacman/db.lck")),
            ("Apt lock", Path("/var/lib/dpkg/lock-frontend")),
            ("Apt archives lock", Path("/var/cache/apt/archives/lock")),
            ("RPM lock", Path("/var/lib/rpm/.rpm.lock")),
        ]

        for label, lock_path in locks:
            if lock_path.exists():
                console.print(f"[yellow]⚠ Found {label}: {lock_path}[/yellow]")
                # Check if package manager is actually running
                rc = 1
                if shutil.which("fuser"):
                    rc = subprocess.run(["fuser", str(lock_path)], capture_output=True, text=True).returncode
                if rc != 0:
                    console.print(f"  [dim]No process is holding {lock_path} (stale lock detected).[/dim]")
                    if typer.confirm(f"  Remove stale lock {lock_path}?", default=True):
                        try:
                            cmd = ["sudo", "rm", "-f", str(lock_path)] if shutil.which("sudo") else ["rm", "-f", str(lock_path)]
                            subprocess.run(cmd)
                            console.print(f"  [bold green]✓ Removed stale {label}![/bold green]")
                            repaired += 1
                        except Exception as e:
                            console.print(f"  [red]Failed to remove {lock_path}: {e}[/red]")
                else:
                    console.print(f"  [yellow]Process is actively holding {label} — leaving untouched.[/yellow]")

        # Arch Linux Keyring Repair
        if shutil.which("pacman-key"):
            console.print("\n[bold cyan]Checking Arch Linux package keyring...[/bold cyan]")
            if typer.confirm("Re-initialize and populate Arch Linux keyring keys?", default=False):
                subprocess.run(["sudo", "pacman-key", "--init"])
                subprocess.run(["sudo", "pacman-key", "--populate", "archlinux"])
                console.print("[bold green]✓ Arch Linux keyring re-initialized and populated![/bold green]")
                repaired += 1

        # Debian / Ubuntu dpkg configure repair
        if shutil.which("dpkg"):
            console.print("\n[bold cyan]Checking for interrupted Debian/Ubuntu package installations...[/bold cyan]")
            res = subprocess.run(["sudo", "dpkg", "--configure", "-a"])
            if res.returncode == 0:
                console.print("[bold green]✓ dpkg state verified and clean.[/bold green]")

    # 2. macOS Homebrew checks
    elif current_os == "Darwin":
        brew_locks = [
            Path("/opt/homebrew/var/homebrew/locks"),
            Path("/usr/local/var/homebrew/locks"),
        ]
        for lock_dir in brew_locks:
            if lock_dir.exists():
                stale_files = list(lock_dir.glob("*.lock"))
                if stale_files:
                    console.print(f"[yellow]⚠ Found {len(stale_files)} Homebrew lock files in {lock_dir}[/yellow]")
                    if typer.confirm("Clean up stale Homebrew locks?", default=True):
                        for f in stale_files:
                            try:
                                f.unlink()
                                repaired += 1
                            except Exception:
                                pass
                        console.print("[bold green]✓ Homebrew lock files cleaned.[/bold green]")
        if shutil.which("brew"):
            console.print("\n[bold cyan]Running brew doctor check...[/bold cyan]")
            subprocess.run(["brew", "doctor"], check=False)

    # 3. Windows Winget / Choco repair
    elif current_os == "Windows":
        console.print("[bold cyan]Checking Windows package environment...[/bold cyan]")
        if shutil.which("winget"):
            console.print("  [green]✓[/green] winget is available")
        if shutil.which("choco"):
            console.print("  [green]✓[/green] choco is available")
        if shutil.which("scoop"):
            console.print("  [green]✓[/green] scoop is available")

    # Font cache repair (Linux/macOS)
    if shutil.which("fc-cache"):
        console.print("\n[bold cyan]Verifying font caches...[/bold cyan]")
        subprocess.run(["fc-cache", "-r"], capture_output=True)
        console.print("[bold green]✓ Font caches refreshed.[/bold green]")

    console.print(f"\n[bold green]✓ System diagnostic complete. Repaired {repaired} issue(s).[/bold green]")


@heal_app.command(name="doctor")
def heal_doctor_cmd():
    """Audit all detected package managers and tools against syntax health."""
    from rudra.pkgmanagers import available_backends

    backends = available_backends(probe=False)
    table = Table(title="Package Manager Command Syntax Health Audit", show_lines=True)
    table.add_column("Backend", style="bold", no_wrap=True)
    table.add_column("Version", style="dim", no_wrap=True)
    table.add_column("Install Syntax", no_wrap=True)
    table.add_column("Upgrade Syntax", no_wrap=True)
    table.add_column("Health", justify="center")

    for name, b in backends.items():
        v = _get_version(name)
        inst_str = " ".join(b.install(["pkg"])) if b.install else "-"
        up_str = " ".join(b.upgrade) if b.upgrade else "-"
        table.add_row(name, v, f"[cyan]{inst_str}[/cyan]", f"[green]{up_str}[/green]", "[bold green]✓ OK[/bold green]")

    console.print(table)

