"""rudra bench — Hardware benchmarks, SSD speed, battery health & thermal monitoring."""

from __future__ import annotations

import concurrent.futures
import glob
import hashlib
import math
import os
import platform
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table

console = Console()

bench_app = typer.Typer(
    name="bench",
    help="⚡ Hardware benchmarks — SSD speed, battery health, thermals & CPU.",
    no_args_is_help=False,
)

BENCH_DIR = Path.home() / ".rudra" / "bench"


def _t():
    try:
        from rudra.theme import get_current_theme
        return get_current_theme()
    except Exception:
        from rudra.theme import ThemeConfig
        return ThemeConfig()


def _format_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.2f} {unit}"
        n /= 1024
    return f"{n:.2f} TB"


# ── Thermals ──────────────────────────────────────────────────────────────────

def get_thermal_data() -> list[dict]:
    """Retrieve temperature readings from hwmon and thermal_zone."""
    readings: list[dict] = []
    seen: set[str] = set()

    # 1. Check /sys/class/hwmon
    for h in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        name = "Sensor"
        name_path = Path(h) / "name"
        if name_path.exists():
            try:
                name = name_path.read_text().strip()
            except Exception:
                pass

        for input_file in sorted(glob.glob(f"{h}/temp*_input")):
            try:
                temp_c = int(Path(input_file).read_text().strip()) / 1000.0
                label_path = Path(input_file.replace("_input", "_label"))
                if label_path.exists():
                    label = label_path.read_text().strip()
                else:
                    label = Path(input_file).name.replace("_input", "")
                full_name = f"{name} ({label})" if name != label else name
                if full_name not in seen:
                    seen.add(full_name)
                    readings.append({"component": full_name, "temp": temp_c, "source": "hwmon"})
            except Exception:
                continue

    # 2. Check /sys/class/thermal/thermal_zone*
    for z in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
        try:
            type_path = Path(z) / "type"
            temp_path = Path(z) / "temp"
            if not (type_path.exists() and temp_path.exists()):
                continue
            z_type = type_path.read_text().strip()
            temp_c = int(temp_path.read_text().strip()) / 1000.0
            full_name = f"Zone {Path(z).name} ({z_type})"
            if full_name not in seen and z_type not in seen:
                seen.add(full_name)
                readings.append({"component": full_name, "temp": temp_c, "source": "thermal_zone"})
        except Exception:
            continue

    return readings


@bench_app.command(name="thermals")
@bench_app.command(name="temp")
def thermals_cmd():
    """Monitor hardware temperatures (CPU, GPU, NVMe SSD, WiFi)."""
    th = _t()
    readings = get_thermal_data()

    if not readings:
        console.print(f"[{th.warning}]No thermal sensors discovered on this system.[/{th.warning}]")
        return

    table = Table(
        title=f"[{th.table_header}]🌡 Hardware Thermal Sensors[/{th.table_header}]",
        border_style=th.panel_border,
        show_lines=True,
    )
    table.add_column("Component / Sensor", style=f"bold {th.primary}", min_width=25)
    table.add_column("Temperature", justify="right", width=14)
    table.add_column("Status", justify="center", width=12)

    for r in readings:
        temp = r["temp"]
        if temp < 55.0:
            status = f"[bold {th.success}]● Cool[/bold {th.success}]"
            temp_style = f"bold {th.success}"
        elif temp < 75.0:
            status = f"[bold {th.secondary}]● Normal[/bold {th.secondary}]"
            temp_style = f"bold {th.secondary}"
        elif temp < 85.0:
            status = f"[bold {th.warning}]▲ Warm[/bold {th.warning}]"
            temp_style = f"bold {th.warning}"
        else:
            status = f"[bold {th.error}]🔥 HOT[/bold {th.error}]"
            temp_style = f"bold {th.error}"

        table.add_row(r["component"], f"[{temp_style}]{temp:.1f} °C[/{temp_style}]", status)

    console.print(table)


# ── Battery Health ────────────────────────────────────────────────────────────

def get_battery_info() -> list[dict]:
    """Retrieve detailed battery health metrics from Linux sysfs or Windows."""
    batteries: list[dict] = []

    # Linux sysfs check
    for b_path in sorted(glob.glob("/sys/class/power_supply/BAT*")):
        uevent_file = Path(b_path) / "uevent"
        if not uevent_file.exists():
            continue

        data = {}
        for line in uevent_file.read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip()

        name = Path(b_path).name
        status = data.get("POWER_SUPPLY_STATUS", "Unknown")
        capacity = int(data.get("POWER_SUPPLY_CAPACITY", "0"))
        cycle_count = data.get("POWER_SUPPLY_CYCLE_COUNT", "—")
        tech = data.get("POWER_SUPPLY_TECHNOLOGY", "—")
        model = data.get("POWER_SUPPLY_MODEL_NAME", "—")
        manufacturer = data.get("POWER_SUPPLY_MANUFACTURER", "—")

        # Health computation: Energy full vs full design (or charge full vs full design)
        energy_full = float(data.get("POWER_SUPPLY_ENERGY_FULL", data.get("POWER_SUPPLY_CHARGE_FULL", "0")))
        energy_design = float(data.get("POWER_SUPPLY_ENERGY_FULL_DESIGN", data.get("POWER_SUPPLY_CHARGE_FULL_DESIGN", "0")))

        health_pct = (energy_full / energy_design * 100.0) if energy_design > 0 else None

        voltage_u = float(data.get("POWER_SUPPLY_VOLTAGE_NOW", "0"))
        power_u = float(data.get("POWER_SUPPLY_POWER_NOW", data.get("POWER_SUPPLY_CURRENT_NOW", "0")))

        batteries.append({
            "name": name,
            "status": status,
            "capacity": capacity,
            "health": health_pct,
            "cycles": cycle_count,
            "technology": tech,
            "model": model,
            "manufacturer": manufacturer,
            "energy_full_wh": (energy_full / 1_000_000.0) if energy_full else None,
            "energy_design_wh": (energy_design / 1_000_000.0) if energy_design else None,
            "voltage_v": (voltage_u / 1_000_000.0) if voltage_u else None,
            "power_w": (power_u / 1_000_000.0) if power_u else None,
        })

    return batteries


@bench_app.command(name="battery")
@bench_app.command(name="bat")
def battery_cmd():
    """Check battery health, capacity, cycle count and degradation status."""
    th = _t()
    bats = get_battery_info()

    if not bats:
        console.print(f"[{th.warning}]No battery detected (Desktop system or AC-only power).[/{th.warning}]")
        return

    for b in bats:
        health_str = f"{b['health']:.1f}%" if b["health"] is not None else "Unknown"
        health_color = (
            th.success if (b["health"] and b["health"] >= 80)
            else th.warning if (b["health"] and b["health"] >= 60)
            else th.error
        )

        v_str = f"{b['voltage_v']:.2f} V" if b['voltage_v'] else "—"
        content = (
            f"[bold]Status:[/bold]         {b['status']}\n"
            f"[bold]Charge Level:[/bold]   {b['capacity']}%\n"
            f"[bold]Health Rating:[/bold]  [bold {health_color}]{health_str}[/bold {health_color}] "
            f"({b['energy_full_wh']:.1f} Wh remaining / {b['energy_design_wh']:.1f} Wh design)\n"
            f"[bold]Cycle Count:[/bold]    {b['cycles']}\n"
            f"[bold]Technology:[/bold]     {b['technology']}\n"
            f"[bold]Model / Maker:[/bold]  {b['manufacturer']} {b['model']}\n"
            f"[bold]Voltage:[/bold]        {v_str}"
        )

        console.print(
            Panel(
                content,
                title=f"[{th.primary}]🔋 Battery Health — {b['name']}[/{th.primary}]",
                border_style=th.panel_border,
            )
        )


# ── SSD / Disk Benchmark ──────────────────────────────────────────────────────

def _benchmark_disk(size_mb: int = 128) -> dict:
    """Benchmark sequential write, sequential read, and random 4K IOPS."""
    BENCH_DIR.mkdir(parents=True, exist_ok=True)
    bench_file = BENCH_DIR / "bench_test.tmp"

    total_bytes = size_mb * 1024 * 1024
    chunk_size = 1024 * 1024  # 1MB chunks
    data_chunk = os.urandom(chunk_size)

    # 1. Sequential Write
    start_w = time.perf_counter()
    with open(bench_file, "wb") as f:
        for _ in range(size_mb):
            f.write(data_chunk)
        f.flush()
        os.fsync(f.fileno())
    write_time = time.perf_counter() - start_w
    write_speed_mb = size_mb / write_time

    # 2. Sequential Read
    start_r = time.perf_counter()
    with open(bench_file, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
    read_time = time.perf_counter() - start_r
    read_speed_mb = size_mb / read_time

    # 3. Random 4K IOPS (1000 operations)
    num_ops = 1000
    block_4k = b"X" * 4096
    max_offset = max(0, total_bytes - 4096)

    start_rand = time.perf_counter()
    with open(bench_file, "r+b") as f:
        for _ in range(num_ops):
            offset = random.randint(0, max_offset // 4096) * 4096
            f.seek(offset)
            f.write(block_4k)
        f.flush()
        os.fsync(f.fileno())
    rand_time = time.perf_counter() - start_rand
    iops = num_ops / rand_time

    # Clean up
    bench_file.unlink(missing_ok=True)

    return {
        "size_mb": size_mb,
        "write_mb_s": write_speed_mb,
        "read_mb_s": read_speed_mb,
        "iops_4k": iops,
        "path": str(BENCH_DIR),
    }


@bench_app.command(name="disk")
@bench_app.command(name="ssd")
@bench_app.command(name="io")
def disk_cmd(
    size_mb: Annotated[int, typer.Option("--size", "-s", help="Benchmark file size in MB.")] = 128,
):
    """Benchmark disk / SSD sequential read/write speed and 4KB random IOPS."""
    th = _t()
    console.print(f"[{th.primary}]⚡ Running disk benchmark ({size_mb} MB) at {BENCH_DIR}...[/{th.primary}]")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn(),
        console=console,
        transient=True,
    ) as progress:
        progress.add_task(description="Measuring sequential write, read & 4K IOPS...", total=None)
        res = _benchmark_disk(size_mb=size_mb)

    table = Table(
        title=f"[{th.table_header}]💾 Disk / SSD Benchmark Results[/{th.table_header}]",
        border_style=th.panel_border,
        show_lines=True,
    )
    table.add_column("Metric", style=f"bold {th.primary}")
    table.add_column("Result", style=f"bold {th.accent}", justify="right")
    table.add_column("Rating", justify="center")

    w = res["write_mb_s"]
    r = res["read_mb_s"]
    iops = res["iops_4k"]

    w_rating = "🚀 Ultra NVMe" if w > 1000 else "⚡ Fast SSD" if w > 400 else "✓ Good SATA" if w > 150 else "🐢 Slow"
    r_rating = "🚀 Ultra NVMe" if r > 1000 else "⚡ Fast SSD" if r > 400 else "✓ Good SATA" if r > 200 else "🐢 Slow"
    iops_rating = "🚀 Excellent" if iops > 10000 else "⚡ Fast" if iops > 3000 else "✓ Average"

    table.add_row("Sequential Write", f"{w:.1f} MB/s", w_rating)
    table.add_row("Sequential Read", f"{r:.1f} MB/s", r_rating)
    table.add_row("Random 4KB IOPS", f"{iops:,.0f} IOPS", iops_rating)

    console.print(table)


# ── CPU Benchmark ─────────────────────────────────────────────────────────────

def _cpu_worker(iterations: int) -> int:
    h = hashlib.sha256()
    count = 0
    for i in range(iterations):
        h.update(str(i).encode())
        count += 1
    return count


def _benchmark_cpu() -> dict:
    cpu_count = os.cpu_count() or 1
    iters_single = 800_000
    iters_multi = 400_000

    # Single-core
    start_s = time.perf_counter()
    _cpu_worker(iters_single)
    single_time = time.perf_counter() - start_s
    single_score = int(iters_single / single_time / 1000.0)

    # Multi-core
    start_m = time.perf_counter()
    with concurrent.futures.ProcessPoolExecutor(max_workers=cpu_count) as executor:
        futures = [executor.submit(_cpu_worker, iters_multi) for _ in range(cpu_count)]
        concurrent.futures.wait(futures)
    multi_time = time.perf_counter() - start_m
    multi_score = int((iters_multi * cpu_count) / multi_time / 1000.0)

    return {
        "cores": cpu_count,
        "single_score": single_score,
        "multi_score": multi_score,
        "single_time": single_time,
        "multi_time": multi_time,
    }


@bench_app.command(name="cpu")
def cpu_cmd():
    """Benchmark CPU single-thread and multi-thread hashing throughput."""
    th = _t()
    cpu_count = os.cpu_count() or 1
    console.print(f"[{th.primary}]⚡ Benchmarking CPU ({cpu_count} logical cores)...[/{th.primary}]")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        TimeElapsedColumn(),
        console=console,
        transient=True,
    ) as progress:
        progress.add_task(description="Running single-thread & multi-thread stress tests...", total=None)
        res = _benchmark_cpu()

    table = Table(
        title=f"[{th.table_header}]⚙ CPU Performance Score ({res['cores']} Cores)[/{th.table_header}]",
        border_style=th.panel_border,
        show_lines=True,
    )
    table.add_column("Test", style=f"bold {th.primary}")
    table.add_column("Score (kOps/sec)", style=f"bold {th.accent}", justify="right")
    table.add_column("Elapsed Time", justify="right")

    table.add_row("Single-Core (SHA-256)", f"{res['single_score']:,}", f"{res['single_time']:.2f}s")
    table.add_row(f"Multi-Core ({res['cores']} Cores)", f"{res['multi_score']:,}", f"{res['multi_time']:.2f}s")

    console.print(table)


# ── Full Suite ────────────────────────────────────────────────────────────────

@bench_app.callback(invoke_without_command=True)
def bench_default(ctx: typer.Context):
    """If invoked without subcommand ('rudra bench'), run comprehensive benchmark suite."""
    if ctx.invoked_subcommand is None:
        run_all_cmd()


@bench_app.command(name="all")
def run_all_cmd():
    """Run full system benchmark: SSD, thermals, battery, and CPU."""
    th = _t()
    console.print(f"\n[bold {th.primary}]🔱 Rudra System Hardware Benchmark Suite[/bold {th.primary}]\n")

    # 1. Thermals
    console.print(f"[bold {th.secondary}]1. Thermals & Sensors[/bold {th.secondary}]")
    thermals_cmd()
    console.print()

    # 2. Battery
    console.print(f"[bold {th.secondary}]2. Battery Health & Degradation[/bold {th.secondary}]")
    battery_cmd()
    console.print()

    # 3. CPU
    console.print(f"[bold {th.secondary}]3. CPU Throughput[/bold {th.secondary}]")
    cpu_cmd()
    console.print()

    # 4. Disk
    console.print(f"[bold {th.secondary}]4. Storage / SSD Performance[/bold {th.secondary}]")
    disk_cmd(size_mb=64)
    console.print()
