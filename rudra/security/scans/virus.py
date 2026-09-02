"""ClamAV virus scanning, automatically parallelized based on CPU/RAM."""

import shutil
import subprocess
import threading
import time

import typer
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn

from rudra.shell import capture, ensure_tool, have, run
from rudra.security._app import console
from rudra.security.scans._app import scan_app


def update_virus_definitions() -> None:
    """Run freshclam, but skip it if the clamav-freshclam daemon is already updating
    (avoids 'Failed to lock the log file' collisions)."""
    if not have("freshclam"):
        return
    code, _ = capture(["systemctl", "is-active", "--quiet", "clamav-freshclam"])
    if code == 0:
        console.print("[dim]clamav-freshclam service is already running and keeping definitions updated, skipping manual freshclam.[/dim]")
        return
    run(["sudo", "freshclam"], "Updating virus definitions", check=False)


def quick_scan_paths() -> list[str]:
    """Common risk areas for a fast scan: home dirs, /tmp, Downloads."""
    paths = ["/home", "/tmp", "/root"]
    return [p for p in paths if shutil.os.path.isdir(p)]


def _detect_parallelism() -> int:
    """Decide how many parallel clamscan jobs to run based on CPU cores and free RAM.

    clamscan is memory-hungry (each process loads the full virus DB, ~1-1.5GB),
    so we cap parallelism by both CPU count and available RAM.
    """
    cpu_count = shutil.os.cpu_count() or 1

    # Available RAM in MB, via `free`
    avail_mb = 2048  # conservative fallback
    code, out = capture(["bash", "-c", "free -m | awk '/^Mem:/{print $7}'"])
    try:
        avail_mb = int(out.strip())
    except (ValueError, TypeError):
        pass

    # Each clamscan process realistically needs ~1.2GB of headroom
    ram_limited_jobs = max(1, avail_mb // 1200)

    jobs = min(cpu_count, ram_limited_jobs)
    return max(1, jobs)


def _split_paths_for_parallel(paths: list[str], n_jobs: int) -> list[list[str]]:
    """Expand top-level directories under each path and distribute them into n_jobs groups."""
    if n_jobs <= 1:
        return [paths]

    expanded: list[str] = []
    for base in paths:
        try:
            entries = sorted(
                shutil.os.path.join(base, e)
                for e in shutil.os.listdir(base)
            )
            if entries:
                expanded.extend(entries)
            else:
                expanded.append(base)
        except (FileNotFoundError, PermissionError, NotADirectoryError):
            expanded.append(base)

    if not expanded:
        expanded = paths

    # Distribute round-robin so each job gets a roughly even share
    groups: list[list[str]] = [[] for _ in range(n_jobs)]
    for i, p in enumerate(expanded):
        groups[i % n_jobs].append(p)

    return [g for g in groups if g]


def _stream_clamscan(group: list[str], counters: dict, key, lock: threading.Lock) -> str:
    """Run one clamscan process with -v, updating counters[key] live as files are scanned.
    Returns the full captured output (for parsing final stats / infections)."""
    proc = subprocess.Popen(
        ["sudo", "clamscan", "-r", "-v", "-i", *group],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    lines: list[str] = []
    for line in proc.stdout:
        lines.append(line)
        # clamscan -v prints "<path>: OK" or "<path>: <SIGNATURE> FOUND" per file scanned
        if line.rstrip().endswith("OK") or "FOUND" in line:
            with lock:
                counters[key] += 1
    proc.wait()
    return "".join(lines)


def run_clamscan_single(mode: str, paths: list[str]) -> tuple[int, int]:
    """Run a single clamscan process with a live progress bar. Returns (scanned_count, infected_count)."""
    console.print(f"[bold cyan]==> Running single ClamAV scan ({mode}): {', '.join(paths)}[/bold cyan]")

    counters = {"job": 0}
    lock = threading.Lock()
    result_holder: dict = {}

    def worker():
        result_holder["out"] = _stream_clamscan(paths, counters, "job", lock)

    thread = threading.Thread(target=worker)
    thread.start()

    with Progress(
        SpinnerColumn(),
        TextColumn("[cyan]Scanning..."),
        TextColumn("[bold]{task.fields[count]}[/bold] files checked"),
        TimeElapsedColumn(),
        console=console,
        transient=False,
    ) as progress:
        task = progress.add_task("scan", count=0, total=None)
        while thread.is_alive():
            progress.update(task, count=counters["job"])
            time.sleep(0.2)
        progress.update(task, count=counters["job"])

    thread.join()
    out = result_holder.get("out", "")

    scanned, infected = 0, 0
    for line in out.splitlines():
        if line.startswith("Scanned files:"):
            try:
                scanned = int(line.split(":")[-1].strip())
            except ValueError:
                pass
        if line.startswith("Infected files:"):
            try:
                infected = int(line.split(":")[-1].strip())
            except ValueError:
                pass

    if infected > 0:
        for line in out.splitlines():
            if "FOUND" in line:
                console.print(f"  [red]{line.strip()}[/red]")

    console.print(f"  Scanned files: {scanned}")
    if infected > 0:
        console.print(f"  [bold red]Infected files: {infected}[/bold red]")
    else:
        console.print("  [bold green]Infected files: 0[/bold green]")

    return scanned, infected


def run_clamscan_parallel(mode: str, paths: list[str], forced_jobs: int | None = None) -> tuple[int, int]:
    """Run clamscan across parallel jobs with a combined live progress bar. Returns (scanned_count, infected_count)."""
    n_jobs = forced_jobs or _detect_parallelism()
    groups = _split_paths_for_parallel(paths, n_jobs)
    n_jobs = len(groups)  # may shrink if there weren't enough subdirs to split

    if n_jobs <= 1:
        return run_clamscan_single(mode, paths)

    console.print(
        f"[bold cyan]==> Running ClamAV scan ({mode}) across {n_jobs} parallel jobs[/bold cyan]"
    )
    for i, group in enumerate(groups, 1):
        console.print(f"  [dim]Job {i}: {', '.join(group)}[/dim]")

    counters = {i: 0 for i in range(n_jobs)}
    lock = threading.Lock()
    outputs: list[str] = [""] * n_jobs
    threads = []

    def make_worker(idx, group):
        def worker():
            outputs[idx] = _stream_clamscan(group, counters, idx, lock)
        return worker

    for idx, group in enumerate(groups):
        t = threading.Thread(target=make_worker(idx, group))
        t.start()
        threads.append(t)

    with Progress(
        SpinnerColumn(),
        TextColumn(f"[cyan]Scanning ({n_jobs} jobs)..."),
        TextColumn("[bold]{task.fields[count]}[/bold] files checked"),
        TimeElapsedColumn(),
        console=console,
        transient=False,
    ) as progress:
        task = progress.add_task("scan", count=0, total=None)
        while any(t.is_alive() for t in threads):
            with lock:
                total = sum(counters.values())
            progress.update(task, count=total)
            time.sleep(0.2)
        with lock:
            total = sum(counters.values())
        progress.update(task, count=total)

    for t in threads:
        t.join()

    infected_total = 0
    scanned_total = 0
    for out in outputs:
        for line in out.splitlines():
            if line.startswith("Infected files:"):
                try:
                    infected_total += int(line.split(":")[-1].strip())
                except ValueError:
                    pass
            if line.startswith("Scanned files:"):
                try:
                    scanned_total += int(line.split(":")[-1].strip())
                except ValueError:
                    pass

    console.print()
    console.print(f"[bold]ClamAV parallel scan complete[/bold] ({n_jobs} jobs)")
    console.print(f"  Scanned files: {scanned_total}")
    if infected_total > 0:
        console.print(f"  [bold red]Infected files: {infected_total}[/bold red]")
        for out in outputs:
            for line in out.splitlines():
                if "FOUND" in line:
                    console.print(f"  [red]{line.strip()}[/red]")
    else:
        console.print("  [bold green]Infected files: 0[/bold green]")

    return scanned_total, infected_total


@scan_app.command("virus")
def scan_virus(
    quick: bool = typer.Option(False, "--quick", help="Scan common risk areas only (home, tmp, downloads)."),
    full: bool = typer.Option(False, "--full", help="Scan the entire filesystem (default if nothing specified)."),
    home: bool = typer.Option(False, "--home", help="Scan only home directories."),
    all_: bool = typer.Option(False, "--all", help="Scan the entire filesystem, including mounted drives."),
    single: bool = typer.Option(False, "--single", help="Run as one single clamscan process instead of splitting into parallel jobs."),
    jobs: int = typer.Option(None, "--jobs", "-j", help="Force a specific number of parallel jobs (overrides auto-detection)."),
    update: bool = typer.Option(True, "--update/--no-update", help="Update virus definitions first"),
):
    """Run a ClamAV scan, automatically parallelized based on your CPU/RAM (unless --single)."""
    modes_selected = sum([quick, full, home, all_])
    if modes_selected > 1:
        console.print("[bold red]Choose only one of --quick, --full, --home, --all.[/bold red]")
        raise typer.Exit(1)

    if quick:
        mode, paths = "quick", quick_scan_paths()
    elif home:
        mode, paths = "home", ["/home"]
    elif all_:
        mode, paths = "all", ["/"]
    else:
        # full is the default when nothing is specified
        mode, paths = "full", ["/"]

    if not ensure_tool("clamscan", "clamav"):
        raise typer.Exit(1)

    if update:
        update_virus_definitions()

    if single:
        run_clamscan_single(mode, paths)
    else:
        run_clamscan_parallel(mode, paths, forced_jobs=jobs)

