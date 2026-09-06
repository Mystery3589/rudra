"""rudra net — Port inspector, port killer, and network speed test."""

from __future__ import annotations

import re
import shutil
import socket
import subprocess
import time
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()

net_app = typer.Typer(
    name="net",
    help="🌐 Network tools — ports, port killer, speed test.",
    no_args_is_help=True,
)


def _t():
    try:
        from rudra.theme import get_current_theme
        return get_current_theme()
    except Exception:
        from rudra.theme import ThemeConfig
        return ThemeConfig()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _run(cmd: list[str]) -> tuple[int, str, str]:
    """Run command, return (returncode, stdout, stderr)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr
    except FileNotFoundError:
        return 127, "", f"Command not found: {cmd[0]}"


def _get_listening_ports() -> list[dict]:
    """Return list of dicts: port, proto, pid, process, addr."""
    rows = []

    # Try ss first (modern), then netstat (legacy fallback)
    if shutil.which("ss"):
        _, out, _ = _run(["ss", "-tlnup"])
        # ss output: Netid State Recv-Q Send-Q Local Address:Port Peer Address:Port Process
        for line in out.splitlines()[1:]:
            parts = line.split()
            if len(parts) < 5:
                continue
            proto = parts[0]
            local = parts[4]  # e.g. 0.0.0.0:22 or [::]:80
            # Extract port
            m = re.search(r":(\d+)$", local)
            if not m:
                continue
            port = int(m.group(1))
            addr = local.rsplit(":", 1)[0]
            # Extract pid/process from last field: users:(("sshd",pid=1234,fd=3))
            pid = "?"
            proc = "?"
            if "users:" in line:
                pm = re.search(r'"([^"]+)",pid=(\d+)', line)
                if pm:
                    proc = pm.group(1)
                    pid = pm.group(2)
            rows.append({"proto": proto, "port": port, "addr": addr, "pid": pid, "process": proc})
    elif shutil.which("netstat"):
        _, out, _ = _run(["netstat", "-tlnup"])
        for line in out.splitlines():
            parts = line.split()
            if len(parts) < 7 or parts[0] not in ("tcp", "tcp6", "udp", "udp6"):
                continue
            local = parts[3]
            m = re.search(r":(\d+)$", local)
            if not m:
                continue
            port = int(m.group(1))
            addr = local.rsplit(":", 1)[0]
            pid_prog = parts[6] if len(parts) > 6 else "-/-"
            pid, proc = (pid_prog.split("/") + ["?"])[:2]
            rows.append({"proto": parts[0], "port": port, "addr": addr, "pid": pid, "process": proc})

    return sorted(rows, key=lambda r: r["port"])


def _pid_on_port(port: int) -> list[int]:
    """Return list of PIDs listening on port."""
    pids: set[int] = set()
    if shutil.which("ss"):
        _, out, _ = _run(["ss", "-tlnup", f"sport = :{port}"])
        for m in re.finditer(r"pid=(\d+)", out):
            pids.add(int(m.group(1)))
    if shutil.which("lsof"):
        _, out, _ = _run(["lsof", "-ti", f":{port}"])
        for line in out.splitlines():
            try:
                pids.add(int(line.strip()))
            except ValueError:
                pass
    if shutil.which("fuser"):
        _, out, _ = _run(["fuser", f"{port}/tcp"])
        for pid_str in out.split():
            try:
                pids.add(int(pid_str.strip()))
            except ValueError:
                pass
    return list(pids)


def _format_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.2f} {unit}"
        n /= 1024
    return f"{n:.2f} TB"


# ── Commands ──────────────────────────────────────────────────────────────────

@net_app.command(name="ports")
@net_app.command(name="ls")
def ports_cmd(
    filter_port: Annotated[Optional[int], typer.Argument(help="Filter to a specific port number.")] = None,
    proto: Annotated[Optional[str], typer.Option("--proto", "-p", help="Filter by protocol (tcp/udp).")] = None,
):
    """List all listening network ports with their owning processes."""
    th = _t()
    rows = _get_listening_ports()

    if filter_port is not None:
        rows = [r for r in rows if r["port"] == filter_port]
    if proto:
        rows = [r for r in rows if proto.lower() in r["proto"].lower()]

    if not rows:
        console.print(f"[{th.warning}]No listening ports found matching your filter.[/{th.warning}]")
        raise typer.Exit(0)

    table = Table(
        title=f"[{th.table_header}]🔌 Listening Ports ({len(rows)})[/{th.table_header}]",
        border_style=th.panel_border,
        show_lines=True,
    )
    table.add_column("Port", style=f"bold {th.accent}", justify="right", width=7)
    table.add_column("Proto", style=th.secondary, width=6)
    table.add_column("Address", style="dim", width=18)
    table.add_column("PID", justify="center", width=7)
    table.add_column("Process", style=f"bold {th.primary}")

    for r in rows:
        table.add_row(str(r["port"]), r["proto"], r["addr"], str(r["pid"]), r["process"])

    console.print(table)
    console.print(f"[{th.dim}]Tip: rudra net kill <port> — terminate process on a port[/{th.dim}]")


@net_app.command(name="kill")
@net_app.command(name="kill-port")
def kill_port_cmd(
    port: Annotated[int, typer.Argument(help="Port number whose owning process to kill.")],
    force: Annotated[bool, typer.Option("--force", "-f", help="Send SIGKILL instead of SIGTERM.")] = False,
):
    """Kill the process listening on a given port."""
    th = _t()
    pids = _pid_on_port(port)
    if not pids:
        console.print(f"[{th.warning}]No process found listening on port {port}.[/{th.warning}]")
        raise typer.Exit(1)

    sig = "-9" if force else "-15"
    killed = []
    for pid in pids:
        rc, _, err = _run(["kill", sig, str(pid)])
        if rc == 0:
            killed.append(pid)
            console.print(f"[bold {th.success}]✓ Killed PID {pid} on port {port} ({'SIGKILL' if force else 'SIGTERM'})[/bold {th.success}]")
        else:
            console.print(f"[{th.warning}]  sudo required to kill PID {pid} — retrying with sudo...[/{th.warning}]")
            rc2, _, _ = _run(["sudo", "kill", sig, str(pid)])
            if rc2 == 0:
                killed.append(pid)
                console.print(f"[bold {th.success}]  ✓ Killed PID {pid} (via sudo)[/bold {th.success}]")
            else:
                console.print(f"[bold {th.error}]  ✖ Failed to kill PID {pid}: {err.strip()}[/bold {th.error}]")

    if not killed:
        raise typer.Exit(1)


@net_app.command(name="speed")
@net_app.command(name="speedtest")
def speed_cmd(
    simple: Annotated[bool, typer.Option("--simple", "-s", help="Print just download/upload numbers.")] = False,
):
    """Run a network speed test (download, upload, ping)."""
    th = _t()

    # ── Try speedtest-cli ──────────────────────────────────────────────────
    if shutil.which("speedtest") or shutil.which("speedtest-cli"):
        binary = shutil.which("speedtest") or shutil.which("speedtest-cli")
        console.print(f"[{th.primary}]⚡ Running speed test via {binary}...[/{th.primary}]")
        rc, out, err = _run([binary, "--simple" if simple else "--no-upload"])
        if rc == 0:
            console.print(Panel(out.strip(), title=f"[{th.primary}]📡 Speed Test Results[/{th.primary}]", border_style=th.panel_border))
            return
        console.print(f"[{th.warning}]speedtest-cli failed, falling back to manual test...[/{th.warning}]")

    # ── Manual HTTP download benchmark ────────────────────────────────────
    console.print(f"[{th.primary}]⚡ Running manual HTTP download benchmark...[/{th.primary}]")
    test_url = "http://speedtest.tele2.net/10MB.zip"
    try:
        import urllib.request
        chunk_size = 65536
        total = 0
        start = time.perf_counter()
        with urllib.request.urlopen(test_url, timeout=20) as resp:  # type: ignore[arg-type]
            while True:
                chunk = resp.read(chunk_size)
                if not chunk:
                    break
                total += len(chunk)
        elapsed = time.perf_counter() - start
        speed_bps = total / elapsed
        console.print(
            Panel(
                f"[bold]Downloaded:[/bold]  {_format_bytes(float(total))}\n"
                f"[bold]Time:[/bold]        {elapsed:.2f}s\n"
                f"[bold]Speed:[/bold]       [bold {th.accent}]{_format_bytes(speed_bps)}/s[/bold {th.accent}]  "
                f"({speed_bps * 8 / 1e6:.1f} Mbps)",
                title=f"[{th.primary}]📡 Download Speed[/{th.primary}]",
                border_style=th.panel_border,
            )
        )
        console.print(f"[{th.dim}]Tip: Install speedtest-cli for full upload & ping measurement.[/{th.dim}]")
    except Exception as exc:
        console.print(f"[bold {th.error}]✖ Speed test failed: {exc}[/bold {th.error}]")
        console.print(f"[{th.dim}]Install speedtest-cli: rudra install python3-speedtest-cli[/{th.dim}]")
        raise typer.Exit(1)


@net_app.command(name="ping")
def ping_cmd(
    host: Annotated[str, typer.Argument(help="Host or IP to ping.")] = "8.8.8.8",
    count: Annotated[int, typer.Option("-c", help="Number of pings.")] = 4,
):
    """Ping a host and show latency stats."""
    th = _t()
    if not shutil.which("ping"):
        console.print(f"[bold {th.error}]ping not available on this system.[/bold {th.error}]")
        raise typer.Exit(1)
    console.print(f"[{th.primary}]📡 Pinging {host} × {count}...[/{th.primary}]")
    rc, out, err = _run(["ping", "-c", str(count), host])
    if rc == 0:
        console.print(Panel(out.strip(), title=f"[{th.primary}]📡 Ping → {host}[/{th.primary}]", border_style=th.panel_border))
    else:
        console.print(f"[bold {th.error}]✖ {err.strip() or out.strip()}[/bold {th.error}]")
        raise typer.Exit(1)


@net_app.command(name="check")
def check_cmd():
    """Quick internet connectivity check."""
    th = _t()
    hosts = [("Google DNS", "8.8.8.8", 53), ("Cloudflare DNS", "1.1.1.1", 53), ("GitHub", "github.com", 443)]
    table = Table(
        title=f"[{th.table_header}]🌐 Connectivity Check[/{th.table_header}]",
        border_style=th.panel_border,
    )
    table.add_column("Host", style="bold")
    table.add_column("Status", justify="center")
    table.add_column("Latency", justify="right")

    for name, host, port in hosts:
        try:
            start = time.perf_counter()
            sock = socket.create_connection((host, port), timeout=3)
            sock.close()
            ms = (time.perf_counter() - start) * 1000
            table.add_row(name, f"[bold {th.success}]● Online[/bold {th.success}]", f"{ms:.1f} ms")
        except Exception:
            table.add_row(name, f"[bold {th.error}]✖ Offline[/bold {th.error}]", "—")

    console.print(table)
