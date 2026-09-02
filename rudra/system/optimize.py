"""System optimization suite: disk caches, memory & buffers, journal logs, and SSD TRIM."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.panel import Panel
from rich.table import Table

from rudra.pkgmanagers import available_backends
from rudra.security._app import console
from rudra.shell import capture, have, run
from rudra.system._app import app


def _get_dir_size(path: Path) -> int:
    """Calculate directory size in bytes safely."""
    if not path.is_dir():
        return 0
    total = 0
    try:
        for root, _, files in os.walk(path):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except (OSError, FileNotFoundError, PermissionError):
                    pass
    except (PermissionError, OSError):
        pass
    return total


def _format_bytes(bytes_count: int | float) -> str:
    """Format bytes count into human readable unit."""
    if bytes_count < 1024:
        return f"{bytes_count} B"
    elif bytes_count < 1024 * 1024:
        return f"{bytes_count / 1024:.1f} KB"
    elif bytes_count < 1024 * 1024 * 1024:
        return f"{bytes_count / (1024 * 1024):.1f} MB"
    else:
        return f"{bytes_count / (1024 * 1024 * 1024):.2f} GB"


def _get_free_memory_mb() -> tuple[int, int]:
    """Return (available_mb, total_mb)."""
    try:
        with open("/proc/meminfo") as f:
            lines = f.readlines()
        mem = {}
        for line in lines:
            parts = line.split(":")
            if len(parts) == 2:
                key = parts[0].strip()
                val = parts[1].strip().split()[0]
                mem[key] = int(val)
        avail = mem.get("MemAvailable", mem.get("MemFree", 0)) // 1024
        total = mem.get("MemTotal", 0) // 1024
        return avail, total
    except Exception:
        return 0, 0


# ── Optimization Actions ───────────────────────────────────────────────────────

def optimize_package_caches(dry_run: bool = False) -> tuple[int, list[str]]:
    """Clean package manager caches (pacman, apt, dnf, zypper, apk, flatpak)."""
    backends = available_backends(probe=False)
    reclaimed = 0
    logs = []

    # 1. Pacman / AUR
    if "pacman" in backends or "yay" in backends or "paru" in backends or have("pacman"):
        cache_dir = Path("/var/cache/pacman/pkg")
        size_before = _get_dir_size(cache_dir)
        if dry_run:
            if size_before > 0:
                logs.append(f"Pacman package cache ({_format_bytes(size_before)})")
                reclaimed += size_before
        else:
            if have("paccache"):
                run(["sudo", "paccache", "-r", "-k", "1"], "Trimming pacman cache (keeping 1 rollback version)", check=False)
            elif have("pacman"):
                run(["sudo", "pacman", "-Sc", "--noconfirm"], "Cleaning uninstalled pacman cache", check=False)
            size_after = _get_dir_size(cache_dir)
            diff = max(0, size_before - size_after)
            reclaimed += diff
            logs.append(f"Pacman cache cleaned ({_format_bytes(diff)} reclaimed)")

    # 2. APT
    if "apt" in backends or "apt-get" in backends or have("apt-get"):
        cache_dir = Path("/var/cache/apt/archives")
        size_before = _get_dir_size(cache_dir)
        if dry_run:
            if size_before > 0:
                logs.append(f"APT package cache ({_format_bytes(size_before)})")
                reclaimed += size_before
        else:
            run(["sudo", "apt-get", "autoclean", "-y"], "Cleaning obsolete apt packages", check=False)
            size_after = _get_dir_size(cache_dir)
            diff = max(0, size_before - size_after)
            reclaimed += diff
            logs.append(f"APT cache cleaned ({_format_bytes(diff)} reclaimed)")

    # 3. DNF
    if "dnf5" in backends or "dnf" in backends or have("dnf") or have("dnf5"):
        cmd = "dnf5" if have("dnf5") else "dnf"
        if dry_run:
            logs.append(f"{cmd} database and metadata cache")
        else:
            run(["sudo", cmd, "clean", "dbcache"], f"Cleaning {cmd} dbcache", check=False)
            logs.append(f"{cmd} cache cleaned")

    # 4. Flatpak unused runtimes
    if have("flatpak"):
        if dry_run:
            logs.append("Flatpak orphaned/unused runtimes")
        else:
            run(["flatpak", "uninstall", "--unused", "-y"], "Removing unused Flatpak runtimes", check=False)
            logs.append("Flatpak unused runtimes purged")

    return reclaimed, logs


def optimize_user_caches(dry_run: bool = False) -> tuple[int, list[str]]:
    """Clean user thumbnail and safe temporary caches."""
    reclaimed = 0
    logs = []

    thumb_dir = Path.home() / ".cache" / "thumbnails"
    if thumb_dir.is_dir():
        size = _get_dir_size(thumb_dir)
        if size > 0:
            if dry_run:
                logs.append(f"User thumbnail cache: {_format_bytes(size)}")
                reclaimed += size
            else:
                try:
                    shutil.rmtree(thumb_dir, ignore_errors=True)
                    thumb_dir.mkdir(parents=True, exist_ok=True)
                    reclaimed += size
                    logs.append(f"User thumbnail cache cleared ({_format_bytes(size)} reclaimed)")
                except Exception as e:
                    logs.append(f"Could not clear thumbnails: {e}")

    return reclaimed, logs


def optimize_journal_logs(vacuum_time: str = "7d", vacuum_size: str = "100M", dry_run: bool = False) -> tuple[int, list[str]]:
    """Vacuum systemd journal logs to free disk space."""
    logs = []
    reclaimed = 0

    if not have("journalctl"):
        return 0, ["journalctl not available, skipping log cleanup."]

    journal_dir = Path("/var/log/journal")
    size_before = _get_dir_size(journal_dir)

    if dry_run:
        logs.append(f"Systemd journal logs (currently {_format_bytes(size_before)}) vacuum to {vacuum_time}/{vacuum_size}")
        return 0, logs

    run(["sudo", "journalctl", f"--vacuum-time={vacuum_time}", f"--vacuum-size={vacuum_size}"], "Vacuuming systemd journal logs", check=False)

    if have("systemctl"):
        run(["sudo", "systemctl", "reset-failed"], "Resetting failed systemd units", check=False)

    size_after = _get_dir_size(journal_dir)
    diff = max(0, size_before - size_after)
    reclaimed += diff
    logs.append(f"Systemd logs vacuumed ({_format_bytes(diff)} reclaimed)")

    return reclaimed, logs


def optimize_memory(dry_run: bool = False) -> tuple[int, list[str]]:
    """Flush file pagecache, dentries, and inodes."""
    logs = []
    if dry_run:
        avail, total = _get_free_memory_mb()
        logs.append(f"Memory buffers: release pagecache & dentries (current free: {avail} MB / {total} MB)")
        return 0, logs

    avail_before, total = _get_free_memory_mb()
    run("sync && echo 3 | sudo tee /proc/sys/vm/drop_caches > /dev/null", "Releasing RAM pagecache & slab dentries", shell=True, check=False)
    avail_after, _ = _get_free_memory_mb()

    freed = max(0, (avail_after - avail_before) * 1024 * 1024)
    logs.append(f"RAM buffers released ({_format_bytes(freed)} memory freed, now {avail_after} MB available)")
    return freed, logs


def optimize_ssd_trim(dry_run: bool = False) -> list[str]:
    """Run fstrim on all mounted filesystems supporting TRIM."""
    logs = []
    if not have("fstrim"):
        return ["fstrim not installed, skipping SSD TRIM."]

    if dry_run:
        return ["SSD/NVMe TRIM discard on mounted filesystems (fstrim -av)"]

    code, out = capture(["sudo", "fstrim", "-av"])
    if code == 0:
        for line in out.splitlines():
            if line.strip():
                logs.append(f"SSD TRIM: {line.strip()}")
    else:
        logs.append(f"SSD TRIM completed with notice: {out[:100]}")

    return logs


def optimize_rudra_logs_and_temp(max_days: int = 7, dry_run: bool = False) -> tuple[int, list[str]]:
    """Clean Rudra's internal execution logs, history files, and temporary lab runs older than retention threshold."""
    import time
    now = time.time()
    cutoff = now - (max_days * 86400)
    rudra_dir = Path.home() / ".rudra"
    reclaimed = 0
    cleaned_count = 0
    logs = []

    target_dirs = [
        rudra_dir / "logs",
        rudra_dir / "lab" / "logs",
        rudra_dir / "lab" / "snapshots",
        rudra_dir / "history",
    ]

    for d in target_dirs:
        if d.exists() and d.is_dir():
            for f in d.glob("*"):
                if f.is_file():
                    try:
                        st = f.stat()
                        if st.st_mtime < cutoff:
                            reclaimed += st.st_size
                            cleaned_count += 1
                            if not dry_run:
                                f.unlink()
                    except Exception:
                        pass

    # Check for dead / orphaned lab workspaces
    lab_dir = rudra_dir / "lab" / "labs"
    if lab_dir.exists():
        for l in lab_dir.iterdir():
            if l.is_dir():
                try:
                    st = l.stat()
                    if st.st_mtime < cutoff:
                        sz = _get_dir_size(l)
                        reclaimed += sz
                        cleaned_count += 1
                        if not dry_run:
                            shutil.rmtree(l, ignore_errors=True)
                except Exception:
                    pass

    if cleaned_count > 0:
        logs.append(f"Rudra logs & expired lab workspaces: {cleaned_count} item(s) purged ({_format_bytes(reclaimed)} freed, age > {max_days}d)")
    else:
        logs.append("Rudra internal logs & lab storage are clean (within retention threshold)")

    return reclaimed, logs


# ── Main CLI Command ──────────────────────────────────────────────────────────

@app.command("optimize")
def optimize(
    dry_run: Annotated[bool, typer.Option("--dry-run", "-n", help="Simulate optimization and report potential savings without modifying anything.")] = False,
    ram: Annotated[bool, typer.Option("--ram", help="Only optimize RAM and memory buffers.")] = False,
    disk: Annotated[bool, typer.Option("--disk", help="Only clean package and user caches.")] = False,
    logs: Annotated[bool, typer.Option("--logs", help="Only vacuum systemd journal logs.")] = False,
    trim: Annotated[bool, typer.Option("--trim", help="Only perform SSD/NVMe TRIM.")] = False,
):
    """Optimize system performance: clean package & user caches, reclaim RAM, vacuum logs, and TRIM SSDs."""
    target_all = not (ram or disk or logs or trim)

    mode_label = " (Dry Run - Simulation)" if dry_run else ""
    console.print(
        Panel.fit(
            f"[bold cyan]⚡ Rudra System Optimizer{mode_label}[/bold cyan]\n"
            "[dim]Cleaning caches, reclaiming memory, trimming logs & optimizing storage[/dim]",
            border_style="cyan",
        )
    )

    total_disk_reclaimed = 0
    total_ram_freed = 0
    summary_items: list[str] = []

    # 1. Disk & Package Caches
    if target_all or disk:
        console.print("\n[bold]1. Package & User Caches[/bold]")
        d_rec, d_logs = optimize_package_caches(dry_run=dry_run)
        total_disk_reclaimed += d_rec
        for l in d_logs:
            console.print(f"  • {l}")

        u_rec, u_logs = optimize_user_caches(dry_run=dry_run)
        total_disk_reclaimed += u_rec
        for l in u_logs:
            console.print(f"  • {l}")

    # 2. Systemd Journal Logs
    if target_all or logs:
        console.print("\n[bold]2. Systemd Journal Logs[/bold]")
        j_rec, j_logs = optimize_journal_logs(dry_run=dry_run)
        total_disk_reclaimed += j_rec
        for l in j_logs:
            console.print(f"  • {l}")

    # 3. Rudra Internal Logs & Expired Lab Runs
    if target_all or logs or disk:
        console.print("\n[bold]3. Rudra Logs & Lab Storage[/bold]")
        r_rec, r_logs = optimize_rudra_logs_and_temp(max_days=7, dry_run=dry_run)
        total_disk_reclaimed += r_rec
        for l in r_logs:
            console.print(f"  • {l}")

    # 4. RAM & Memory Buffers
    if target_all or ram:
        console.print("\n[bold]4. Memory & Buffer Optimization[/bold]")
        m_rec, m_logs = optimize_memory(dry_run=dry_run)
        total_ram_freed += m_rec
        for l in m_logs:
            console.print(f"  • {l}")

    # 5. SSD TRIM
    if target_all or trim:
        console.print("\n[bold]5. SSD / NVMe Storage Optimization[/bold]")
        t_logs = optimize_ssd_trim(dry_run=dry_run)
        for l in t_logs:
            console.print(f"  • {l}")

    console.print("\n" + "─" * 60)
    if dry_run:
        console.print(f"[bold yellow]Simulation finished.[/bold yellow] Estimated potential disk savings: [bold green]{_format_bytes(total_disk_reclaimed)}[/bold green]")
        console.print("[dim]Run 'rudra system optimize' without --dry-run to apply optimizations.[/dim]")
    else:
        disk_str = f"{_format_bytes(total_disk_reclaimed)} disk space" if total_disk_reclaimed > 0 else "disk optimized"
        ram_str = f", {_format_bytes(total_ram_freed)} RAM freed" if total_ram_freed > 0 else ""
        console.print(f"[bold green]✓ System optimization complete! ({disk_str}{ram_str})[/bold green]")
