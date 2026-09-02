"""Setup section: editor — neovim, VSCode, neovim distributions."""

from rudra.setup._app import console
from rudra.setup.helpers import (
    ask_choice, ask_multi, ask_section, info, install_packages, ok,
    section_header, section_skip, warn,
)
from rudra.shell import have, run, capture


def setup_editor() -> None:
    section_header("Editor", "Install your editor(s) and optional neovim config distribution.")

    if not ask_section("Editor"):
        section_skip("Editor")
        return

    editors = ask_multi(
        "Which editor(s) do you want?",
        ["neovim", "VSCode", "vim", "emacs", "helix"],
        defaults=[0],
    )

    if not editors:
        section_skip("Editor (nothing selected)")
        return

    pkg_map = {
        "neovim": "neovim",
        "VSCode": "code",
        "vim": "vim",
        "emacs": "emacs",
        "helix": "helix",
    }

    for editor in editors:
        pkg = pkg_map[editor]
        if have(pkg) or have(editor.lower()):
            ok(f"{editor} already installed.")
        else:
            install_packages([pkg], editor)
            ok(f"{editor} installed.")

    if "neovim" in editors:
        _setup_neovim_distro()


def _setup_neovim_distro() -> None:
    if not ask_section("Neovim config distribution (LazyVim / AstroNvim / NvChad / skip)"):
        return

    distro = ask_choice(
        "Which neovim distribution do you want?",
        ["LazyVim", "AstroNvim", "NvChad", "kickstart.nvim (minimal starter)", "skip (manage config myself)"],
        default=0,
    )

    if distro == "skip (manage config myself)":
        info("Skipping neovim distribution.")
        return

    nvim_config = "$HOME/.config/nvim"
    backup_cmd = f"mv {nvim_config} {nvim_config}.bak.$(date +%s) 2>/dev/null || true"

    repos = {
        "LazyVim": "https://github.com/LazyVim/starter",
        "AstroNvim": "https://github.com/AstroNvim/template",
        "NvChad": "https://github.com/NvChad/starter",
        "kickstart.nvim (minimal starter)": "https://github.com/nvim-lua/kickstart.nvim",
    }
    repo = repos[distro]

    console.print(f"  [dim]Backing up existing ~/.config/nvim if present...[/dim]")
    run(backup_cmd, shell=True, check=False)

    run(
        f"git clone --depth 1 {repo} {nvim_config}",
        f"Cloning {distro}",
        shell=True,
        check=False,
    )

    if distro == "kickstart.nvim (minimal starter)":
        # kickstart clones as a file, not a dir
        run(
            f"mkdir -p {nvim_config} && "
            f"cp {nvim_config}/init.lua {nvim_config}/init.lua.orig 2>/dev/null || true",
            shell=True,
            check=False,
        )

    ok(f"{distro} installed to ~/.config/nvim.")
    console.print(f"  [dim]Run 'nvim' to finish plugin installation on first launch.[/dim]")
