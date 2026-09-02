"""Setup section: core CLI tools and git config."""

from rudra.setup._app import console
from rudra.setup.helpers import (
    ask_multi, ask_section, ask_text, info, install_packages, ok,
    section_header, section_skip,
)
from rudra.shell import have

# Package name mapping per manager (some tools have different package names)
_TOOL_PACKAGES = {
    "ripgrep (rg — fast grep)":    {"pacman": "ripgrep",    "apt": "ripgrep",    "dnf": "ripgrep",    "default": "ripgrep"},
    "fd (fast find)":               {"pacman": "fd",         "apt": "fd-find",    "dnf": "fd-find",    "default": "fd-find"},
    "bat (better cat)":             {"pacman": "bat",        "apt": "bat",        "dnf": "bat",        "default": "bat"},
    "eza (better ls)":              {"pacman": "eza",        "apt": "eza",        "dnf": "eza",        "default": "eza"},
    "fzf (fuzzy finder)":           {"default": "fzf"},
    "htop (process viewer)":        {"default": "htop"},
    "btop (resource monitor)":      {"default": "btop"},
    "fastfetch (system info)":      {"default": "fastfetch"},
    "neofetch (system info)":       {"default": "neofetch"},
    "tmux (terminal multiplexer)":  {"default": "tmux"},
    "zoxide (smart cd)":            {"default": "zoxide"},
    "wget":                         {"default": "wget"},
    "curl":                         {"default": "curl"},
    "jq (JSON processor)":          {"default": "jq"},
    "tree (directory tree)":        {"default": "tree"},
    "unzip":                        {"default": "unzip"},
    "git":                          {"default": "git"},
    "stow (dotfile manager)":       {"default": "stow"},
}


def _pkg_name(tool_label: str, backend_name: str) -> str:
    table = _TOOL_PACKAGES.get(tool_label, {})
    return table.get(backend_name, table.get("default", tool_label.split()[0]))


def setup_core_tools() -> None:
    section_header("Core Tools", "Essential CLI utilities for day-to-day use.")

    if not ask_section("Core tools"):
        section_skip("Core tools")
        return

    tool_choices = list(_TOOL_PACKAGES.keys())
    default_indices = [
        i for i, t in enumerate(tool_choices)
        if any(k in t for k in ("ripgrep", "fd", "bat", "fzf", "htop", "curl", "git", "unzip", "wget"))
    ]

    selected_labels = ask_multi(
        "Which tools do you want to install?",
        tool_choices,
        defaults=default_indices,
    )

    if not selected_labels:
        section_skip("Core tools (nothing selected)")
        return

    from rudra.pkgmanagers import available_backends, system_and_aur
    backends = system_and_aur(available_backends())
    backend_name = backends[0].name if backends else "default"

    packages = [_pkg_name(label, backend_name) for label in selected_labels]
    # Deduplicate (some labels may resolve to the same package name)
    packages = list(dict.fromkeys(packages))

    install_packages(packages, "core tools")
    for label in selected_labels:
        ok(f"Installed: {label}")


def setup_git() -> None:
    section_header("Git Config", "Set your global git identity and common preferences.")

    if not ask_section("Git config"):
        section_skip("Git config")
        return

    name = ask_text("Your full name (for git commits)", default="")
    email = ask_text("Your email (for git commits)", default="")
    editor = ask_choice(
        "Default git editor?",
        ["nvim", "vim", "nano", "code --wait", "skip"],
        default=0,
    )
    default_branch = ask_text("Default branch name", default="main")

    from rudra.shell import run
    if name:
        run(["git", "config", "--global", "user.name", name], check=False)
        ok(f"git user.name = {name}")
    if email:
        run(["git", "config", "--global", "user.email", email], check=False)
        ok(f"git user.email = {email}")
    if editor != "skip":
        run(["git", "config", "--global", "core.editor", editor], check=False)
        ok(f"git core.editor = {editor}")
    if default_branch:
        run(["git", "config", "--global", "init.defaultBranch", default_branch], check=False)
        ok(f"git init.defaultBranch = {default_branch}")

    # Useful defaults
    run(["git", "config", "--global", "pull.rebase", "false"], check=False)
    run(["git", "config", "--global", "core.autocrlf", "input"], check=False)
    run(["git", "config", "--global", "color.ui", "auto"], check=False)
    ok("Common git defaults applied (pull.rebase=false, color.ui=auto).")
