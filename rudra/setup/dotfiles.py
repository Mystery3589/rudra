"""Setup section: dotfiles — clone from GitHub URL, detect and run installer."""

from pathlib import Path

from rudra.setup._app import console
from rudra.setup.helpers import (
    ask_choice, ask_section, ask_text, info, ok, section_header,
    section_skip, warn,
)
from rudra.shell import have, run, capture

DEFAULT_DOTFILES_URL = "https://github.com/mylinuxforwork/dotfiles.git"
DEFAULT_DOTFILES_DIR = "~/.dotfiles"

# Known installer scripts to look for after cloning, in priority order
_INSTALL_CANDIDATES = [
    "install.sh",
    "setup.sh",
    "bootstrap.sh",
    "install",
    "setup",
    "Makefile",   # checked separately via 'make install'
]


def setup_dotfiles() -> None:
    section_header(
        "Dotfiles",
        "Clone your dotfiles from GitHub and run their installer.\n"
        f"  Default: ML4W Hyprland dotfiles ({DEFAULT_DOTFILES_URL})",
    )

    if not ask_section("Dotfiles"):
        section_skip("Dotfiles")
        return

    if not have("git"):
        warn("git is not installed — cannot clone dotfiles. Install git first (Core Tools section).")
        return

    url = ask_text(
        "Dotfiles repository URL",
        default=DEFAULT_DOTFILES_URL,
    )

    dest_raw = ask_text(
        "Clone destination directory",
        default=DEFAULT_DOTFILES_DIR,
    )
    dest = Path(dest_raw.replace("~", str(Path.home()))).expanduser()

    # ── Clone ────────────────────────────────────────────────────────────────
    if dest.exists() and any(dest.iterdir()):
        action = ask_choice(
            f"{dest} already exists and is not empty. What do you want to do?",
            [
                "Pull latest changes (git pull)",
                "Delete and re-clone",
                "Skip cloning (just run the installer if present)",
            ],
            default=0,
        )

        if action == "Pull latest changes (git pull)":
            run(["git", "-C", str(dest), "pull"], "Pulling latest dotfiles", check=False)
            ok("Dotfiles updated.")
        elif action == "Delete and re-clone":
            run(["rm", "-rf", str(dest)], f"Removing {dest}")
            _clone(url, dest)
        else:
            info("Skipping clone, will look for installer.")
    else:
        _clone(url, dest)

    # ── Stow option ──────────────────────────────────────────────────────────
    import typer
    if have("stow") and typer.confirm(
        "  Run 'stow .' to symlink dotfiles into your home directory?", default=False
    ):
        run(["stow", ".", "--dir", str(dest), "--target", str(Path.home())],
            "Stowing dotfiles", check=False)
        ok("dotfiles stowed into ~/")

    # ── Find and run installer ───────────────────────────────────────────────
    installer = _find_installer(dest)

    if installer is None:
        info("No installer script found in the cloned repo.")
        info(f"Dotfiles are at: {dest}")
        info("Apply them manually or add '--target ~' stow flags as needed.")
        return

    if installer.name == "Makefile":
        console.print(f"  Found: [cyan]Makefile[/cyan] in {dest}")
        if typer.confirm("  Run 'make install'?", default=True):
            run(["make", "install"], "Running make install", check=False)
            ok("Installer finished.")
        return

    console.print(f"  Found installer: [cyan]{installer.name}[/cyan]")
    if typer.confirm(f"  Run {installer.name}?", default=True):
        # Make sure it's executable
        run(["chmod", "+x", str(installer)], check=False)
        run([str(installer)], f"Running {installer.name}", check=False)
        ok("Installer finished.")
    else:
        info(f"Skipped running installer. Run it manually: {installer}")


# ── helpers ───────────────────────────────────────────────────────────────────

def _clone(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run(
        ["git", "clone", "--depth", "1", url, str(dest)],
        f"Cloning dotfiles from {url}",
        check=False,
    )
    if dest.exists():
        ok(f"Cloned to {dest}")
    else:
        warn(f"Clone may have failed — {dest} does not exist. Check the URL and your internet connection.")


def _find_installer(dest: Path) -> Path | None:
    """Return the first recognized installer script found in dest, or None."""
    if not dest.is_dir():
        return None
    for name in _INSTALL_CANDIDATES:
        candidate = dest / name
        if candidate.exists():
            return candidate
    return None
