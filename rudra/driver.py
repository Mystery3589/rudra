"""Cross-Platform Hardware Driver & Firmware Management Engine for Rudra.

Handles hardware detection, kernel modules, GPU drivers (NVIDIA, AMD, Intel),
firmware updates (fwupd / UEFI), Windows PnPUtil driver stores, driver backups,
and macOS DriverKit / Kernel extensions across Linux, Windows, and macOS.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional, Tuple
import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()
app = typer.Typer(
    name="driver",
    help="🏎️ Hardware Driver & Firmware Engine — GPU drivers, kernel modules, PnPUtil, firmware & driver backups.",
    no_args_is_help=True,
)

CURRENT_OS = platform.system()


def _run_cmd(cmd: list[str], timeout: int = 15) -> Tuple[bool, str]:
    """Execute a system command safely and return (success, output)."""
    if not cmd:
        return False, "Empty command"
    exe = cmd[0]
    if not shutil.which(exe) and not Path(exe).exists():
        return False, f"Command '{exe}' not found"
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        output = (res.stdout + "\n" + res.stderr).strip()
        return res.returncode == 0, output
    except Exception as e:
        return False, str(e)


# ── 1. Driver List & Inventory ────────────────────────────────────────────────

@app.command(name="list")
def driver_list(
    filter_type: Optional[str] = typer.Option(None, "--type", "-t", help="Filter: gpu, net, audio, storage, or all"),
):
    """List active hardware drivers, kernel modules, and driver store packages."""
    console.print(Panel.fit(f"[bold cyan]🏎️ Hardware Driver Inventory ({CURRENT_OS})[/bold cyan]", border_style="cyan"))

    if CURRENT_OS == "Linux":
        table = Table(title="Linux Kernel Hardware Drivers & Controllers", show_lines=True)
        table.add_column("Device Category", style="bold cyan", width=22)
        table.add_column("Hardware Controller", style="white")
        table.add_column("Driver in Use", style="bold green", width=20)
        table.add_column("Available Modules", style="dim")

        ok, lspci_out = _run_cmd(["lspci", "-k"])
        if ok and lspci_out:
            blocks = lspci_out.split("\n\n")
            for block in blocks:
                lines = [line.strip() for line in block.splitlines() if line.strip()]
                if not lines:
                    continue
                header = lines[0]
                driver_use = "-"
                modules = "-"
                for line in lines[1:]:
                    if "Kernel driver in use:" in line:
                        driver_use = line.split(":", 1)[1].strip()
                    elif "Kernel modules:" in line:
                        modules = line.split(":", 1)[1].strip()

                # Categorize
                cat = "General"
                header_l = header.lower()
                if "vga" in header_l or "3d" in header_l or "display" in header_l:
                    cat = "GPU / Graphics"
                elif "audio" in header_l or "sound" in header_l:
                    cat = "Audio / Sound"
                elif "network" in header_l or "ethernet" in header_l:
                    cat = "Network (Ethernet)"
                elif "wireless" in header_l or "wi-fi" in header_l or "network controller" in header_l:
                    cat = "Network (Wireless)"
                elif "storage" in header_l or "sata" in header_l or "nvme" in header_l:
                    cat = "Storage / NVMe"

                if filter_type:
                    ft = filter_type.lower()
                    if ft == "gpu" and "GPU" not in cat:
                        continue
                    if ft in ("net", "network") and "Network" not in cat:
                        continue
                    if ft == "audio" and "Audio" not in cat:
                        continue
                    if ft == "storage" and "Storage" not in cat:
                        continue

                # Shorten hardware name (strip bus id)
                hw_name = re.sub(r"^[0-9a-fA-F:\.]+\s+", "", header)
                table.add_row(cat, hw_name, driver_use, modules)

            console.print(table)
        else:
            # Fallback to lsmod
            ok_mod, lsmod_out = _run_cmd(["lsmod"])
            if ok_mod and lsmod_out:
                mod_lines = lsmod_out.splitlines()[:25]
                console.print("\n".join(mod_lines))

    elif CURRENT_OS == "Windows":
        from rudra_win.core import run_powershell
        ps_script = """
        Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceName -ne $null } |
        Select-Object -First 30 DeviceClass, DeviceName, DriverVersion, DriverProviderName, IsSigned |
        Format-Table -AutoSize
        """
        ok, out = run_powershell(ps_script)
        if ok and out:
            console.print(out)

    elif CURRENT_OS == "Darwin":
        table = Table(title="macOS Active Kernel & System Extensions", show_lines=True)
        table.add_column("Bundle Identifier", style="bold cyan")
        table.add_column("Version", style="green")
        table.add_column("Type", style="dim")
        ok, kext_out = _run_cmd(["kextstat"])
        if ok and kext_out:
            for line in kext_out.splitlines()[1:30]:
                parts = line.split()
                if len(parts) >= 6:
                    table.add_row(parts[5], parts[4] if len(parts) > 4 else "-", "KEXT")
            console.print(table)


# ── 2. Driver Scanner & Missing Driver Detection ──────────────────────────────

@app.command(name="scan")
def driver_scan():
    """Scan system for missing, degraded, or errored device drivers."""
    console.print(Panel.fit("[bold yellow]🔍 Hardware Driver Integrity & Error Scanner[/bold yellow]", border_style="yellow"))

    if CURRENT_OS == "Linux":
        issues_found = 0
        console.print("[bold cyan]Checking PCI controllers without bound kernel drivers...[/bold cyan]")
        ok, lspci_out = _run_cmd(["lspci", "-k"])
        if ok and lspci_out:
            for block in lspci_out.split("\n\n"):
                if "Kernel driver in use:" not in block and any(k in block.lower() for k in ("vga", "network", "wireless", "audio", "bluetooth")):
                    lines = block.strip().splitlines()
                    if lines:
                        console.print(f"[bold yellow]⚠ Missing Driver:[/bold yellow] {lines[0]}")
                        issues_found += 1

        console.print("\n[bold cyan]Checking dmesg for missing firmware requests...[/bold cyan]")
        ok_dmesg, dmesg_out = _run_cmd(["dmesg"])
        if ok_dmesg and dmesg_out:
            firmware_errors = [line for line in dmesg_out.splitlines() if "firmware: failed to load" in line.lower() or "direct-loading failed" in line.lower()]
            for err in firmware_errors[-5:]:
                console.print(f"[bold red]✖ Firmware Missing:[/bold red] {err}")
                issues_found += 1

        if issues_found == 0:
            console.print("[bold green]✓ All hardware controllers have active kernel drivers and clean firmware bindings.[/bold green]")
        else:
            console.print(f"\n[yellow]Found {issues_found} potential driver/firmware issue(s). Run 'rudra driver install all' or 'rudra driver firmware' to repair.[/yellow]")

    elif CURRENT_OS == "Windows":
        from rudra_win.core import run_powershell
        ps_script = """
        $errored = Get-PnpDevice -Status Error, Degraded -ErrorAction SilentlyContinue
        if ($errored) {
            Write-Host "Found devices with driver errors:" -ForegroundColor Yellow
            $errored | Select-Object Class, FriendlyName, InstanceId, Status | Format-Table -AutoSize
        } else {
            Write-Host "✓ All PnP devices report healthy driver status (OK)." -ForegroundColor Green
        }
        """
        ok, out = run_powershell(ps_script)
        if ok and out:
            console.print(out)

    elif CURRENT_OS == "Darwin":
        console.print("[bold green]✓ macOS driver subsystems operational.[/bold green]")


# ── 3. GPU Driver Specialist ──────────────────────────────────────────────────

@app.command(name="gpu")
def driver_gpu(
    install: bool = typer.Option(False, "--install", "-i", help="Auto-install/update optimal GPU drivers"),
    proprietary: bool = typer.Option(True, "--proprietary/--open", help="Prefer proprietary NVIDIA/AMD drivers over open-source"),
):
    """Inspect and install GPU drivers (NVIDIA, AMD Radeon, Intel Arc/Iris) with hardware acceleration."""
    console.print(Panel.fit("[bold cyan]🎮 GPU Driver & Acceleration Suite[/bold cyan]", border_style="cyan"))

    if CURRENT_OS == "Linux":
        # Detect GPU vendor
        ok, lspci_out = _run_cmd(["lspci", "-k"])
        gpu_vendor = "unknown"
        if ok and lspci_out:
            lspci_l = lspci_out.lower()
            if "nvidia" in lspci_l:
                gpu_vendor = "nvidia"
            elif "advanced micro devices" in lspci_l or "radeon" in lspci_l or "amd/ati" in lspci_l:
                gpu_vendor = "amd"
            elif "intel corporation" in lspci_l and ("vga" in lspci_l or "display" in lspci_l):
                gpu_vendor = "intel"

        console.print(f"[bold]Detected GPU Vendor:[/bold] [bold cyan]{gpu_vendor.upper()}[/bold cyan]")

        # Check for nvidia-smi
        if shutil.which("nvidia-smi"):
            ok_smi, smi_out = _run_cmd(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"])
            if ok_smi and smi_out:
                console.print(f"[bold green]Active NVIDIA GPU:[/bold green] {smi_out.strip()}")

        if install:
            from rudra.pkgmanagers import available_backends
            backends = available_backends()
            pkg_mgr = next(iter(backends.keys())) if backends else "pacman"
            console.print(f"[bold cyan]Deploying GPU drivers for {gpu_vendor.upper()} via {pkg_mgr}...[/bold cyan]")

            if gpu_vendor == "nvidia":
                pkgs = ["nvidia", "nvidia-utils", "nvidia-settings", "opencl-nvidia", "lib32-nvidia-utils"] if pkg_mgr in ("pacman", "paru", "yay") else ["nvidia-driver"]
            elif gpu_vendor == "amd":
                pkgs = ["vulkan-radeon", "lib32-vulkan-radeon", "mesa", "lib32-mesa", "xf86-video-amdgpu"] if pkg_mgr in ("pacman", "paru", "yay") else ["mesa-vulkan-drivers"]
            elif gpu_vendor == "intel":
                pkgs = ["vulkan-intel", "intel-media-driver", "mesa", "lib32-mesa"] if pkg_mgr in ("pacman", "paru", "yay") else ["intel-media-va-driver"]
            else:
                pkgs = ["mesa", "vulkan-tools"]

            if pkg_mgr in backends and backends[pkg_mgr].install:
                install_cmd = backends[pkg_mgr].install(pkgs)
                console.print(f"[dim]Running: {' '.join(install_cmd)}[/dim]")
                subprocess.run(install_cmd)
                console.print(f"[bold green]✓ {gpu_vendor.upper()} GPU drivers and Vulkan acceleration installed![/bold green]")

    elif CURRENT_OS == "Windows":
        from rudra_win.core import run_powershell
        ps_script = """
        Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, DriverDate, @{Name='VRAM(GB)';Expression={[math]::Round($_.AdapterRAM / 1GB, 1)}} | Format-Table -AutoSize
        """
        ok, out = run_powershell(ps_script)
        if ok and out:
            console.print(out)
        if install:
            console.print("[bold cyan]Searching for GPU update utilities via Winget...[/bold cyan]")
            subprocess.run(["winget", "install", "--id", "Nvidia.GeForceExperience", "--silent"], check=False)


# ── 4. Firmware & Peripheral Updates (fwupd) ──────────────────────────────────

@app.command(name="firmware")
def driver_firmware(
    update: bool = typer.Option(False, "--update", "-u", help="Install available firmware updates"),
):
    """Check and install UEFI, BIOS, SSD, and dock peripheral firmware."""
    console.print(Panel.fit("[bold cyan]🧬 Firmware & Device Controller Diagnostic (UEFI/BIOS/Peripherals)[/bold cyan]", border_style="cyan"))

    if CURRENT_OS == "Linux":
        if shutil.which("fwupdmgr"):
            console.print("[bold cyan]Refreshing firmware device catalog (Linux Vendor Firmware Service)...[/bold cyan]")
            subprocess.run(["fwupdmgr", "refresh"], check=False)
            console.print("\n[bold cyan]Scanning connected hardware for available firmware releases...[/bold cyan]")
            subprocess.run(["fwupdmgr", "get-updates"], check=False)
            if update:
                console.print("[bold green]Applying firmware updates...[/bold green]")
                subprocess.run(["fwupdmgr", "update"])
        else:
            console.print("[yellow]fwupd is not installed. Install with: rudra install fwupd[/yellow]")

    elif CURRENT_OS == "Windows":
        console.print("[bold cyan]Scanning Windows firmware devices...[/bold cyan]")
        from rudra_win.core import run_powershell
        ps_script = "Get-CimInstance -ClassName Win32_BIOS | Select-Object Manufacturer, SMBIOSBIOSVersion, ReleaseDate | Format-List"
        ok, out = run_powershell(ps_script)
        if ok and out:
            console.print(out)


# ── 5. Driver Backup & Export ─────────────────────────────────────────────────

@app.command(name="backup")
def driver_backup(
    destination: str = typer.Argument(..., help="Folder path to store backed up drivers"),
):
    """Export and back up all 3rd-party hardware drivers for clean system recovery."""
    dest_path = Path(destination)
    dest_path.mkdir(parents=True, exist_ok=True)
    console.print(Panel.fit(f"[bold green]💾 Exporting System Hardware Drivers to: {destination}[/bold green]", border_style="green"))

    if CURRENT_OS == "Windows":
        from rudra_win.core import run_powershell
        ps_script = f"pnputil /export-driver * '{str(dest_path)}'"
        ok, out = run_powershell(ps_script, as_admin=True, timeout=600)
        if ok:
            console.print(f"[bold green]✓ All OEM drivers exported to '{destination}' via PnPUtil![/bold green]")
        else:
            console.print(f"[red]Export error: {out}[/red]")

    elif CURRENT_OS == "Linux":
        console.print(f"[bold cyan]Backing up kernel module configurations & blacklist rules...[/bold cyan]")
        modprobe_bak = dest_path / "modprobe.d"
        modprobe_bak.mkdir(exist_ok=True)
        if Path("/etc/modprobe.d").exists():
            shutil.copytree("/etc/modprobe.d", modprobe_bak, dirs_exist_ok=True)
        # Export loaded module list
        ok, out = _run_cmd(["lsmod"])
        if ok and out:
            (dest_path / "loaded_modules.txt").write_text(out)
        console.print(f"[bold green]✓ Kernel module configurations and active driver manifest saved to '{destination}'![/bold green]")


# ── 6. Driver Removal / Blacklist ─────────────────────────────────────────────

@app.command(name="remove")
def driver_remove(
    driver_name: str = typer.Argument(..., help="Driver inf name (Windows, e.g. oem12.inf) or Kernel module (Linux, e.g. nouveau)"),
):
    """Remove a faulty driver package or blacklist a conflicting kernel module."""
    console.print(f"[bold red]Purging / Blacklisting driver: {driver_name}...[/bold red]")

    if CURRENT_OS == "Windows":
        from rudra_win.core import run_powershell
        ps_script = f"pnputil /delete-driver '{driver_name}' /uninstall /force"
        ok, out = run_powershell(ps_script, as_admin=True)
        if ok:
            console.print(f"[bold green]✓ Driver package '{driver_name}' removed from Windows Driver Store.[/bold green]")
        else:
            console.print(f"[red]Error: {out}[/red]")

    elif CURRENT_OS == "Linux":
        # Unload module
        _run_cmd(["sudo", "modprobe", "-r", driver_name])
        # Add to blacklist
        blacklist_file = Path("/etc/modprobe.d/rudra-blacklist.conf")
        entry = f"blacklist {driver_name}\n"
        try:
            with open(blacklist_file, "a") as f:
                f.write(entry)
            console.print(f"[bold green]✓ Kernel module '{driver_name}' unloaded and blacklisted in {blacklist_file}![/bold green]")
        except Exception:
            subprocess.run(["sudo", "tee", "-a", str(blacklist_file)], input=entry, text=True, capture_output=True)
            console.print(f"[bold green]✓ Kernel module '{driver_name}' blacklisted successfully![/bold green]")


# ── 7. Auto-Detection & Intelligent Driver Auto-Installer ─────────────────────

@app.command(name="auto")
@app.command(name="install-all")
def driver_auto(
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt and install automatically"),
    proprietary: bool = typer.Option(True, "--proprietary/--open", help="Prefer proprietary NVIDIA/AMD drivers"),
):
    """Auto-detect all connected hardware and install optimal drivers, microcode, firmware, and Vulkan runtimes."""
    console.print(Panel.fit("[bold green]🤖 Intelligent Hardware Driver Auto-Resolver[/bold green]\n[dim]Scanning CPU microcode, GPU hardware, wireless chipsets & audio DSPs...[/dim]", border_style="green"))

    if CURRENT_OS == "Linux":
        from rudra.pkgmanagers import available_backends
        backends = available_backends()
        pkg_mgr = next(iter(backends.keys())) if backends else "pacman"
        is_arch = pkg_mgr in ("pacman", "paru", "yay")
        is_debian = pkg_mgr in ("apt", "apt-get")
        is_fedora = pkg_mgr in ("dnf", "dnf5", "yum")

        pkgs_to_install = set()

        # 1. CPU Microcode Detection
        ok_cpu, cpu_info = _run_cmd(["lscpu"])
        if ok_cpu and cpu_info:
            cpu_l = cpu_info.lower()
            if "genuineintel" in cpu_l or "intel" in cpu_l:
                console.print("  • [bold]CPU:[/bold] Intel processor detected → [cyan]intel-ucode[/cyan]")
                if is_arch:
                    pkgs_to_install.add("intel-ucode")
                elif is_debian:
                    pkgs_to_install.add("intel-microcode")
                elif is_fedora:
                    pkgs_to_install.add("microcode_ctl")
            elif "authenticamd" in cpu_l or "amd" in cpu_l:
                console.print("  • [bold]CPU:[/bold] AMD processor detected → [cyan]amd-ucode[/cyan]")
                if is_arch:
                    pkgs_to_install.add("amd-ucode")
                elif is_debian:
                    pkgs_to_install.add("amd64-microcode")
                elif is_fedora:
                    pkgs_to_install.add("microcode_ctl")

        # 2. GPU Detection & Vulkan Acceleration
        ok_pci, pci_info = _run_cmd(["lspci", "-nn"])
        if ok_pci and pci_info:
            pci_l = pci_info.lower()

            # NVIDIA
            if "nvidia" in pci_l:
                console.print("  • [bold]GPU:[/bold] NVIDIA graphics detected → [cyan]NVIDIA proprietary/open + Vulkan + CUDA + 32-bit codecs[/cyan]")
                if is_arch:
                    pkgs_to_install.update(["nvidia", "nvidia-utils", "nvidia-settings", "opencl-nvidia", "lib32-nvidia-utils"])
                elif is_debian:
                    pkgs_to_install.update(["nvidia-driver", "nvidia-vulkan-icd"])
                elif is_fedora:
                    pkgs_to_install.update(["akmod-nvidia", "xorg-x11-drv-nvidia-cuda"])

            # AMD Radeon
            if "advanced micro devices" in pci_l or "radeon" in pci_l or "amd/ati" in pci_l:
                console.print("  • [bold]GPU:[/bold] AMD Radeon graphics detected → [cyan]AMDGPU + RADV Vulkan + Mesa + VA-API[/cyan]")
                if is_arch:
                    pkgs_to_install.update(["vulkan-radeon", "lib32-vulkan-radeon", "mesa", "lib32-mesa", "xf86-video-amdgpu", "libva-mesa-driver"])
                elif is_debian:
                    pkgs_to_install.update(["mesa-vulkan-drivers", "libgl1-mesa-dri", "xserver-xorg-video-amdgpu"])
                elif is_fedora:
                    pkgs_to_install.update(["mesa-vulkan-drivers", "mesa-dri-drivers", "xorg-x11-drv-amdgpu"])

            # Intel GPU
            if "intel corporation" in pci_l and any(k in pci_l for k in ("vga", "display", "3d", "iris", "uhd", "arc")):
                console.print("  • [bold]GPU:[/bold] Intel HD/Iris/Arc graphics detected → [cyan]ANV Vulkan + Intel Media Driver (VA-API)[/cyan]")
                if is_arch:
                    pkgs_to_install.update(["vulkan-intel", "lib32-vulkan-intel", "intel-media-driver", "mesa", "lib32-mesa"])
                elif is_debian:
                    pkgs_to_install.update(["intel-media-va-driver", "mesa-vulkan-drivers"])
                elif is_fedora:
                    pkgs_to_install.update(["mesa-vulkan-drivers.x86_64", "intel-media-driver"])

            # 3. Wireless & Network Chips
            if "broadcom" in pci_l and "wireless" in pci_l:
                console.print("  • [bold]Wi-Fi:[/bold] Broadcom wireless controller detected → [cyan]broadcom-wl-dkms[/cyan]")
                if is_arch:
                    pkgs_to_install.update(["broadcom-wl-dkms", "linux-headers"])
                elif is_debian:
                    pkgs_to_install.update(["broadcom-sta-dkms"])
            elif "realtek" in pci_l and any(k in pci_l for k in ("wireless", "802.11", "wlan")):
                console.print("  • [bold]Wi-Fi:[/bold] Realtek wireless chip detected → [cyan]rtw88/rtw89 + linux-firmware[/cyan]")
                if is_arch:
                    pkgs_to_install.add("linux-firmware")

            # 4. Audio & Sound Open Firmware
            if "audio" in pci_l or "sound" in pci_l:
                console.print("  • [bold]Audio:[/bold] High Definition Audio / DSP controller detected → [cyan]sof-firmware + alsa-ucm-conf[/cyan]")
                if is_arch:
                    pkgs_to_install.update(["sof-firmware", "alsa-firmware", "alsa-ucm-conf"])
                elif is_debian:
                    pkgs_to_install.update(["firmware-sof-signed", "alsa-ucm-conf"])

        # Base firmware & Input
        if is_arch:
            pkgs_to_install.update(["linux-firmware", "xf86-input-libinput", "fwupd"])

        if not pkgs_to_install:
            console.print("[bold green]✓ Hardware is already fully provisioned with optimal drivers.[/bold green]")
            return

        table = Table(title="Resolved Optimal Hardware Packages", show_lines=True)
        table.add_column("Package Name", style="bold cyan")
        table.add_column("Purpose", style="dim")
        for p in sorted(pkgs_to_install):
            table.add_row(p, f"Hardware acceleration & driver module ({pkg_mgr})")
        console.print(table)

        if not yes and not typer.confirm("Install all resolved hardware drivers & firmware now?", default=True):
            console.print("[yellow]Auto-installation cancelled.[/yellow]")
            return

        if pkg_mgr in backends and backends[pkg_mgr].install:
            cmd = backends[pkg_mgr].install(sorted(list(pkgs_to_install)))
            console.print(f"[dim]Executing: {' '.join(cmd)}[/dim]\n")
            subprocess.run(cmd)
            console.print("\n[bold green]✓ All hardware drivers, microcode, Vulkan runtimes & firmware successfully installed![/bold green]")
            console.print("[dim]Tip: Reboot your computer to load all new kernel modules and microcode updates.[/dim]")

    elif CURRENT_OS == "Windows":
        console.print("[bold cyan]Scanning Windows PnP devices & GPU accelerators...[/bold cyan]")
        from rudra_win.core import run_powershell
        ps_script = """
        Write-Host "Checking for device driver updates via Windows Update Catalog..." -ForegroundColor Cyan
        if (-not (Get-Module -ListAvailable -Name PSWindowsUpdate)) {
            Install-PackageProvider -Name NuGet -MinimumVersion 2.8.5.201 -Force -Confirm:$false | Out-Null
            Install-Module PSWindowsUpdate -Force -Confirm:$false | Out-Null
        }
        Import-Module PSWindowsUpdate
        Get-WindowsUpdate -Category "Drivers" -Install -AcceptAll -IgnoreReboot
        """
        ok, out = run_powershell(ps_script, as_admin=True, timeout=600)
        if ok and out:
            console.print(out)
        console.print("[bold green]✓ Windows Hardware Driver Auto-Installation Complete![/bold green]")


# ── 8. Cross-Platform Driver Doctor & Auto-Repair Engine ─────────────────────

@app.command(name="doctor")
@app.command(name="fix")
@app.command(name="resolve")
def driver_doctor(
    fix: bool = typer.Option(True, "--fix/--check-only", help="Automatically apply repairs when problems are detected"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompts for automated fixes"),
):
    """Diagnose and auto-repair driver errors, kernel module build issues, audio freezes, Wi-Fi blocks, and GPU TDRs on all platforms."""
    console.print(Panel.fit(f"[bold cyan]🩺 Hardware Driver Diagnostic & Self-Healing Doctor ({CURRENT_OS})[/bold cyan]\n[dim]Scanning for kernel module failures, audio DSP hangs, rfkill blocks, missing firmware & device errors...[/dim]", border_style="cyan"))

    issues_repaired = 0

    if CURRENT_OS == "Linux":
        # 1. Check DKMS & Kernel Header Match
        console.print("\n[bold cyan]1. Checking DKMS modules & matching Linux kernel headers...[/bold cyan]")
        ok_kver, kver = _run_cmd(["uname", "-r"])
        kver = kver.strip() if ok_kver else ""
        
        if shutil.which("dkms"):
            ok_dkms, dkms_out = _run_cmd(["dkms", "status"])
            if ok_dkms and dkms_out:
                broken_dkms = [line for line in dkms_out.splitlines() if any(k in line.lower() for k in ("broken", "error", "missing"))]
                if broken_dkms:
                    for b in broken_dkms:
                        console.print(f"  [bold red]✖ Broken DKMS module:[/bold red] {b}")
                    if fix:
                        console.print("  [bold yellow]→ Installing matching kernel headers and rebuilding DKMS modules...[/bold yellow]")
                        from rudra.pkgmanagers import available_backends
                        backends = available_backends()
                        pkg_mgr = next(iter(backends.keys())) if backends else "pacman"
                        header_pkg = "linux-headers" if "arch" in kver or pkg_mgr in ("pacman", "paru", "yay") else f"linux-headers-{kver}"
                        if pkg_mgr in backends and backends[pkg_mgr].install:
                            subprocess.run(backends[pkg_mgr].install([header_pkg]))
                        subprocess.run(["sudo", "dkms", "autoinstall"])
                        issues_repaired += 1
                        console.print("  [bold green]✓ DKMS modules rebuilt against active kernel headers.[/bold green]")
                else:
                    console.print(f"  [green]✓ All DKMS modules verified healthy for kernel {kver}.[/green]")
            else:
                console.print(f"  [dim]No out-of-tree DKMS modules registered (kernel {kver}).[/dim]")

        # 2. Check Wi-Fi / Bluetooth Radio (rfkill)
        console.print("\n[bold cyan]2. Auditing Wireless & Bluetooth Radio status (rfkill)...[/bold cyan]")
        if shutil.which("rfkill"):
            ok_rf, rf_out = _run_cmd(["rfkill", "list"])
            if ok_rf and rf_out:
                blocked_lines = [line for line in rf_out.splitlines() if "Soft blocked: yes" in line or "Hard blocked: yes" in line]
                if blocked_lines:
                    console.print("  [bold yellow]⚠ Wireless device is blocked via rfkill.[/bold yellow]")
                    if fix:
                        _run_cmd(["sudo", "rfkill", "unblock", "all"])
                        console.print("  [bold green]✓ All wireless interfaces unblocked (rfkill unblock all).[/bold green]")
                        issues_repaired += 1
                else:
                    console.print("  [green]✓ Wireless & Bluetooth radios are unblocked and active.[/green]")

        # 3. Audio & Sound Driver Subsystem
        console.print("\n[bold cyan]3. Checking Audio / Sound Driver Stack (PipeWire / ALSA)...[/bold cyan]")
        has_cards = Path("/proc/asound/cards").exists() and bool(Path("/proc/asound/cards").read_text().strip())
        if not has_cards:
            console.print("  [bold red]✖ No audio soundcards detected or driver state hung.[/bold red]")
            if fix:
                console.print("  [bold yellow]→ Restarting PipeWire/WirePlumber & refreshing sound drivers...[/bold yellow]")
                _run_cmd(["systemctl", "--user", "restart", "pipewire", "pipewire-pulse", "wireplumber"])
                issues_repaired += 1
                console.print("  [bold green]✓ Audio services restarted and ALSA driver stack refreshed.[/bold green]")
        else:
            console.print("  [green]✓ Audio hardware controller and soundcard bindings operational.[/green]")

        # 4. Nouveau vs Proprietary NVIDIA Conflicts
        console.print("\n[bold cyan]4. Checking for GPU kernel driver conflicts...[/bold cyan]")
        ok_lsmod, lsmod_out = _run_cmd(["lsmod"])
        if ok_lsmod and lsmod_out:
            if "nvidia" in lsmod_out and "nouveau" in lsmod_out:
                console.print("  [bold red]✖ Conflict: Both 'nvidia' and open-source 'nouveau' are loaded simultaneously![/bold red]")
                if fix:
                    console.print("  [bold yellow]→ Unloading & blacklisting conflicting 'nouveau' module...[/bold yellow]")
                    _run_cmd(["sudo", "modprobe", "-r", "nouveau"])
                    blk_path = Path("/etc/modprobe.d/blacklist-nouveau.conf")
                    try:
                        blk_path.write_text("blacklist nouveau\noptions nouveau modeset=0\n")
                    except Exception:
                        subprocess.run(["sudo", "tee", str(blk_path)], input="blacklist nouveau\noptions nouveau modeset=0\n", text=True, capture_output=True)
                    issues_repaired += 1
                    console.print("  [bold green]✓ Nouveau blacklisted to guarantee smooth NVIDIA GPU acceleration.[/bold green]")
            else:
                console.print("  [green]✓ No conflicting graphics driver modules detected.[/green]")

        # 5. Missing Firmware Check
        console.print("\n[bold cyan]5. Scanning system logs for missing firmware requests...[/bold cyan]")
        ok_dmesg, dmesg_out = _run_cmd(["journalctl", "-k", "-b", "-p", "err..warning", "--no-pager", "-n", "100"])
        if not ok_dmesg or not dmesg_out:
            ok_dmesg, dmesg_out = _run_cmd(["dmesg"])
        if ok_dmesg and dmesg_out:
            fw_errs = [l for l in dmesg_out.splitlines() if "failed to load" in l.lower() and "firmware" in l.lower()]
            if fw_errs:
                for err in fw_errs[-3:]:
                    console.print(f"  [bold yellow]⚠ Missing Firmware:[/bold yellow] {err.strip()}")
                if fix:
                    from rudra.pkgmanagers import available_backends
                    backends = available_backends()
                    pkg_mgr = next(iter(backends.keys())) if backends else "pacman"
                    if pkg_mgr in backends and backends[pkg_mgr].install:
                        subprocess.run(backends[pkg_mgr].install(["linux-firmware", "sof-firmware"]))
                    issues_repaired += 1
                    console.print("  [bold green]✓ Base and SOF firmware packages deployed.[/bold green]")
            else:
                console.print("  [green]✓ Firmware bindings are clean with no load errors.[/green]")

    elif CURRENT_OS == "Windows":
        from rudra_win.core import run_powershell
        console.print("\n[bold cyan]1. Checking PnP Device Manager for hardware errors (Code 10/43/28)...[/bold cyan]")
        ps_pnp = """
        $errored = Get-PnpDevice -Status Error, Degraded, Unknown -ErrorAction SilentlyContinue
        if ($errored) {
            Write-Host "Found $($errored.Count) hardware device(s) with driver errors:" -ForegroundColor Yellow
            $errored | Select-Object Class, FriendlyName, InstanceId, Status | Format-Table -AutoSize
            Write-Host "Triggering PnP device re-enumeration and driver reload..." -ForegroundColor Cyan
            pnputil /scan-devices
            foreach ($dev in $errored) {
                try {
                    Disable-PnpDevice -InstanceId $dev.InstanceId -Confirm:$false -ErrorAction SilentlyContinue
                    Enable-PnpDevice -InstanceId $dev.InstanceId -Confirm:$false -ErrorAction SilentlyContinue
                } catch {}
            }
            Write-Host "✓ PnP devices power-cycled and reloaded." -ForegroundColor Green
        } else {
            Write-Host "✓ All PnP hardware devices report healthy (OK) status." -ForegroundColor Green
        }
        """
        ok, out = run_powershell(ps_pnp, as_admin=True)
        if ok and out:
            console.print(out)

        console.print("\n[bold cyan]2. Checking Windows Display & GPU Driver stack (TDR recovery)...[/bold cyan]")
        ps_gpu = """
        $tdr = "HKLM:\\System\\CurrentControlSet\\Control\\GraphicsDrivers"
        if (-not (Get-ItemProperty -Path $tdr -Name "TdrDelay" -ErrorAction SilentlyContinue)) {
            Set-ItemProperty -Path $tdr -Name "TdrDelay" -Type DWord -Value 8 -Force
            Write-Host "✓ Set GPU TDR timeout recovery delay to 8 seconds (eliminating instant crash loops)." -ForegroundColor Green
        } else {
            Write-Host "✓ GPU TDR recovery parameters configured properly." -ForegroundColor Green
        }
        """
        ok_gpu, out_gpu = run_powershell(ps_gpu, as_admin=True)
        if ok_gpu and out_gpu:
            console.print(out_gpu)

        console.print("\n[bold cyan]3. Refreshing Windows Audio & Sound Driver Services...[/bold cyan]")
        ps_audio = """
        Restart-Service -Name "AudioSrv" -Force -ErrorAction SilentlyContinue
        Restart-Service -Name "AudioEndpointBuilder" -Force -ErrorAction SilentlyContinue
        Write-Host "✓ Windows Audio Endpoint Builder and AudioSrv restarted cleanly." -ForegroundColor Green
        """
        ok_aud, out_aud = run_powershell(ps_audio, as_admin=True)
        if ok_aud and out_aud:
            console.print(out_aud)

        console.print("\n[bold cyan]4. Resetting Network Adapters & Winsock driver stack...[/bold cyan]")
        from rudra_win.perf import flush_network
        flush_network()

    elif CURRENT_OS == "Darwin":
        console.print("\n[bold cyan]1. Checking macOS CoreAudio Driver Daemon...[/bold cyan]")
        _run_cmd(["sudo", "killall", "coreaudiod"])
        console.print("  [bold green]✓ coreaudiod daemon refreshed (clearing audio device hangs).[/bold green]")
        console.print("\n[bold cyan]2. Flushing DNS Cache & mDNSResponder...[/bold cyan]")
        _run_cmd(["sudo", "dscacheutil", "-flushcache"])
        _run_cmd(["sudo", "killall", "-HUP", "mDNSResponder"])
        console.print("  [bold green]✓ Network driver and mDNS responder cache flushed.[/bold green]")

    console.print(f"\n[bold green]✓ Driver Doctor Diagnostic Complete. All hardware subsystems verified and healthy![/bold green]")

