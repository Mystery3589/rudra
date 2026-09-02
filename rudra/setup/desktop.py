"""Setup section: desktop / window manager — Hyprland, GNOME, KDE, or skip."""

from rudra.setup._app import console
from rudra.setup.helpers import (
    ask_choice, ask_multi, ask_section, info, install_packages, ok,
    section_header, section_skip,
)
from rudra.shell import run


def setup_desktop() -> None:
    section_header("Desktop / Window Manager", "Set up your desktop environment or WM. Skip if server/headless.")

    if not ask_section("Desktop / WM setup"):
        section_skip("Desktop / WM")
        return

    de = ask_choice(
        "Which desktop environment / WM?",
        [
            "Hyprland (tiling Wayland WM)",
            "GNOME tweaks (extensions, settings)",
            "KDE / Plasma tweaks",
            "i3 (X11 tiling WM)",
            "sway (Wayland i3-compatible)",
            "skip (headless / server)",
        ],
        default=0,
    )

    if de.startswith("skip"):
        section_skip("Desktop / WM")
        return

    {
        "Hyprland (tiling Wayland WM)":            _setup_hyprland,
        "GNOME tweaks (extensions, settings)":      _setup_gnome,
        "KDE / Plasma tweaks":                      _setup_kde,
        "i3 (X11 tiling WM)":                      _setup_i3,
        "sway (Wayland i3-compatible)":             _setup_sway,
    }[de]()


# ── Hyprland ─────────────────────────────────────────────────────────────────

def _setup_hyprland() -> None:
    console.print("  [bold]Hyprland[/bold]")
    from rudra.shell import have
    if not have("Hyprland"):
        install_packages(["hyprland"], "Hyprland")
    ok("Hyprland installed.")

    extras = ask_multi(
        "Which companion tools do you want?",
        [
            "waybar (status bar)",
            "wofi (app launcher)",
            "rofi-wayland (app launcher, feature-rich)",
            "swww (wallpaper daemon)",
            "hyprpaper (native Hyprland wallpaper)",
            "dunst (notifications)",
            "mako (Wayland notifications)",
            "swaylock / hyprlock (screen lock)",
            "wl-clipboard",
            "brightnessctl (backlight)",
            "playerctl (media keys)",
            "grim + slurp (screenshots)",
            "cliphist (clipboard history)",
            "hyprpicker (color picker)",
            "networkmanager + nm-applet",
            "blueman (Bluetooth)",
            "pipewire + wireplumber (audio)",
            "thunar (file manager)",
        ],
        defaults=[0, 1, 4, 6, 7, 9, 11, 14, 16],
    )

    pkg_map = {
        "waybar (status bar)":                  ["waybar"],
        "wofi (app launcher)":                  ["wofi"],
        "rofi-wayland (app launcher, feature-rich)": ["rofi-wayland"],
        "swww (wallpaper daemon)":              ["swww"],
        "hyprpaper (native Hyprland wallpaper)": ["hyprpaper"],
        "dunst (notifications)":                ["dunst"],
        "mako (Wayland notifications)":         ["mako"],
        "swaylock / hyprlock (screen lock)":    ["swaylock"],
        "wl-clipboard":                         ["wl-clipboard"],
        "brightnessctl (backlight)":            ["brightnessctl"],
        "playerctl (media keys)":               ["playerctl"],
        "grim + slurp (screenshots)":           ["grim", "slurp"],
        "cliphist (clipboard history)":         ["cliphist"],
        "hyprpicker (color picker)":            ["hyprpicker"],
        "networkmanager + nm-applet":           ["networkmanager", "network-manager-applet"],
        "blueman (Bluetooth)":                  ["blueman"],
        "pipewire + wireplumber (audio)":       ["pipewire", "wireplumber", "pipewire-pulse"],
        "thunar (file manager)":                ["thunar"],
    }

    pkgs = list(dict.fromkeys(p for tool in extras for p in pkg_map.get(tool, [])))
    if pkgs:
        install_packages(pkgs, "Hyprland extras")
        for tool in extras:
            ok(f"Installed: {tool}")

    if "pipewire + wireplumber (audio)" in extras:
        run(["systemctl", "--user", "enable", "--now", "pipewire", "wireplumber"], check=False)
        ok("PipeWire + WirePlumber enabled.")

    info("Dotfiles / Hyprland config will be set up in the Dotfiles section.")


# ── GNOME ─────────────────────────────────────────────────────────────────────

def _setup_gnome() -> None:
    console.print("  [bold]GNOME[/bold]")

    tweaks = ask_multi(
        "Which GNOME tools?",
        ["gnome-tweaks", "gnome-shell-extension-manager", "dconf-editor", "papirus-icon-theme", "flatpak + Flathub"],
        defaults=[0, 1],
    )
    pkg_map = {
        "gnome-tweaks":                    ["gnome-tweaks"],
        "gnome-shell-extension-manager":   ["gnome-shell-extension-manager"],
        "dconf-editor":                    ["dconf-editor"],
        "papirus-icon-theme":              ["papirus-icon-theme"],
        "flatpak + Flathub":               ["flatpak"],
    }
    pkgs = list(dict.fromkeys(p for t in tweaks for p in pkg_map.get(t, [])))
    if pkgs:
        install_packages(pkgs, "GNOME")
    if "flatpak + Flathub" in tweaks:
        run(["flatpak", "remote-add", "--if-not-exists", "flathub",
             "https://dl.flathub.org/repo/flathub.flatpakrepo"], check=False)
        ok("Flathub added.")
    for t in tweaks:
        ok(f"Installed: {t}")


# ── KDE ───────────────────────────────────────────────────────────────────────

def _setup_kde() -> None:
    console.print("  [bold]KDE / Plasma[/bold]")

    tweaks = ask_multi(
        "Which KDE tools?",
        ["plasma-workspace extras", "kdeplasma-addons", "papirus-icon-theme", "latte-dock", "kvantum"],
        defaults=[0, 1],
    )
    pkg_map = {
        "plasma-workspace extras": ["plasma-workspace"],
        "kdeplasma-addons":        ["kdeplasma-addons"],
        "papirus-icon-theme":      ["papirus-icon-theme"],
        "latte-dock":              ["latte-dock"],
        "kvantum":                 ["kvantum"],
    }
    pkgs = list(dict.fromkeys(p for t in tweaks for p in pkg_map.get(t, [])))
    if pkgs:
        install_packages(pkgs, "KDE")
    for t in tweaks:
        ok(f"Installed: {t}")


# ── i3 ────────────────────────────────────────────────────────────────────────

def _setup_i3() -> None:
    console.print("  [bold]i3[/bold]")

    chosen = ask_multi(
        "Which i3 ecosystem packages?",
        ["i3", "i3status", "i3blocks", "dmenu", "polybar", "picom", "feh"],
        defaults=[0, 1, 3],
    )
    if chosen:
        install_packages(chosen, "i3")
    for p in chosen:
        ok(f"Installed: {p}")


# ── Sway ──────────────────────────────────────────────────────────────────────

def _setup_sway() -> None:
    console.print("  [bold]Sway[/bold]")

    chosen = ask_multi(
        "Which sway ecosystem packages?",
        ["sway", "swaybar", "swaybg", "swayidle", "swaylock", "waybar", "wofi", "mako"],
        defaults=[0, 2, 3, 4, 5, 6],
    )
    if chosen:
        install_packages(chosen, "sway")
    for p in chosen:
        ok(f"Installed: {p}")
