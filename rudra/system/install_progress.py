"""Rich progress rendering for `rudra install`.

Intercepts raw output lines from any supported package manager and renders
a clean unified progress bar instead of the raw scrolling text.

Each package manager emits different line formats — this module normalises
them all into a common set of install events that drive a single Rich
Live/Progress display.

Supported backends
──────────────────
  apt / apt-get   Get:N lines, Unpacking, Setting up, Fetched summary
  pip / pipx      Downloading <whl>, Installing collected packages
  cargo           Downloaded, Compiling, Finished
  npm             added N packages
  gem             Fetching, Installing

Usage
─────
  from rudra.system.install_progress import run_with_progress
  run_with_progress(["sudo", "apt", "install", "-y", "curl"], backend="apt")
"""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
from dataclasses import dataclass, field
from typing import Optional

from rich.console import Console
from rudra.system.progress_themes import Theme, get_theme, load_theme_from_config
from rich.live import Live
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    SpinnerColumn,
    TaskID,
    TextColumn,
    TimeElapsedColumn,
    TransferSpeedColumn,
)
from rich.table import Table
from rich.text import Text

console = Console()


def ensure_sudo_session(cmd: list[str]) -> None:
    """Pre-authenticate sudo, with the terminal fully visible, before the
    Rich progress display takes it over.

    Package managers (and AUR helpers like paru/yay, which shell out to sudo
    internally even though rudra doesn't prefix their command with "sudo")
    may need to prompt for a password. Once we start the Rich Live/Progress
    render below, the child's stdout+stderr are captured into a pipe and the
    terminal is being repainted continuously — any password prompt gets
    swallowed by the line parser or overdrawn by the spinner, the user never
    sees it, and sudo eventually gives up with "sudo: timed out reading
    password".

    Running `sudo -v` here, before any of that starts, uses fully inherited
    stdio: sudo prints its normal prompt and reads the reply from the real
    terminal, no different from running it by hand. That caches sudo's
    credentials (usually for several minutes), so the actual install command
    — whether it's prefixed with "sudo" or calls sudo internally — proceeds
    without needing to prompt again.
    """
    if shutil.which("sudo") is None:
        return
    needs_sudo = cmd and (cmd[0] == "sudo" or cmd[0] in {"yay", "paru", "trizen", "pikaur"})
    if not needs_sudo:
        return
    try:
        subprocess.run(["sudo", "-v"])
    except OSError:
        pass


# ── Size parsing ──────────────────────────────────────────────────────────────

_SIZE_RE = re.compile(r"([\d.]+)\s*(B|kB|KB|MB|GB|KiB|MiB|GiB)?", re.I)
_SIZE_UNITS = {
    "b": 1, "kb": 1000, "kib": 1024,
    "mb": 1_000_000, "mib": 1_048_576,
    "gb": 1_000_000_000, "gib": 1_073_741_824,
}

def _parse_bytes(s: str) -> int:
    """Parse a human size string like '161 kB' or '2.3 MiB' into bytes."""
    m = _SIZE_RE.match(s.strip())
    if not m:
        return 0
    val = float(m.group(1))
    unit = (m.group(2) or "b").lower()
    return int(val * _SIZE_UNITS.get(unit, 1))


# ── Line patterns per backend ─────────────────────────────────────────────────

@dataclass
class InstallEvent:
    kind: str          # "fetch" | "unpack" | "compile" | "done" | "warn" | "other" | "total_count" | "step"
    package: str = ""
    version: str = ""
    size_bytes: int = 0
    index: int = 0     # e.g. Get:3 → index=3, or (2/5) → index=2
    total_count: int = 0  # e.g. (2/5) → total_count=5; also "Packages (N)" header
    message: str = ""  # fallback human message


_APT_GET    = re.compile(r"^Get:(\d+)\s+\S+\s+\S+\s+\S+\s+(\S+)\s+\S+\s+(\S+)\s+\[(.+?)\]")
_APT_UNPACK  = re.compile(r"^Unpacking\s+(\S+)(?:\s+\((.+?)\))?")
_APT_SETUP   = re.compile(r"^Setting up\s+(\S+)(?:\s+\((.+?)\))?")
_APT_FETCH  = re.compile(r"^Fetched\s+(.+?)\s+in\s+(\S+)")
_APT_SKIP   = re.compile(r"^(?:Reading package|Building dependency|Reading state|Selecting previously|Processing triggers|Hit:|Ign:)")

_PIP_DL     = re.compile(r"^Downloading\s+(\S+)\s+\((.+?)\)")
_PIP_INST   = re.compile(r"^(?:Installing collected|Successfully installed)\s+(.+)")
_PIP_SKIP   = re.compile(r"^(?:Requirement already|Collecting|Using cached|Preparing metadata)")

_CARGO_DL   = re.compile(r"^\s*Downloaded\s+(\S+)\s+v(\S+)")
_CARGO_COMP = re.compile(r"^\s*Compiling\s+(\S+)\s+v(\S+)")
_CARGO_DONE = re.compile(r"^\s*Finished\s+.+target")
_CARGO_SKIP = re.compile(r"^\s*(?:Updating|Locking|Downloading crates)")

_NPM_ADD    = re.compile(r"added\s+(\d+)\s+packages?(?:.+in\s+(\S+))?")
_NPM_WARN   = re.compile(r"^npm warn")
_NPM_SKIP   = re.compile(r"^npm notice")

_GEM_FETCH  = re.compile(r"^Fetching:\s+(\S+\.gem)")
_GEM_INST   = re.compile(r"^Successfully installed\s+(\S+)")

# pacman/paru/yay disable their live byte-progress bar entirely once stdout
# isn't a tty (which is always true here, since we pipe it) — so there's no
# per-file byte/speed stream to read for this family. What they *do* still
# print non-interactively is a one-time transaction size, a "downloading
# <pkg>..." line per file, and "(N/M) <step> <pkg>" checkpoint lines during
# the actual install — that N/M is real, live progress through the
# transaction, just counted in packages/steps rather than bytes.
_PACMAN_TOTAL_PKGS  = re.compile(r"^Packages?\s*\((\d+)\)", re.I)
_PACMAN_DOWNLOADING = re.compile(r"^\s*downloading\s+([\w.+-]+?)(?:-[\d.:]+-\d+)?(?:-(?:x86_64|i686|any))?\.pkg\.tar\.\S+\.\.\.|^\s*downloading\s+([\w.+-]+)\.\.\.\s*$", re.I)
_PACMAN_STEP        = re.compile(r"^\((\d+)/(\d+)\)\s+(\S.*)$")
_PACMAN_STEP_PKG    = re.compile(r"^(?:installing|upgrading|reinstalling|removing)\s+([\w.+-]+)", re.I)


def _parse_line(line: str, backend: str) -> Optional[InstallEvent]:
    """Parse one output line from a package manager into an InstallEvent.
    Returns None for lines that should be silently swallowed (noise)."""
    s = line.rstrip()

    if backend in ("apt", "apt-get"):
        if _APT_SKIP.match(s):
            return None
        m = _APT_GET.match(s)
        if m:
            return InstallEvent("fetch", package=m.group(2), version=m.group(3),
                                size_bytes=_parse_bytes(m.group(4)), index=int(m.group(1)))
        m = _APT_UNPACK.match(s)
        if m:
            return InstallEvent("unpack", package=m.group(1), version=m.group(2) or "")
        m = _APT_SETUP.match(s)
        if m:
            return InstallEvent("configure", package=m.group(1), version=m.group(2) or "")
        m = _APT_FETCH.match(s)
        if m:
            return InstallEvent("done", message=f"Fetched {m.group(1)} in {m.group(2)}")
        # other apt lines (e.g. "0 upgraded, 1 newly installed") — show as message
        if s.strip():
            return InstallEvent("other", message=s.strip())

    elif backend in ("pip", "pipx"):
        if _PIP_SKIP.match(s):
            return None
        m = _PIP_DL.match(s)
        if m:
            return InstallEvent("fetch", package=m.group(1), size_bytes=_parse_bytes(m.group(2)))
        m = _PIP_INST.match(s)
        if m:
            pkgs = m.group(1).strip()
            # 'Installing collected packages: X, Y' -> 'Installing: X, Y'
            # 'Successfully installed X-1.0 Y-2.0'  -> 'Installed: X Y'
            if s.startswith("Installing collected"):
                pkgs = pkgs.replace("packages: ", "", 1)
                label = "Installing"
            else:
                label = "Installed"
            return InstallEvent("done", message=f"{label}: {pkgs}")
        # pip's own progress bar lines (━━━━) — suppress, we have our own
        if s.strip().startswith("━") or "eta" in s.lower():
            return None
        if s.strip():
            return InstallEvent("other", message=s.strip())

    elif backend == "cargo":
        if _CARGO_SKIP.match(s):
            return None
        m = _CARGO_DL.match(s)
        if m:
            return InstallEvent("fetch", package=m.group(1), version=m.group(2))
        m = _CARGO_COMP.match(s)
        if m:
            return InstallEvent("compile", package=m.group(1), version=m.group(2))
        if _CARGO_DONE.match(s):
            return InstallEvent("done", message=s.strip())
        if s.strip():
            return InstallEvent("other", message=s.strip())

    elif backend == "npm":
        if _NPM_SKIP.match(s):
            return None
        m = _NPM_ADD.search(s)
        if m:
            return InstallEvent("done", message=f"Added {m.group(1)} packages" +
                                (f" in {m.group(2)}" if m.group(2) else ""))
        if _NPM_WARN.match(s):
            return InstallEvent("warn", message=s.replace("npm warn", "").strip())
        if s.strip():
            return InstallEvent("other", message=s.strip())

    elif backend == "gem":
        m = _GEM_FETCH.match(s)
        if m:
            return InstallEvent("fetch", package=m.group(1))
        m = _GEM_INST.match(s)
        if m:
            return InstallEvent("done", message=f"Installed {m.group(1)}")
        if s.strip():
            return InstallEvent("other", message=s.strip())

    elif backend in ("pacman", "yay", "paru", "trizen", "pikaur"):
        m = _PACMAN_TOTAL_PKGS.match(s)
        if m:
            return InstallEvent("total_count", total_count=int(m.group(1)))
        m = _PACMAN_DOWNLOADING.match(s)
        if m:
            return InstallEvent("fetch", package=m.group(1) or m.group(2) or "")
        m = _PACMAN_STEP.match(s)
        if m:
            idx, total, desc = int(m.group(1)), int(m.group(2)), m.group(3).strip()
            pm = _PACMAN_STEP_PKG.match(desc)
            return InstallEvent("step", index=idx, total_count=total,
                                package=pm.group(1) if pm else "", message=desc)
        if s.strip():
            return InstallEvent("other", message=s.strip())

    else:
        # Unknown backend — pass everything through as "other"
        if s.strip():
            return InstallEvent("other", message=s.strip())

    return None


# ── Progress renderer ─────────────────────────────────────────────────────────

@dataclass
class _ProgressState:
    """Mutable state shared between the reader thread and the Live renderer."""
    current_package: str = ""
    current_version: str = ""
    phase: str = "preparing"          # "downloading" | "unpacking" | "compiling" | "done"
    fetch_count: int = 0
    fetch_total: int = 0              # filled in once we see the first Get: line
    bytes_done: int = 0
    bytes_total: int = 0
    messages: list[str] = field(default_factory=list)   # last few status lines
    warnings: list[str] = field(default_factory=list)
    done: bool = False
    done_message: str = ""
    compile_count: int = 0


_MAX_MESSAGES = 4   # how many recent status lines to show below the bar


def _make_display(state: _ProgressState, progress: Progress) -> Table:
    """Build the Rich renderable for the current state."""
    grid = Table.grid(expand=True)
    grid.add_column()
    grid.add_row(progress)

    # Phase label + current package
    phase_colors = {
        "preparing":   "dim",
        "downloading": "cyan",
        "unpacking":   "yellow",
        "configure":   "blue",
        "compiling":   "magenta",
        "done":        "green",
    }
    color = phase_colors.get(state.phase, "white")
    pkg_text = f"[{color}]{state.phase.capitalize()}[/{color}]"
    if state.current_package:
        pkg_text += f"  [bold]{state.current_package}[/bold]"
        if state.current_version:
            pkg_text += f"  [dim]{state.current_version}[/dim]"
    grid.add_row(Text.from_markup(pkg_text))

    # Recent status messages
    for msg in state.messages[-_MAX_MESSAGES:]:
        grid.add_row(Text.from_markup(f"  [dim]{msg}[/dim]"))

    # Warnings
    for w in state.warnings[-2:]:
        grid.add_row(Text.from_markup(f"  [yellow]⚠ {w}[/yellow]"))

    return grid


def run_with_progress(
    cmd: list[str],
    backend: str,
    description: str | None = None,
    heal: bool = True,
    operation: str = "install",
    theme: str | None = None,
) -> subprocess.CompletedProcess:
    """Run `cmd` and render a live progress display instead of raw output.

    Falls back to plain streaming output for unknown backends or if the
    terminal doesn't support rich rendering.

    Parameters
    ----------
    cmd         : full command to run (e.g. ["sudo", "apt", "install", "-y", "curl"])
    backend     : one of "apt", "apt-get", "pip", "pipx", "cargo", "npm", "gem"
    description : optional label shown above the progress bar
    heal        : pass to the heal system on failure
    operation   : semantic operation for the healer
    """
    # Resolve theme: CLI arg > config file > default
    _theme = get_theme(theme) if theme else load_theme_from_config()

    if description:
        console.print(f"[bold cyan]==> {description}[/bold cyan]")
    console.print(f"[dim]$ {' '.join(cmd)}[/dim]")

    ensure_sudo_session(cmd)

    state = _ProgressState()
    stdout_chunks: list[bytes] = []
    stderr_chunks: list[bytes] = []

    # Build a progress bar — bytes mode if we'll know the size, else spinner
    progress = Progress(
        SpinnerColumn(spinner_name="dots"),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(
            bar_width=36,
            complete_style=_theme.color_bar,
            finished_style=_theme.color_done,
        ),
        DownloadColumn(),
        TransferSpeedColumn(),
        TimeElapsedColumn(),
        console=console,
        transient=True,   # clears itself when done
    )
    task: TaskID = progress.add_task(_theme.msg_downloading("…", ""), total=None)

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,   # merge stderr into stdout for package managers
                                     # that write progress to stderr (cargo, npm)
    )

    def _reader() -> None:
        """Read lines from the process and update state."""
        for raw in proc.stdout:
            line = raw.decode("utf-8", errors="replace")
            stdout_chunks.append(raw)

            event = _parse_line(line, backend)
            if event is None:
                continue   # swallow noise

            if event.kind == "fetch":
                state.phase = "downloading"
                state.current_package = event.package
                state.current_version = event.version
                state.fetch_count += 1
                if event.size_bytes:
                    state.bytes_total += event.size_bytes
                msg = _theme.msg_downloading(event.package, event.version)
                progress.update(
                    task,
                    description=f"[{_theme.color_bar}]{msg}[/{_theme.color_bar}]",
                    total=state.bytes_total or None,
                    completed=state.bytes_done,
                )

            elif event.kind == "unpack":
                state.phase = "unpacking"
                state.current_package = event.package
                state.current_version = event.version
                state.bytes_done += 1
                msg = _theme.msg_unpacking(event.package, event.version)
                progress.update(
                    task,
                    description=f"[yellow]{msg}[/yellow]",
                    advance=0,
                )

            elif event.kind == "configure":
                state.phase = "configure"
                state.current_package = event.package
                state.current_version = event.version
                msg = _theme.msg_configure(event.package, event.version)
                progress.update(
                    task,
                    description=f"[blue]{msg}[/blue]",
                )

            elif event.kind == "compile":
                state.phase = "compiling"
                state.current_package = event.package
                state.current_version = event.version
                state.compile_count += 1
                msg = _theme.msg_compiling(event.package, event.version)
                progress.update(
                    task,
                    description=f"[magenta]{msg}[/magenta]",
                )

            elif event.kind == "done":
                state.phase = "done"
                state.done_message = _theme.msg_done(event.message or "Done")
                progress.update(
                    task,
                    description=f"[{_theme.color_done}]{state.done_message}[/{_theme.color_done}]",
                    completed=state.bytes_total or 1,
                    total=state.bytes_total or 1,
                )

            elif event.kind == "total_count":
                # e.g. "Packages (3) ..." — total items in the transaction.
                # Counted in packages, not bytes, since pacman/paru give us
                # no per-byte stream once stdout isn't a tty.
                state.bytes_total = event.total_count
                progress.update(task, total=state.bytes_total or None)

            elif event.kind == "step":
                # e.g. "(2/3) installing firewalld" — a real, live checkpoint
                # through the transaction. index/total_count here are package
                # counts, so they share bytes_done/bytes_total with the
                # "total_count" event above rather than literal byte counts.
                state.phase = "installing"
                if event.package:
                    state.current_package = event.package
                if event.total_count:
                    state.bytes_total = event.total_count
                state.bytes_done = event.index
                progress.update(
                    task,
                    description=f"[yellow]{event.message}[/yellow]",
                    total=state.bytes_total or None,
                    completed=state.bytes_done,
                )

            elif event.kind == "warn":
                state.warnings.append(_theme.msg_warn(event.message))

            elif event.kind == "other":
                state.messages.append(event.message)

    reader_thread = threading.Thread(target=_reader, daemon=True)

    with Live(progress, console=console, refresh_per_second=12):
        reader_thread.start()
        proc.wait()
        reader_thread.join()

    stdout_bytes = b"".join(stdout_chunks)
    stderr_bytes = b"".join(stderr_chunks)
    returncode = proc.returncode

    # Print any accumulated warnings after Live clears
    for w in state.warnings:
        console.print(f"  [yellow]⚠ {w}[/yellow]")

    if returncode == 0:
        if state.done_message:
            console.print(f"[bold green]✓ {state.done_message}[/bold green]")
        else:
            console.print("[bold green]✓ Done.[/bold green]")
    else:
        # Show the raw output so the user can see what went wrong
        console.print(f"[bold red]Command failed (exit {returncode})[/bold red]")
        raw_output = stdout_bytes.decode("utf-8", errors="replace")
        if raw_output.strip():
            console.print(raw_output)

        # Attempt healing
        if heal and operation:
            from rudra.heal import try_heal, is_syntax_error
            if is_syntax_error(raw_output):
                healed = try_heal(cmd, operation, stderr=raw_output)
                if healed:
                    console.print(f"[bold cyan]==> Retrying with healed command…[/bold cyan]")
                    console.print(f"[dim]$ {' '.join(healed)}[/dim]")
                    return run_with_progress(healed, backend, heal=False, operation=operation)

        import typer
        raise typer.Exit(returncode)

    return subprocess.CompletedProcess(
        args=cmd, returncode=returncode,
        stdout=stdout_bytes, stderr=stderr_bytes,
    )
