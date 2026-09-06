"""Detection and command-mapping for package managers.

Architecture
────────────
Pass 1 — Known registry
  A declarative dict (_KNOWN) maps every manager we know about to a full
  BackendSpec. We iterate the dict, check `shutil.which` for each binary,
  and build a Backend for every match.

Pass 2 — Unknown / unrecognised probing
  Walk PATH for executables whose names look like package managers, build a
  minimal Backend for any not matched in Pass 1.

Kinds:  system | aur | universal | language
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


# ── Data model ────────────────────────────────────────────────────────────────

@dataclass
class Backend:
    name: str
    kind: str                                                        # system|aur|universal|language

    update: list[str] | None = None
    upgrade: list[str] | None = None
    install: Callable[[list[str]], list[str]] | None = None
    remove: Callable[[list[str]], list[str]] | None = None
    search: Callable[[str], list[str]] | None = None
    autoremove: list[str] | None = None
    check_updates: list[str] | None = None
    list_installed: list[str] | None = None
    info: Callable[[str], list[str]] | None = None
    owns: Callable[[str], list[str]] | None = None

    needs_sudo: bool = True
    notes: str = ""
    discovered: bool = False

    def supported_ops(self) -> list[str]:
        return [
            op for op in (
                "update", "upgrade", "install", "remove", "search",
                "autoremove", "check_updates", "list_installed", "info", "owns",
            )
            if getattr(self, op) is not None
        ]


import platform

# ── Helpers ───────────────────────────────────────────────────────────────────

def _have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def _sudo(*args: str) -> list[str]:
    # On Windows, or when already running as root on POSIX, avoid prefixing 'sudo'
    if platform.system() == "Windows":
        return list(args)
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return list(args)
    if not shutil.which("sudo"):
        return list(args)
    return ["sudo", *args]


# ── Known manager registry ────────────────────────────────────────────────────

def _mk_pacman() -> Backend:
    return Backend(
        name="pacman", kind="system",
        update=_sudo("pacman", "-Sy"),
        upgrade=_sudo("pacman", "-Syu"),
        install=lambda pkgs: _sudo("pacman", "-S", *pkgs),
        remove=lambda pkgs: _sudo("pacman", "-Rns", *pkgs),
        search=lambda term: ["pacman", "-Ss", term],
        autoremove=_sudo("pacman", "-Rns", "$(pacman -Qtdq)"),
        check_updates=["checkupdates"] if _have("checkupdates") else ["pacman", "-Qu"],
        list_installed=["pacman", "-Q"],
        info=lambda pkg: ["pacman", "-Qi", pkg],
        owns=lambda path: ["pacman", "-Qo", path],
        notes="Arch Linux",
    )


def _mk_apt() -> Backend:
    return Backend(
        name="apt", kind="system",
        update=_sudo("apt", "update"),
        upgrade=_sudo("apt", "upgrade", "-y"),
        install=lambda pkgs: _sudo("apt", "install", "-y", *pkgs),
        remove=lambda pkgs: _sudo("apt", "remove", "-y", *pkgs),
        search=lambda term: ["apt", "search", term],
        autoremove=_sudo("apt", "autoremove", "-y"),
        check_updates=["apt", "list", "--upgradable"],
        list_installed=["apt", "list", "--installed"],
        info=lambda pkg: ["apt", "show", pkg],
        owns=lambda path: ["dpkg", "-S", path],
        notes="Debian/Ubuntu",
    )


def _mk_apt_get() -> Backend:
    return Backend(
        name="apt-get", kind="system",
        update=_sudo("apt-get", "update"),
        upgrade=_sudo("apt-get", "upgrade", "-y"),
        install=lambda pkgs: _sudo("apt-get", "install", "-y", *pkgs),
        remove=lambda pkgs: _sudo("apt-get", "remove", "-y", *pkgs),
        search=None,
        autoremove=_sudo("apt-get", "autoremove", "-y"),
        check_updates=None,
        list_installed=["dpkg", "-l"] if _have("dpkg") else None,
        info=lambda pkg: ["apt-cache", "show", pkg] if _have("apt-cache") else None,
        owns=lambda path: ["dpkg", "-S", path] if _have("dpkg") else None,
        notes="Debian/Ubuntu (low-level)",
    )


def _mk_dnf() -> Backend:
    return Backend(
        name="dnf", kind="system",
        update=_sudo("dnf", "check-update"),
        upgrade=_sudo("dnf", "upgrade", "-y"),
        install=lambda pkgs: _sudo("dnf", "install", "-y", *pkgs),
        remove=lambda pkgs: _sudo("dnf", "remove", "-y", *pkgs),
        search=lambda term: ["dnf", "search", term],
        autoremove=_sudo("dnf", "autoremove", "-y"),
        check_updates=["dnf", "check-update"],
        list_installed=["dnf", "list", "installed"],
        info=lambda pkg: ["dnf", "info", pkg],
        owns=lambda path: ["rpm", "-qf", path],
        notes="Fedora/RHEL",
    )


def _mk_dnf5() -> Backend:
    """dnf5 is a clean rewrite of dnf — build it directly rather than mutating a dnf clone."""
    return Backend(
        name="dnf5", kind="system",
        update=_sudo("dnf5", "check-update"),
        upgrade=_sudo("dnf5", "upgrade", "-y"),
        install=lambda pkgs: _sudo("dnf5", "install", "-y", *pkgs),
        remove=lambda pkgs: _sudo("dnf5", "remove", "-y", *pkgs),
        search=lambda term: ["dnf5", "search", term],
        autoremove=_sudo("dnf5", "autoremove", "-y"),
        check_updates=["dnf5", "check-update"],
        list_installed=["dnf5", "list", "installed"],
        info=lambda pkg: ["dnf5", "info", pkg],
        owns=lambda path: ["rpm", "-qf", path],
        notes="Fedora 41+ / RHEL 10+",
    )


def _mk_yum() -> Backend:
    return Backend(
        name="yum", kind="system",
        update=_sudo("yum", "check-update"),
        upgrade=_sudo("yum", "update", "-y"),
        install=lambda pkgs: _sudo("yum", "install", "-y", *pkgs),
        remove=lambda pkgs: _sudo("yum", "remove", "-y", *pkgs),
        search=lambda term: ["yum", "search", term],
        autoremove=_sudo("yum", "autoremove", "-y"),
        check_updates=["yum", "check-update"],
        list_installed=["rpm", "-qa"] if _have("rpm") else None,
        info=lambda pkg: ["yum", "info", pkg],
        owns=lambda path: ["rpm", "-qf", path] if _have("rpm") else None,
        notes="CentOS/RHEL (legacy)",
    )


def _mk_zypper() -> Backend:
    return Backend(
        name="zypper", kind="system",
        update=_sudo("zypper", "refresh"),
        upgrade=_sudo("zypper", "update", "-y"),
        install=lambda pkgs: _sudo("zypper", "install", "-y", *pkgs),
        remove=lambda pkgs: _sudo("zypper", "remove", "-y", *pkgs),
        search=lambda term: ["zypper", "search", term],
        autoremove=None,
        check_updates=["zypper", "list-updates"],
        list_installed=["zypper", "packages", "--installed-only"],
        info=lambda pkg: ["zypper", "info", pkg],
        owns=lambda path: ["rpm", "-qf", path] if _have("rpm") else None,
        notes="openSUSE",
    )


def _mk_apk() -> Backend:
    return Backend(
        name="apk", kind="system",
        update=_sudo("apk", "update"),
        upgrade=_sudo("apk", "upgrade"),
        install=lambda pkgs: _sudo("apk", "add", *pkgs),
        remove=lambda pkgs: _sudo("apk", "del", *pkgs),
        search=lambda term: ["apk", "search", term],
        autoremove=_sudo("apk", "autoremove"),
        check_updates=["apk", "version", "-l", "<"],
        list_installed=["apk", "info"],
        info=lambda pkg: ["apk", "info", "-a", pkg],
        owns=lambda path: ["apk", "info", "--who-owns", path],
        notes="Alpine Linux",
    )


def _mk_xbps() -> Backend:
    return Backend(
        name="xbps", kind="system",
        update=_sudo("xbps-install", "-S"),
        upgrade=_sudo("xbps-install", "-Su"),
        install=lambda pkgs: _sudo("xbps-install", "-S", *pkgs),
        remove=lambda pkgs: _sudo("xbps-remove", "-R", *pkgs),
        search=lambda term: ["xbps-query", "-Rs", term],
        autoremove=_sudo("xbps-remove", "-o"),
        check_updates=["xbps-install", "-nuv"],
        list_installed=["xbps-query", "-l"],
        info=lambda pkg: ["xbps-query", "-RS", pkg],
        owns=lambda path: ["xbps-query", "-o", path],
        notes="Void Linux",
    )


def _mk_brew() -> Backend:
    return Backend(
        name="brew", kind="system",
        update=["brew", "update"],
        upgrade=["brew", "upgrade"],
        install=lambda pkgs: ["brew", "install", *pkgs],
        remove=lambda pkgs: ["brew", "uninstall", *pkgs],
        search=lambda term: ["brew", "search", term],
        autoremove=["brew", "autoremove"],
        check_updates=["brew", "outdated"],
        list_installed=["brew", "list"],
        info=lambda pkg: ["brew", "info", pkg],
        owns=lambda path: ["brew", "--prefix", path],
        needs_sudo=False,
        notes="Homebrew",
    )


def _mk_emerge() -> Backend:
    return Backend(
        name="emerge", kind="system",
        update=_sudo("emerge", "--sync"),
        upgrade=_sudo("emerge", "-uDU", "@world"),
        install=lambda pkgs: _sudo("emerge", *pkgs),
        remove=lambda pkgs: _sudo("emerge", "--depclean", *pkgs),
        search=lambda term: ["emerge", "--search", term],
        autoremove=_sudo("emerge", "--depclean"),
        check_updates=["emerge", "-puDU", "@world"],
        list_installed=["qlist", "-Iv"] if _have("qlist") else ["equery", "list", "*"],
        info=lambda pkg: ["emerge", "-s", pkg],
        owns=lambda path: ["equery", "belongs", path] if _have("equery") else None,
        notes="Gentoo",
    )


def _mk_pkg() -> Backend:
    return Backend(
        name="pkg", kind="system",
        update=_sudo("pkg", "update"),
        upgrade=_sudo("pkg", "upgrade", "-y"),
        install=lambda pkgs: _sudo("pkg", "install", "-y", *pkgs),
        remove=lambda pkgs: _sudo("pkg", "delete", "-y", *pkgs),
        search=lambda term: ["pkg", "search", term],
        autoremove=_sudo("pkg", "autoremove", "-y"),
        check_updates=["pkg", "upgrade", "--dry-run"],
        list_installed=["pkg", "info"],
        info=lambda pkg: ["pkg", "info", pkg],
        owns=lambda path: ["pkg", "which", path],
        notes="FreeBSD",
    )


def _mk_pkgin() -> Backend:
    return Backend(
        name="pkgin", kind="system",
        update=_sudo("pkgin", "update"),
        upgrade=_sudo("pkgin", "full-upgrade"),
        install=lambda pkgs: _sudo("pkgin", "install", *pkgs),
        remove=lambda pkgs: _sudo("pkgin", "remove", *pkgs),
        search=lambda term: ["pkgin", "search", term],
        autoremove=_sudo("pkgin", "autoremove"),
        check_updates=["pkgin", "list-available-updates"],
        list_installed=["pkgin", "list"],
        info=lambda pkg: ["pkgin", "show", pkg],
        owns=None,
        notes="NetBSD/pkgsrc",
    )


def _mk_opkg() -> Backend:
    return Backend(
        name="opkg", kind="system",
        update=["opkg", "update"],
        upgrade=["opkg", "upgrade"],
        install=lambda pkgs: ["opkg", "install", *pkgs],
        remove=lambda pkgs: ["opkg", "remove", *pkgs],
        search=lambda term: ["opkg", "find", term],
        autoremove=None,
        check_updates=["opkg", "list-upgradable"],
        list_installed=["opkg", "list-installed"],
        info=lambda pkg: ["opkg", "info", pkg],
        owns=lambda path: ["opkg", "search", path],
        needs_sudo=False,
        notes="OpenWrt/embedded",
    )


def _mk_guix() -> Backend:
    return Backend(
        name="guix", kind="system",
        update=["guix", "pull"],
        upgrade=["guix", "upgrade"],
        install=lambda pkgs: ["guix", "install", *pkgs],
        remove=lambda pkgs: ["guix", "remove", *pkgs],
        search=lambda term: ["guix", "search", term],
        autoremove=["guix", "gc"],
        check_updates=["guix", "refresh"],
        list_installed=["guix", "package", "-l"],
        info=lambda pkg: ["guix", "show", pkg],
        owns=lambda path: ["guix", "gc", "--list-roots"],
        needs_sudo=False,
        notes="GNU Guix",
    )


def _mk_nix() -> Backend:
    return Backend(
        name="nix", kind="universal",
        update=["nix-channel", "--update"],
        upgrade=["nix-env", "--upgrade"],
        install=lambda pkgs: ["nix-env", "-iA", *pkgs],
        remove=lambda pkgs: ["nix-env", "--uninstall", *pkgs],
        search=lambda term: ["nix-env", "-qaP", term],
        autoremove=["nix-collect-garbage", "-d"],
        check_updates=None,
        list_installed=["nix-env", "-q"],
        info=lambda pkg: ["nix-env", "-qaA", "--description", pkg],
        needs_sudo=False,
        notes="Nix",
    )


def _mk_flatpak() -> Backend:
    return Backend(
        name="flatpak", kind="universal",
        update=["flatpak", "update", "--appstream"],
        upgrade=["flatpak", "update", "-y"],
        install=lambda pkgs: ["flatpak", "install", "-y", *pkgs],
        remove=lambda pkgs: ["flatpak", "uninstall", "-y", "--delete-data", *pkgs],
        search=lambda term: ["flatpak", "search", term],
        autoremove=["flatpak", "uninstall", "--unused", "-y"],
        check_updates=["flatpak", "remote-ls", "--updates"],
        list_installed=["flatpak", "list", "--app"],
        info=lambda pkg: ["flatpak", "info", pkg],
        needs_sudo=False,
        notes="Flatpak",
    )


def _mk_snap() -> Backend:
    return Backend(
        name="snap", kind="universal",
        update=None,
        upgrade=_sudo("snap", "refresh"),
        install=lambda pkgs: _sudo("snap", "install", *pkgs),
        remove=lambda pkgs: _sudo("snap", "remove", *pkgs),
        search=lambda term: ["snap", "find", term],
        autoremove=None,
        check_updates=["snap", "refresh", "--list"],
        list_installed=["snap", "list"],
        info=lambda pkg: ["snap", "info", pkg],
        notes="Snap",
    )


def _mk_pip(pip: str) -> Backend:
    return Backend(
        name="pip", kind="language",
        update=None,
        upgrade=None,
        install=lambda pkgs, p=pip: [p, "install", "--user", *pkgs],
        remove=lambda pkgs, p=pip: [p, "uninstall", "-y", *pkgs],
        search=None,
        autoremove=None,
        check_updates=[pip, "list", "--outdated"],
        list_installed=[pip, "list"],
        info=lambda pkg, p=pip: [p, "show", pkg],
        needs_sudo=False,
        notes="Python (--user)",
    )


def _mk_pipx() -> Backend:
    return Backend(
        name="pipx", kind="language",
        update=None,
        upgrade=["pipx", "upgrade-all"],
        install=lambda pkgs: ["pipx", "install", *pkgs],
        remove=lambda pkgs: ["pipx", "uninstall", *pkgs],
        search=None,
        autoremove=["pipx", "uninstall-all"],
        check_updates=["pipx", "list"],
        list_installed=["pipx", "list"],
        info=lambda pkg: ["pipx", "runpip", pkg, "show", pkg],
        needs_sudo=False,
        notes="Python apps (isolated)",
    )


def _mk_cargo() -> Backend:
    has_update = _have("cargo-install-update")
    return Backend(
        name="cargo", kind="language",
        update=None,
        upgrade=["cargo", "install-update", "-a"] if has_update else None,
        install=lambda pkgs: ["cargo", "install", *pkgs],
        remove=lambda pkgs: ["cargo", "uninstall", *pkgs],
        search=lambda term: ["cargo", "search", term],
        autoremove=None,
        check_updates=["cargo", "install-update", "-l"] if has_update else None,
        list_installed=["cargo", "install", "--list"],
        info=lambda pkg: ["cargo", "search", pkg],
        needs_sudo=False,
        notes="Rust crates (global)",
    )


def _mk_gem() -> Backend:
    return Backend(
        name="gem", kind="language",
        update=["gem", "update", "--system"],
        upgrade=["gem", "update"],
        install=lambda pkgs: ["gem", "install", *pkgs],
        remove=lambda pkgs: ["gem", "uninstall", *pkgs],
        search=lambda term: ["gem", "search", term],
        autoremove=["gem", "cleanup"],
        check_updates=["gem", "outdated"],
        list_installed=["gem", "list"],
        info=lambda pkg: ["gem", "info", pkg],
        needs_sudo=False,
        notes="Ruby gems",
    )


def _mk_npm() -> Backend:
    return Backend(
        name="npm", kind="language",
        update=None,
        upgrade=["npm", "update", "-g"],
        install=lambda pkgs: ["npm", "install", "-g", *pkgs],
        remove=lambda pkgs: ["npm", "uninstall", "-g", *pkgs],
        search=lambda term: ["npm", "search", term],
        autoremove=None,
        check_updates=["npm", "outdated", "-g"],
        list_installed=["npm", "list", "-g", "--depth=0"],
        info=lambda pkg: ["npm", "info", pkg],
        needs_sudo=False,
        notes="Node.js (global)",
    )


def _mk_yay(helper: str) -> Backend:
    return Backend(
        name=helper, kind="aur",
        update=[helper, "-Sy"],
        upgrade=[helper, "-Syu"],
        install=lambda pkgs, h=helper: [h, "-S", *pkgs],
        remove=lambda pkgs, h=helper: [h, "-Rns", *pkgs],
        search=lambda term, h=helper: [h, "-Ss", term],
        autoremove=None,
        check_updates=[helper, "-Qu"],
        list_installed=[helper, "-Q"],
        info=lambda pkg, h=helper: [h, "-Qi", pkg],
        owns=lambda path: ["pacman", "-Qo", path],
        needs_sudo=False,
        notes="AUR + official repos",
    )


_WINGET_COMMON_IDS: dict[str, str] = {
    "git": "Git.Git",
    "curl": "cURL.cURL",
    "wget": "JernejSimoncic.Wget",
    "vim": "vim.vim",
    "nvim": "Neovim.Neovim",
    "neovim": "Neovim.Neovim",
    "vscode": "Microsoft.VisualStudioCode",
    "code": "Microsoft.VisualStudioCode",
    "python": "Python.Python.3.12",
    "python3": "Python.Python.3.12",
    "node": "OpenJS.NodeJS",
    "nodejs": "OpenJS.NodeJS",
    "rust": "Rustlang.Rustup",
    "rustup": "Rustlang.Rustup",
    "go": "GoLang.Go",
    "golang": "GoLang.Go",
    "docker": "Docker.DockerDesktop",
    "7zip": "7zip.7zip",
    "jq": "jqlang.jq",
    "ripgrep": "BurntSushi.ripgrep.MSVC",
    "fd": "sharkdp.fd",
    "bat": "sharkdp.bat",
    "fzf": "junegunn.fzf",
}


def _winget_install(pkgs: list[str]) -> list[str]:
    cmd = [
        "winget", "install",
        "--accept-source-agreements",
        "--accept-package-agreements",
    ]
    if len(pkgs) == 1:
        p = pkgs[0]
        mapped = _WINGET_COMMON_IDS.get(p.lower(), p)
        if "." in mapped:
            return [*cmd, "-e", "--id", mapped]
        return [*cmd, mapped]
    return [*cmd, *pkgs]


def _mk_winget() -> Backend:
    return Backend(
        name="winget", kind="system",
        update=["winget", "source", "update"],
        upgrade=["winget", "upgrade", "--all", "--include-unknown", "--accept-source-agreements", "--accept-package-agreements"],
        install=_winget_install,
        remove=lambda pkgs: ["winget", "uninstall", *pkgs],
        search=lambda term: ["winget", "search", term, "--accept-source-agreements"],
        autoremove=None,
        check_updates=["winget", "upgrade", "--accept-source-agreements"],
        list_installed=["winget", "list"],
        info=lambda pkg: ["winget", "show", pkg, "--accept-source-agreements"],
        needs_sudo=False,
        notes="Windows Package Manager",
    )


def _mk_choco() -> Backend:
    return Backend(
        name="choco", kind="system",
        update=None,
        upgrade=["choco", "upgrade", "all", "-y"],
        install=lambda pkgs: ["choco", "install", "-y", *pkgs],
        remove=lambda pkgs: ["choco", "uninstall", "-y", *pkgs],
        search=lambda term: ["choco", "search", term],
        autoremove=None,
        check_updates=["choco", "outdated"],
        list_installed=["choco", "list", "--local-only"],
        info=lambda pkg: ["choco", "info", pkg],
        needs_sudo=False,
        notes="Chocolatey (Windows)",
    )


def _mk_scoop() -> Backend:
    return Backend(
        name="scoop", kind="system",
        update=["scoop", "update"],
        upgrade=["scoop", "update", "*"],
        install=lambda pkgs: ["scoop", "install", *pkgs],
        remove=lambda pkgs: ["scoop", "uninstall", *pkgs],
        search=lambda term: ["scoop", "search", term],
        autoremove=["scoop", "cleanup", "*"],
        check_updates=["scoop", "status"],
        list_installed=["scoop", "list"],
        info=lambda pkg: ["scoop", "info", pkg],
        needs_sudo=False,
        notes="Scoop (Windows)",
    )


def _mk_port() -> Backend:
    return Backend(
        name="port", kind="system",
        update=_sudo("port", "selfupdate"),
        upgrade=_sudo("port", "upgrade", "outdated"),
        install=lambda pkgs: _sudo("port", "install", *pkgs),
        remove=lambda pkgs: _sudo("port", "uninstall", *pkgs),
        search=lambda term: ["port", "search", term],
        autoremove=_sudo("port", "uninstall", "leaves"),
        check_updates=["port", "outdated"],
        list_installed=["port", "installed"],
        info=lambda pkg: ["port", "info", pkg],
        needs_sudo=True,
        notes="MacPorts (macOS)",
    )


def _mk_uv() -> Backend:
    return Backend(
        name="uv", kind="language",
        update=None,
        upgrade=["uv", "tool", "upgrade", "--all"],
        install=lambda pkgs: ["uv", "pip", "install", *pkgs],
        remove=lambda pkgs: ["uv", "pip", "uninstall", *pkgs],
        search=None,
        autoremove=None,
        check_updates=None,
        list_installed=["uv", "pip", "list"],
        info=None,
        needs_sudo=False,
        notes="uv Python Toolchain",
    )


def _mk_pnpm() -> Backend:
    return Backend(
        name="pnpm", kind="language",
        update=None,
        upgrade=["pnpm", "update", "-g"],
        install=lambda pkgs: ["pnpm", "add", "-g", *pkgs],
        remove=lambda pkgs: ["pnpm", "remove", "-g", *pkgs],
        search=lambda term: ["pnpm", "search", term],
        autoremove=None,
        check_updates=["pnpm", "outdated", "-g"],
        list_installed=["pnpm", "list", "-g"],
        info=None,
        needs_sudo=False,
        notes="pnpm (Node.js)",
    )


def _mk_yarn() -> Backend:
    return Backend(
        name="yarn", kind="language",
        update=None,
        upgrade=["yarn", "global", "upgrade"],
        install=lambda pkgs: ["yarn", "global", "add", *pkgs],
        remove=lambda pkgs: ["yarn", "global", "remove", *pkgs],
        search=None,
        autoremove=None,
        check_updates=["yarn", "outdated"],
        list_installed=["yarn", "global", "list"],
        info=lambda pkg: ["yarn", "info", pkg],
        needs_sudo=False,
        notes="Yarn (Node.js)",
    )


def _mk_bun() -> Backend:
    return Backend(
        name="bun", kind="language",
        update=["bun", "upgrade"],
        upgrade=["bun", "update", "-g"],
        install=lambda pkgs: ["bun", "add", "-g", *pkgs],
        remove=lambda pkgs: ["bun", "remove", "-g", *pkgs],
        search=None,
        autoremove=None,
        check_updates=None,
        list_installed=["bun", "pm", "ls", "-g"],
        info=None,
        needs_sudo=False,
        notes="Bun (JavaScript)",
    )


# Map: binary name → factory function
_KNOWN: dict[str, Callable[[], Backend]] = {
    # system (Linux)
    "pacman":       _mk_pacman,
    "apt":          _mk_apt,
    "apt-get":      _mk_apt_get,
    "dnf":          _mk_dnf,
    "dnf5":         _mk_dnf5,
    "yum":          _mk_yum,
    "zypper":       _mk_zypper,
    "apk":          _mk_apk,
    "xbps-install": _mk_xbps,
    "emerge":       _mk_emerge,
    "pkg":          _mk_pkg,
    "pkgin":        _mk_pkgin,
    "opkg":         _mk_opkg,
    "guix":         _mk_guix,
    # system (macOS)
    "brew":         _mk_brew,
    "port":         _mk_port,
    # system (Windows)
    "winget":       _mk_winget,
    "choco":        _mk_choco,
    "scoop":        _mk_scoop,
    # aur helpers
    "yay":          lambda: _mk_yay("yay"),
    "paru":         lambda: _mk_yay("paru"),
    # universal
    "nix-env":      _mk_nix,
    "flatpak":      _mk_flatpak,
    "snap":         _mk_snap,
    # language
    "pip3":         lambda: _mk_pip("pip3"),
    "pip":          lambda: _mk_pip("pip"),
    "pipx":         _mk_pipx,
    "uv":           _mk_uv,
    "cargo":        _mk_cargo,
    "gem":          _mk_gem,
    "npm":          _mk_npm,
    "pnpm":         _mk_pnpm,
    "yarn":         _mk_yarn,
    "bun":          _mk_bun,
}


# ── Pass 2: unknown binary discovery ─────────────────────────────────────────

_NAME_PATTERNS = re.compile(
    r"(pkg|pkgmgr|pkgtool|package|install|manager|apk|rpm|dpkg|opkg|ipkg|"
    r"portage|port|ports|brew|guix|nix|entropy|equo|slackpkg|slapt-get|"
    r"tazpkg|xbps|cave|paludis|pkcon|packagekit|eopkg|pisi|swupd|microdnf|"
    r"micro_pkg|pkg_add|pkg_delete|pkg_info|pkgutil|pkgng|pkgman|yast|"
    r"smart|urpmi|apt|yum|dnf|zypper|pacman|yay|paru|trizen|pikaur|"
    r"aura|bauerbill|pamac|octopi)",
    re.IGNORECASE,
)

_VOCAB_KEYWORDS = re.compile(
    r"\b(install|uninstall|remove|upgrade|update|search|package|repository|"
    r"repo|dependencies|dependency|orphan|autoremove|purge)\b",
    re.IGNORECASE,
)


def _looks_like_pkgmgr_by_name(binary: str) -> bool:
    return bool(_NAME_PATTERNS.search(binary))


def _looks_like_pkgmgr_by_help(binary_path: str) -> bool:
    try:
        result = subprocess.run(
            [binary_path, "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=2,
        )
        output = ((result.stdout or "") + (result.stderr or ""))[:2000]
        return len(_VOCAB_KEYWORDS.findall(output)) >= 3
    except Exception:
        return False


def _probe_path(already_known: set[str]) -> list[Backend]:
    found: list[Backend] = []
    seen_names: set[str] = set(already_known)

    for dir_str in os.environ.get("PATH", "").split(os.pathsep):
        d = Path(dir_str)
        if not d.is_dir():
            continue
        try:
            entries = list(d.iterdir())
        except PermissionError:
            continue

        for entry in entries:
            name = entry.name
            if name in seen_names or not entry.is_file() or not os.access(entry, os.X_OK):
                continue
            if _looks_like_pkgmgr_by_name(name):
                seen_names.add(name)
                found.append(_minimal_backend(name, str(entry)))
            elif len(name) > 3 and not name.startswith("."):
                if _looks_like_pkgmgr_by_help(str(entry)):
                    seen_names.add(name)
                    found.append(_minimal_backend(name, str(entry)))

    return found


def _minimal_backend(name: str, binary_path: str) -> Backend:
    b = name
    return Backend(
        name=name,
        kind="system",
        update=[b, "update"] if not name.endswith("-install") else None,
        upgrade=[b, "upgrade"] if not name.endswith("-install") else None,
        install=lambda pkgs, _b=b: [_b, "install", *pkgs],
        remove=lambda pkgs, _b=b: [_b, "remove", *pkgs],
        search=lambda term, _b=b: [_b, "search", term],
        autoremove=None,
        check_updates=None,
        list_installed=[b, "list"] if not name.endswith("-install") else None,
        info=lambda pkg, _b=b: [_b, "info", pkg],
        owns=None,
        needs_sudo=True,
        notes="[discovered]",
        discovered=True,
    )


# ── Main entry point ──────────────────────────────────────────────────────────

def available_backends(probe: bool = True) -> dict[str, Backend]:
    """Detect all package managers on this system."""
    backends: dict[str, Backend] = {}

    seen_pip = False
    for binary, factory in _KNOWN.items():
        if not shutil.which(binary):
            continue
        if binary == "pip" and seen_pip:
            continue
        if binary in ("pip3", "pip"):
            seen_pip = True

        backend = factory()
        backends[backend.name] = backend

    # AUR helpers supersede pacman
    if any(b.kind == "aur" for b in backends.values()) and "pacman" in backends:
        del backends["pacman"]

    # apt supersedes apt-get
    if "apt" in backends and "apt-get" in backends:
        del backends["apt-get"]

    # dnf5 supersedes dnf
    if "dnf5" in backends and "dnf" in backends:
        del backends["dnf"]

    if probe:
        already = set(backends.keys()) | set(_KNOWN.keys())
        for b in _probe_path(already):
            if b.name not in backends:
                backends[b.name] = b

    return backends


# ── Convenience filters ───────────────────────────────────────────────────────

def system_and_aur(backends: dict[str, Backend]) -> list[Backend]:
    return [b for b in backends.values() if b.kind in ("system", "aur")]

def universal_backends(backends: dict[str, Backend]) -> list[Backend]:
    return [b for b in backends.values() if b.kind == "universal"]

def language_backends(backends: dict[str, Backend]) -> list[Backend]:
    return [b for b in backends.values() if b.kind == "language"]

def all_backends(backends: dict[str, Backend]) -> list[Backend]:
    return list(backends.values())
