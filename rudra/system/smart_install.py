"""Smart install backend selection for `rudra system install`.

When no --with flag is provided, this module inspects the package name(s) and
picks the most appropriate backend instead of defaulting blindly to the system
package manager or prompting.

Resolution strategy (in order):
  1. Check if already installed on PATH — warn and skip
  2. Check if the name looks like a Flatpak app ID (reverse-DNS, e.g. org.gnome.Shotwell)
  3. If it's a well-known system/CLI tool name → go straight to system package manager
  4. Query npm registry (registry.npmjs.org) — if npm is available and name looks JS-like
  5. Query PyPI (pypi.org/pypi/<name>/json) — suggest pip or pipx
  6. Query crates.io (crates.io/api/v1/crates/<name>) — suggest cargo
  7. Fall through to the system package manager as the baseline guess

Each HTTP check has a short timeout so network failure never blocks the install.
"""

from __future__ import annotations

import json
import re
import shutil
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel

from rudra.pkgmanagers import Backend, system_and_aur
from rudra.shell import capture

console = Console()

_TIMEOUT = 4  # seconds per HTTP check

# GUI/desktop app keywords that suggest flatpak over pip/cargo
_GUI_KEYWORDS = {
    "studio", "player", "viewer", "editor", "designer", "browser",
    "manager", "monitor", "recorder", "capture", "launcher", "client",
    "suite", "app", "desktop", "gui", "gtk", "qt", "wx",
}

# Known system/util binaries that the PATH probe can pick up — never treat
# these as package manager backends even if the probe finds them.
_PROBE_BLACKLIST = {
    "install", "import", "java", "strip", "shred", "rmdir", "passwd",
    "usermod", "userdel", "groupmems", "delgroup", "deluser",
    "update-alternatives", "update-rc.d", "dpkg-reconfigure",
}

# Well-known system/CLI tool names that should always go to the system package
# manager, not npm/PyPI/crates — even if those registries have a package with
# the same name (e.g. npm has a 'git' package, PyPI has an 'express' package).
_SYSTEM_PACKAGE_NAMES = {
    "git", "curl", "wget", "vim", "nvim", "neovim", "tmux", "ssh", "rsync",
    "htop", "btop", "tree", "fzf", "jq", "bat", "fd", "exa", "lsd",
    "zsh", "fish", "bash", "make", "cmake", "gcc", "clang", "python",
    "python3", "ruby", "go", "rust", "node", "nodejs", "java", "perl",
    "ffmpeg", "imagemagick", "convert", "grep", "sed", "awk", "tar",
    "zip", "unzip", "gzip", "bzip2", "xz", "p7zip", "sqlite", "mysql",
    "postgresql", "postgres", "redis", "nginx", "apache", "docker",
    "podman", "kubectl", "helm", "terraform", "ansible", "vagrant",
    "neofetch", "screenfetch", "cmatrix", "sl", "cowsay", "fortune",
    "ripgrep", "rg", "ag", "ack", "silver-searcher", "openssh", "openssl",
    "gcc", "g++", "clang++", "gdb", "valgrind", "strace", "ltrace",
    "net-tools", "iproute2", "iptables", "ufw", "nmap", "tcpdump",
    "wireshark", "traceroute", "ping", "dig", "nslookup", "whois",
    "lsof", "strace", "perf", "sysstat", "iotop", "nethogs",
    "build-essential", "base-devel", "linux-headers",
    # Security-stack daemons/tools (`rudra security install`) — these are
    # system services, not language-registry packages, even when a
    # same-named unrelated package happens to exist on npm/PyPI/crates
    # (e.g. npm has an unrelated package literally named "fail2ban").
    "fail2ban", "firewalld", "apparmor", "apparmor-utils",
    "rkhunter", "chkrootkit", "clamav", "clamav-daemon", "clamav-update",
    "lynis", "flatpak",
}


@dataclass
class InstallSuggestion:
    backend: str                    # e.g. "pip", "cargo", "flatpak", "apt"
    confidence: str                 # "high" | "medium" | "low"
    reason: str                     # human-readable explanation
    install_name: str               # actual name to pass to the backend
    already_installed: bool = False # True if binary already found on PATH
    alt_registry_hits: list = None  # other registries that also have this pkg
    _other_suggestions: list = None # full InstallSuggestion objects when already installed


def _http_get(url: str) -> Optional[dict]:
    """GET url, return parsed JSON or None on any error."""
    req = urllib.request.Request(url, headers={"User-Agent": "rudra/0.1 (linux)"})
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
            return json.loads(resp.read().decode())
    except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError, OSError):
        return None


def _check_already_installed(name: str) -> Optional[InstallSuggestion]:
    """Return a suggestion flagged already_installed if the binary is on PATH."""
    path = shutil.which(name)
    if path:
        return InstallSuggestion(
            backend="system",
            confidence="high",
            reason=f"'{name}' is already installed at {path}",
            install_name=name,
            already_installed=True,
        )
    return None


def _check_system_repo(name: str, all_b: dict[str, Backend]) -> Optional[InstallSuggestion]:
    """Ask the actual detected system package manager whether `name` exists
    in its repos — e.g. `pacman -Ss fail2ban`, `apt search fail2ban`.

    This is the authoritative check: a hit here means the distro itself
    ships this package, which should always outrank a same-named but
    unrelated hit on npm/PyPI/crates (e.g. npm has an unrelated package
    literally called "fail2ban"; the real fail2ban is a system daemon).
    """
    system_backends = [b for b in all_b.values() if b.kind == "system" and b.search]
    for b in system_backends:
        code, out = capture(b.search(name), timeout=_TIMEOUT)
        if code != 0 or not out:
            continue
        # Exact token match only — "fail2ban" must not match
        # "fail2ban-firewalld" or similar, just because it's a substring.
        pattern = re.compile(rf"(?<![\w+-]){re.escape(name)}(?![\w+-])", re.IGNORECASE)
        if pattern.search(out):
            return InstallSuggestion(
                backend=b.name,
                confidence="high",
                reason=f"'{name}' is available in {b.name}'s repositories",
                install_name=name,
            )
    return None


def _check_npm(name: str) -> Optional[InstallSuggestion]:
    """Return a suggestion if `name` exists on the npm registry and npm is available."""
    if not shutil.which("npm"):
        return None
    data = _http_get(f"https://registry.npmjs.org/{name}/latest")
    if data is None or "name" not in data:
        return None
    pkg_name = data.get("name", name)
    return InstallSuggestion(
        backend="npm",
        confidence="high",
        reason=f"'{pkg_name}' exists on the npm registry",
        install_name=pkg_name,
    )


def _check_pypi(name: str) -> Optional[InstallSuggestion]:
    """Return a suggestion if `name` exists on PyPI."""
    data = _http_get(f"https://pypi.org/pypi/{name}/json")
    if data is None:
        return None

    info = data.get("info", {})
    summary = info.get("summary", "")
    project_name = info.get("name", name)
    classifiers = info.get("classifiers", [])

    is_cli = any(
        "Environment :: Console" in c or "script" in c.lower()
        for c in classifiers
    ) or any(kw in (summary or "").lower() for kw in ("cli", "command-line", "command line", "tool"))

    if is_cli and shutil.which("pipx"):
        return InstallSuggestion(
            backend="pipx",
            confidence="high",
            reason=f"'{project_name}' is a Python CLI tool on PyPI — pipx gives it an isolated environment",
            install_name=project_name,
        )

    return InstallSuggestion(
        backend="pip",
        confidence="high",
        reason=f"'{project_name}' exists on PyPI (Python package index)",
        install_name=project_name,
    )


def _check_crates(name: str) -> Optional[InstallSuggestion]:
    """Return a suggestion if `name` exists on crates.io."""
    if not shutil.which("cargo"):
        return None
    data = _http_get(f"https://crates.io/api/v1/crates/{name}")
    if data is None or "crate" not in data:
        return None
    crate_name = data["crate"].get("name", name)
    return InstallSuggestion(
        backend="cargo",
        confidence="high",
        reason=f"'{crate_name}' is a Rust crate on crates.io",
        install_name=crate_name,
    )


def _check_flatpak_heuristic(name: str) -> Optional[InstallSuggestion]:
    """Return a suggestion if the name looks like a Flatpak app ID."""
    if not shutil.which("flatpak"):
        return None
    parts = name.split(".")
    if len(parts) >= 3 and parts[0].lower() in (
        "org", "com", "net", "io", "app", "dev", "info", "de", "fr", "uk"
    ):
        return InstallSuggestion(
            backend="flatpak",
            confidence="high",
            reason=f"'{name}' looks like a Flatpak application ID (reverse-DNS format)",
            install_name=name,
        )
    name_lower = name.lower()
    if any(kw in name_lower for kw in _GUI_KEYWORDS):
        return InstallSuggestion(
            backend="flatpak",
            confidence="low",
            reason=f"'{name}' sounds like a desktop/GUI application — flatpak might be a good fit",
            install_name=name,
        )
    return None


def _rank_suggestions(suggestions: list[InstallSuggestion]) -> list[InstallSuggestion]:
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(suggestions, key=lambda s: order.get(s.confidence, 9))


def _clean_available_names(available_backend_names: list[str]) -> set[str]:
    """Strip probe-discovered junk binaries from available names."""
    return {n for n in available_backend_names if n not in _PROBE_BLACKLIST}


def suggest_backends(
    packages: list[str],
    available_backend_names: list[str],
    all_b: dict[str, Backend],
) -> dict[str, list[InstallSuggestion]]:
    """For each package name, return an ordered list of InstallSuggestions.

    Check order:
      already installed → flatpak heuristic → real system-repo search →
      well-known system name (fallback if the repo search itself failed,
      e.g. offline) → npm → PyPI → crates.io
    """
    results: dict[str, list[InstallSuggestion]] = {}
    clean_names = _clean_available_names(available_backend_names)

    for pkg in packages:
        suggestions: list[InstallSuggestion] = []

        # 0. Already installed? Note it but keep going to find other sources.
        already = _check_already_installed(pkg)

        # 1. System repo / AUR check
        system_hit = _check_system_repo(pkg, all_b)
        if system_hit:
            suggestions.append(system_hit)
        elif pkg.lower() in _SYSTEM_PACKAGE_NAMES:
            sysaur = system_and_aur(all_b)
            fallback_name = sysaur[0].name if sysaur else "pacman"
            suggestions.append(
                InstallSuggestion(
                    backend=fallback_name,
                    confidence="high",
                    reason=f"'{pkg}' is a standard system package",
                    install_name=pkg,
                )
            )

        # 2. Remote registry checks
        flatpak_s = _check_flatpak_heuristic(pkg)
        npm_s = _check_npm(pkg)
        pypi_s = _check_pypi(pkg)
        crates_s = _check_crates(pkg)

        if flatpak_s and flatpak_s.backend in clean_names:
            suggestions.append(flatpak_s)

        # 3. npm
        if npm_s and npm_s.backend in clean_names:
            suggestions.append(npm_s)

        # 4. PyPI
        if pypi_s and pypi_s.backend in clean_names:
            suggestions.append(pypi_s)

        # 5. crates.io
        if crates_s and crates_s.backend in clean_names:
            suggestions.append(crates_s)

        ranked = _rank_suggestions(suggestions)

        if already:
            already.alt_registry_hits = [s.backend for s in ranked]
            already._other_suggestions = ranked
            results[pkg] = [already]
        else:
            results[pkg] = ranked

    return results


def print_suggestion_panel(
    pkg: str,
    suggestions: list[InstallSuggestion],
    chosen: InstallSuggestion,
) -> None:
    if chosen.already_installed:
        return
    console.print(f"[bold cyan]==> Selected {chosen.backend} for '{pkg}':[/bold cyan] [dim]{chosen.reason}[/dim]")


def pick_backend_for_package(
    pkg: str,
    suggestions: list[InstallSuggestion],
    system_fallback_name: str,
) -> InstallSuggestion | None:
    """Return the chosen InstallSuggestion, or None if the user chose to skip."""
    if not suggestions:
        return InstallSuggestion(
            backend=system_fallback_name,
            confidence="low",
            reason=f"No specific registry match found — defaulting to {system_fallback_name}",
            install_name=pkg,
        )

    first = suggestions[0]

    # Already installed — show where it's installed, then offer other sources + skip
    if first.already_installed:
        others = first._other_suggestions or []
        console.print(f"\n[bold yellow]⚠ '{pkg}' is already installed[/bold yellow] [dim]({first.reason.split('at ')[-1]})[/dim]")

        if not others:
            raw = typer.prompt("Reinstall anyway? [y/n]", default="n").strip().lower()
            if raw in ("y", "yes"):
                return InstallSuggestion(
                    backend=system_fallback_name,
                    confidence="low",
                    reason=f"Reinstalling via {system_fallback_name}",
                    install_name=pkg,
                )
            return None

        console.print("[dim]Available sources to reinstall from:[/dim]")
        for i, s in enumerate(others, 1):
            CONF_COLORS = {"high": "green", "medium": "yellow", "low": "dim yellow"}
            c = CONF_COLORS.get(s.confidence, "white")
            console.print(f"  [cyan]{i}[/cyan]  [bold]{s.backend}[/bold]  [{c}]({s.confidence})[/{c}]  {s.reason}")
        console.print(f"  [cyan]n[/cyan]  skip")

        raw = typer.prompt("Select source, or skip [n]?", default="n").strip().lower()

        if raw in ("n", "no", "skip", ""):
            return None

        by_name = [s for s in others if s.backend == raw]
        if by_name:
            return by_name[0]

        try:
            idx = int(raw) - 1
            if 0 <= idx < len(others):
                return others[idx]
        except ValueError:
            pass

        console.print(f"[yellow]Unrecognised choice '{raw}', skipping.[/yellow]")
        return None

    # Single option — use it without prompting
    if len(suggestions) == 1:
        return suggestions[0]

    # Multiple options — prompt user to choose
    console.print(f"\n[bold cyan]Multiple sources found for '{pkg}':[/bold cyan]")
    CONF_COLORS = {"high": "green", "medium": "yellow", "low": "dim yellow"}
    for i, s in enumerate(suggestions, 1):
        c = CONF_COLORS.get(s.confidence, "white")
        console.print(f"  [cyan]{i}[/cyan]  [bold]{s.backend:8}[/bold] [{c}]({s.confidence})[/{c}]  {s.reason}")
    console.print(f"  [cyan]n[/cyan]  skip")
    console.print(f"[dim]Default: 1 ({suggestions[0].backend})[/dim]")

    raw = typer.prompt("Select source to install from [1]?", default="1").strip().lower()

    if raw in ("n", "no", "skip"):
        return None

    by_name = [s for s in suggestions if s.backend == raw]
    if by_name:
        return by_name[0]

    try:
        idx = int(raw) - 1
    except ValueError:
        console.print(f"[yellow]Unrecognised choice '{raw}', using default ({suggestions[0].backend}).[/yellow]")
        return suggestions[0]

    if 0 <= idx < len(suggestions):
        return suggestions[idx]

    console.print(f"[yellow]Index out of range, using default ({suggestions[0].backend}).[/yellow]")
    return suggestions[0]
