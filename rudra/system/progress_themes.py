"""Funny progress bar themes for rudra install.

Each theme defines:
  - spinner chars
  - bar chars (start, fill, head, empty, end)
  - phase messages per event kind (downloading, unpacking, configure, compiling, done, warn)
  - a done message formatter

Users pick a theme via `rudra install --theme <name>` or set it in ~/.rudra/config.toml:
  [install]
  theme = "rpg"
"""

from __future__ import annotations
import random
from dataclasses import dataclass, field
from typing import Callable

@dataclass
class Theme:
    name: str
    label: str                          # shown in --help
    spinner: list[str]
    bar_start: str
    bar_fill: str
    bar_head: str
    bar_empty: str
    bar_end: str
    # callables: (package, version) -> str
    msg_downloading: Callable[[str, str], str]
    msg_unpacking:   Callable[[str, str], str]
    msg_configure:   Callable[[str, str], str]
    msg_compiling:   Callable[[str, str], str]
    msg_done:        Callable[[str], str]
    msg_warn:        Callable[[str], str]
    color_bar:       str = "cyan"
    color_done:      str = "green"


# ── Theme: default (boring, for people who hate fun) ─────────────────────────
DEFAULT = Theme(
    name="default", label="Plain (no theme)",
    spinner=["⠋","⠙","⠹","⠸","⠼","⠴","⠦","⠧","⠇","⠏"],
    bar_start="", bar_fill="━", bar_head="━", bar_empty="─", bar_end="",
    msg_downloading = lambda pkg, ver: f"Downloading {pkg}",
    msg_unpacking   = lambda pkg, ver: f"Unpacking {pkg}",
    msg_configure   = lambda pkg, ver: f"Configuring {pkg}",
    msg_compiling   = lambda pkg, ver: f"Compiling {pkg} {ver}",
    msg_done        = lambda msg: msg,
    msg_warn        = lambda msg: f"⚠ {msg}",
    color_bar="cyan", color_done="green",
)

# ── Theme: silly ─────────────────────────────────────────────────────────────
_SILLY_DOWNLOAD = [
    "Bribing the internet for {pkg}",
    "Yelling {pkg} into the void",
    "Manifesting {pkg} from the aether",
    "Convincing {pkg} to come home",
    "Summoning {pkg} from the cloud dimension",
    "Asking nicely for {pkg}",
    "Screaming {pkg} at the router",
    "Downloading {pkg} with vibes",
]
_SILLY_UNPACK = [
    "Unwrapping {pkg} like a birthday present",
    "Pouring {pkg} out of its box",
    "Releasing {pkg} into the wild",
    "Opening {pkg} with our teeth",
    "Liberating {pkg} from its digital prison",
]
_SILLY_CONFIGURE = [
    "Teaching {pkg} where it lives",
    "Introducing {pkg} to the system",
    "Telling {pkg} to behave",
    "Negotiating terms with {pkg}",
    "Getting {pkg} settled in",
]
_SILLY_COMPILE = [
    "Turning {pkg} into something the CPU can understand",
    "Making the compiler suffer through {pkg}",
    "Baking {pkg} at 350°",
    "Whispering Rust incantations over {pkg}",
    "Yelling at {pkg} until it becomes binary",
]
_SILLY_DONE = [
    "Done! Probably.",
    "It worked. We're as surprised as you are.",
    "Mission accomplished (we think).",
    "Installed! Go touch grass now.",
    "Achievement unlocked: {msg}",
]

SILLY = Theme(
    name="silly", label="Silly / absurd",
    spinner=["🌀","💫","⭐","🌟","✨","💥","🎆","🎇"],
    bar_start="🍕", bar_fill="█", bar_head="▓", bar_empty="░", bar_end="🍕",
    msg_downloading = lambda pkg, ver: random.choice(_SILLY_DOWNLOAD).format(pkg=pkg),
    msg_unpacking   = lambda pkg, ver: random.choice(_SILLY_UNPACK).format(pkg=pkg),
    msg_configure   = lambda pkg, ver: random.choice(_SILLY_CONFIGURE).format(pkg=pkg),
    msg_compiling   = lambda pkg, ver: random.choice(_SILLY_COMPILE).format(pkg=pkg),
    msg_done        = lambda msg: random.choice(_SILLY_DONE).format(msg=msg),
    msg_warn        = lambda msg: f"🚨 Uh oh: {msg}",
    color_bar="magenta", color_done="bright_green",
)

# ── Theme: sarcastic ─────────────────────────────────────────────────────────
_SARC_DOWNLOAD = [
    "Fine, downloading {pkg}, I guess",
    "Oh great, another package. {pkg}.",
    "Fetching {pkg} because YOU asked nicely",
    "Downloading {pkg} against my better judgment",
    "Sure, why not. Getting {pkg}.",
    "Pulling {pkg} from the internet like it's 2003",
]
_SARC_UNPACK = [
    "Unpacking {pkg}. This is my life now.",
    "Extracting {pkg}. Joy.",
    "Opening {pkg}. I hope you're happy.",
    "Unwrapping {pkg}. You couldn't just use what was already installed.",
]
_SARC_CONFIGURE = [
    "Setting up {pkg}. Still going.",
    "Configuring {pkg}. Almost done. Probably.",
    "Wiring {pkg} into your system. You're welcome.",
    "Teaching your system about {pkg}. It's a lot.",
]
_SARC_COMPILE = [
    "Compiling {pkg}. This could take a while. Grab a coffee.",
    "Turning {pkg} source into binary. It's like magic, but slower.",
    "Compiling {pkg}. No, I don't know how long it'll take.",
    "Building {pkg}. The compiler is doing its best.",
]
_SARC_DONE = [
    "Done. You're welcome.",
    "Finished. I hope it was worth it.",
    "Installed. Please don't uninstall it immediately.",
    "Done. Don't break it.",
    "Complete. Now you owe me one.",
]

SARCASTIC = Theme(
    name="sarcastic", label="Sarcastic / passive-aggressive",
    spinner=["😒","🙄","😑","😤","🫠","😮‍💨","💀","🫥"],
    bar_start="[", bar_fill="=", bar_head=">", bar_empty="·", bar_end="]",
    msg_downloading = lambda pkg, ver: random.choice(_SARC_DOWNLOAD).format(pkg=pkg),
    msg_unpacking   = lambda pkg, ver: random.choice(_SARC_UNPACK).format(pkg=pkg),
    msg_configure   = lambda pkg, ver: random.choice(_SARC_CONFIGURE).format(pkg=pkg),
    msg_compiling   = lambda pkg, ver: random.choice(_SARC_COMPILE).format(pkg=pkg),
    msg_done        = lambda msg: random.choice(_SARC_DONE),
    msg_warn        = lambda msg: f"Oh great, a warning: {msg}",
    color_bar="yellow", color_done="green",
)

# ── Theme: dramatic ───────────────────────────────────────────────────────────
_DRAM_DOWNLOAD = [
    "INITIATING RETRIEVAL SEQUENCE FOR {pkg}",
    "REACHING ACROSS THE NETWORK FOR {pkg}",
    "THE DOWNLOAD OF {pkg} HAS BEGUN",
    "SUMMONING {pkg} FROM THE DIGITAL BEYOND",
    "IN A WORLD WHERE {pkg} MUST BE DOWNLOADED...",
]
_DRAM_UNPACK = [
    "EXTRACTING THE ESSENCE OF {pkg}",
    "THE CONTENTS OF {pkg} ARE BEING RELEASED",
    "UNLEASHING {pkg} UPON YOUR FILESYSTEM",
    "THE PACKAGE KNOWN AS {pkg} EMERGES",
]
_DRAM_CONFIGURE = [
    "BINDING {pkg} TO ITS DESTINY",
    "THE CONFIGURATION OF {pkg} BEGINS",
    "FORGING THE LINKS THAT WILL MAKE {pkg} WHOLE",
    "{pkg} IS BEING AWAKENED",
]
_DRAM_COMPILE = [
    "THE COMPILER BATTLES {pkg} v{ver}",
    "FORGING {pkg} IN THE FIRES OF LLVM",
    "THE GREAT COMPILATION OF {pkg} COMMENCES",
    "TRANSFORMING THE SOURCE OF {pkg} INTO PURE POWER",
]
_DRAM_DONE = [
    "IT IS DONE. THE PACKAGE IS INSTALLED.",
    "VICTORY. {msg}",
    "THE MISSION IS COMPLETE.",
    "AND SO IT WAS WRITTEN. AND SO IT WAS INSTALLED.",
    "THE SYSTEM HAS BEEN CHANGED. FOREVER.",
]

DRAMATIC = Theme(
    name="dramatic", label="Dramatic / movie trailer",
    spinner=["🔥","💀","⚡","🌩️","🔱","⚔️","🛡️","🌑"],
    bar_start="⚔", bar_fill="█", bar_head="▶", bar_empty="░", bar_end="⚔",
    msg_downloading = lambda pkg, ver: random.choice(_DRAM_DOWNLOAD).format(pkg=pkg.upper()),
    msg_unpacking   = lambda pkg, ver: random.choice(_DRAM_UNPACK).format(pkg=pkg.upper()),
    msg_configure   = lambda pkg, ver: random.choice(_DRAM_CONFIGURE).format(pkg=pkg.upper()),
    msg_compiling   = lambda pkg, ver: random.choice(_DRAM_COMPILE).format(pkg=pkg.upper(), ver=ver),
    msg_done        = lambda msg: random.choice(_DRAM_DONE).format(msg=msg.upper()),
    msg_warn        = lambda msg: f"⚡ DANGER: {msg.upper()}",
    color_bar="red", color_done="bright_red",
)

# ── Theme: RPG ────────────────────────────────────────────────────────────────
_RPG_DOWNLOAD = [
    "Fetching {pkg} from the Package Repository of Eternal Downloads...",
    "Your party travels to retrieve {pkg}...",
    "Merchant found: {pkg} (+5 to functionality)",
    "Loot acquired: {pkg}",
    "[QUEST] Retrieve {pkg} from the distant servers...",
]
_RPG_UNPACK = [
    "You open the chest containing {pkg}...",
    "Equipping {pkg}...",
    "{pkg} has been added to your inventory",
    "You carefully extract {pkg} from its packaging",
    "[ITEM] {pkg} — Rarity: Common. Effect: It works.",
]
_RPG_CONFIGURE = [
    "Learning the ways of {pkg}... +1 INT",
    "{pkg} has been bound to your character",
    "Training with {pkg}...",
    "Unlocking {pkg} skill tree...",
]
_RPG_COMPILE = [
    "⚔  Fighting the compiler boss: {pkg} v{ver}",
    "🛠  Smithing {pkg} from raw source ore...",
    "📜 Casting COMPILE on {pkg} v{ver}...",
    "⏳ The ritual of {pkg} compilation continues...",
]
_RPG_DONE = [
    "🎉 LEVEL UP! {msg}",
    "✅ Quest complete! {msg}",
    "🏆 Achievement unlocked: Package Installed",
    "💰 XP gained. {msg}",
    "🎊 Victory! The package has been defeated... wait, installed.",
]

RPG = Theme(
    name="rpg", label="Gaming / RPG style",
    spinner=["⚔️","🛡️","🏹","🪄","🔮","⚡","💎","🗡️"],
    bar_start="[HP", bar_fill="█", bar_head="▓", bar_empty="░", bar_end="]",
    msg_downloading = lambda pkg, ver: random.choice(_RPG_DOWNLOAD).format(pkg=pkg),
    msg_unpacking   = lambda pkg, ver: random.choice(_RPG_UNPACK).format(pkg=pkg),
    msg_configure   = lambda pkg, ver: random.choice(_RPG_CONFIGURE).format(pkg=pkg),
    msg_compiling   = lambda pkg, ver: random.choice(_RPG_COMPILE).format(pkg=pkg, ver=ver or "???"),
    msg_done        = lambda msg: random.choice(_RPG_DONE).format(msg=msg),
    msg_warn        = lambda msg: f"⚠️  [DEBUFF] {msg}",
    color_bar="bright_yellow", color_done="bright_green",
)


# ── Registry ──────────────────────────────────────────────────────────────────
ALL_THEMES: dict[str, Theme] = {
    t.name: t for t in [DEFAULT, SILLY, SARCASTIC, DRAMATIC, RPG]
}
THEME_NAMES = list(ALL_THEMES.keys())


def get_theme(name: str | None) -> Theme:
    """Return the requested theme, falling back to default."""
    if not name:
        return DEFAULT
    t = ALL_THEMES.get(name.lower())
    if t is None:
        from rich.console import Console
        Console().print(f"[yellow]Unknown theme '{name}', using default. "
                        f"Available: {', '.join(THEME_NAMES)}[/yellow]")
        return DEFAULT
    return t


def load_theme_from_config() -> Theme:
    """Read ~/.rudra/config.toml for [install] theme = '...' setting."""
    from pathlib import Path
    config_path = Path.home() / ".rudra" / "config.toml"
    if not config_path.exists():
        return DEFAULT
    try:
        try:
            import tomllib
        except ImportError:
            import tomli as tomllib  # type: ignore
        with open(config_path, "rb") as f:
            cfg = tomllib.load(f)
        name = cfg.get("install", {}).get("theme")
        return get_theme(name)
    except Exception:
        return DEFAULT


def save_theme_to_config(name: str) -> None:
    """Persist `[install] theme = "<name>"` to ~/.rudra/config.toml.

    Edits the file textually rather than round-tripping through a TOML
    serializer, so any other tables/comments already in the file (e.g. from
    `rudra setup`) are left untouched. Creates the file/dir if needed.

    Raises ValueError if `name` isn't a known theme.
    """
    import re
    from pathlib import Path

    if name.lower() not in ALL_THEMES:
        raise ValueError(
            f"Unknown theme '{name}'. Available: {', '.join(THEME_NAMES)}"
        )
    name = name.lower()

    config_dir = Path.home() / ".rudra"
    config_path = config_dir / "config.toml"
    config_dir.mkdir(parents=True, exist_ok=True)

    if not config_path.exists():
        config_path.write_text(f'[install]\ntheme = "{name}"\n')
        return

    text = config_path.read_text()

    # Find the [install] header line, if any.
    header_match = re.search(r"(?m)^\[install\][ \t]*$", text)

    if header_match is None:
        # No [install] table yet — append one.
        sep = "" if text.endswith("\n") or text == "" else "\n"
        text += f'{sep}\n[install]\ntheme = "{name}"\n'
    else:
        body_start = header_match.end()
        if text[body_start:body_start + 2] == "\r\n":
            body_start += 2
        elif text[body_start:body_start + 1] == "\n":
            body_start += 1
        else:
            # [install] was the last line with no trailing newline at all.
            text += "\n"
            body_start += 1

        next_section = re.search(r"(?m)^\[", text[body_start:])
        body_end = body_start + next_section.start() if next_section else len(text)
        body = text[body_start:body_end]

        theme_line_match = re.search(r"(?m)^[ \t]*theme[ \t]*=.*$", body)
        if theme_line_match:
            new_body = body[:theme_line_match.start()] + f'theme = "{name}"' + body[theme_line_match.end():]
        else:
            new_body = f'theme = "{name}"\n' + body
        text = text[:body_start] + new_body + text[body_end:]

    config_path.write_text(text)
