"""Setup section: Nerd Fonts — download and install to ~/.local/share/fonts."""

from rudra.setup._app import console
from rudra.setup.helpers import (
    ask_multi, ask_section, info, ok, section_header, section_skip, warn,
)
from rudra.shell import have, run, capture

_NERD_FONTS_BASE = "https://github.com/ryanoasis/nerd-fonts/releases/latest/download"

_FONTS = {
    "JetBrainsMono":    "JetBrainsMono.tar.xz",
    "FiraCode":         "FiraCode.tar.xz",
    "Hack":             "Hack.tar.xz",
    "CascadiaCode":     "CascadiaCode.tar.xz",
    "Meslo":            "Meslo.tar.xz",
    "SourceCodePro":    "SourceCodePro.tar.xz",
    "UbuntuMono":       "UbuntuMono.tar.xz",
    "Inconsolata":      "Inconsolata.tar.xz",
}


def setup_fonts() -> None:
    section_header("Nerd Fonts", "Install patched fonts with icons for your terminal and editor.")

    if not ask_section("Nerd Fonts"):
        section_skip("Fonts")
        return

    if not have("curl") and not have("wget"):
        warn("Neither curl nor wget is installed — skipping font download.")
        return

    selected = ask_multi(
        "Which Nerd Fonts do you want to install?",
        list(_FONTS.keys()),
        defaults=[0, 1],  # JetBrainsMono + FiraCode
    )

    if not selected:
        section_skip("Fonts (nothing selected)")
        return

    fonts_dir = "$HOME/.local/share/fonts"
    run(f"mkdir -p {fonts_dir}", shell=True)

    dl_tool = "curl -fLo" if have("curl") else "wget -O"

    for font_name in selected:
        filename = _FONTS[font_name]
        url = f"{_NERD_FONTS_BASE}/{filename}"
        tmp = f"/tmp/{filename}"

        console.print(f"  [dim]Downloading {font_name}...[/dim]")
        run(f"{dl_tool} {tmp} {url}", shell=True, check=False)
        run(
            f"mkdir -p /tmp/nf_{font_name} && "
            f"tar -xf {tmp} -C /tmp/nf_{font_name} 2>/dev/null || unzip -q {tmp} -d /tmp/nf_{font_name} 2>/dev/null || true",
            shell=True, check=False,
        )
        run(
            f"find /tmp/nf_{font_name} -name '*.ttf' -o -name '*.otf' | "
            f"xargs -I{{}} cp {{}} {fonts_dir}/ 2>/dev/null || true",
            shell=True, check=False,
        )
        run(f"rm -rf /tmp/nf_{font_name} {tmp}", shell=True, check=False)
        ok(f"Installed: {font_name} Nerd Font")

    # Refresh font cache
    if have("fc-cache"):
        run(["fc-cache", "-fv"], "Refreshing font cache", check=False)
        ok("Font cache refreshed.")
    else:
        warn("fc-cache not found — you may need to refresh your font cache manually.")
