"""Full security status reporting: a verbose human-readable report (details),
a raw port/service dump (audit), and a scored pass/fail summary (scan)."""

import typer
from rich.table import Table

from rudra.shell import capture, have, run
from rudra.security._app import app, console
from rudra.security.dns import DNS_PROVIDERS
from rudra.security.firewall import _detect_firewall
from rudra.security.scans import run_clamscan_parallel, update_virus_definitions


@app.command()
def details():
    """Verbose security status report: firewall, fail2ban, AppArmor, scan results, ports."""
    console.print("[bold cyan]===== Rudra Security Status =====[/bold cyan]\n")

    # Firewall
    fw = _detect_firewall()
    console.print("[bold]Firewall[/bold]")
    if fw == "firewalld":
        _, out = capture(["sudo", "firewall-cmd", "--state"])
        console.print(f"  firewalld: {out}")
    elif fw == "ufw":
        _, out = capture(["sudo", "ufw", "status"])
        first_line = out.splitlines()[0] if out else "unknown"
        console.print(f"  ufw: {first_line}")
    else:
        console.print("  [yellow]Not detected[/yellow]")
    console.print()

    # Fail2ban
    console.print("[bold]Fail2ban[/bold]")
    if have("fail2ban-client"):
        code, out = capture(["sudo", "fail2ban-client", "status"])
        if code == 0:
            for line in out.splitlines():
                if "Jail list" in line:
                    console.print(f"  {line.strip()}")
        else:
            console.print("  [yellow]Installed but not running[/yellow]")
    else:
        console.print("  [yellow]Not installed[/yellow]")
    console.print()

    # AppArmor
    console.print("[bold]AppArmor[/bold]")
    if have("aa-status"):
        _, out = capture(["sudo", "aa-status", "--summary"])
        for line in out.splitlines():
            console.print(f"  {line.strip()}")
    else:
        console.print("  [yellow]Not installed[/yellow]")
    console.print()

    # ClamAV
    console.print("[bold]ClamAV[/bold]")
    if have("clamscan"):
        _, out = capture(["clamscan", "--version"])
        console.print(f"  {out.strip()}")
        if have("freshclam"):
            _, db_out = capture(["bash", "-c", "ls -la /var/lib/clamav/*.cvd /var/lib/clamav/*.cld 2>/dev/null"])
            if db_out:
                console.print("  Definitions present")
    else:
        console.print("  [yellow]Not installed[/yellow]")
    console.print()

    # rkhunter / chkrootkit
    console.print("[bold]Rootkit scanners[/bold]")
    console.print(f"  rkhunter: {'installed' if have('rkhunter') else '[yellow]not installed[/yellow]'}")
    console.print(f"  chkrootkit: {'installed' if have('chkrootkit') else '[yellow]not installed[/yellow]'}")
    if have("rkhunter"):
        _, out = capture(["bash", "-c", "test -f /var/lib/rkhunter/db/rkhunter.dat && echo present"])
        console.print(f"  rkhunter db: {out.strip() or 'missing'}")
    console.print()

    # Lynis
    console.print("[bold]Lynis[/bold]")
    if have("lynis"):
        _, out = capture(["bash", "-c", "test -f /var/log/lynis.log && tail -5 /var/log/lynis.log"])
        if out:
            console.print("  Last run (tail of /var/log/lynis.log):")
            for line in out.splitlines():
                console.print(f"    {line}")
        else:
            console.print("  Installed, no previous run log found")
    else:
        console.print("  [yellow]Not installed[/yellow]")
    console.print()

    # DNS
    console.print("[bold]DNS[/bold]")
    if have("resolvectl"):
        _, out = capture(["bash", "-c", "resolvectl status | grep -A1 'DNS Servers' | head -4"])
        for line in out.splitlines():
            console.print(f"  {line.strip()}")
    else:
        _, out = capture(["bash", "-c", "grep nameserver /etc/resolv.conf"])
        for line in out.splitlines():
            console.print(f"  {line.strip()}")
    console.print()

    # Port / service audit
    console.print("[bold]Listening Ports[/bold]")
    _, out = capture(["bash", "-c", "ss -tulpn 2>/dev/null | tail -n +2"])
    table = Table()
    table.add_column("Proto")
    table.add_column("Local Address")
    table.add_column("Process")
    for line in out.splitlines()[:15]:
        parts = line.split()
        if len(parts) >= 5:
            proto = parts[0]
            local = parts[4]
            proc = parts[-1] if "users:" in line else "-"
            table.add_row(proto, local, proc)
    if table.row_count:
        console.print(table)
    else:
        console.print("  [dim]No listening ports found or 'ss' unavailable[/dim]")
    console.print()

    console.print("[bold]Enabled Services (count)[/bold]")
    _, out = capture(["bash", "-c", "systemctl list-unit-files --state=enabled --no-legend | wc -l"])
    console.print(f"  {out.strip()} enabled units")
    console.print()

    console.print("[dim]Run 'rudra security scan' for a clean issues summary + security score.[/dim]")


@app.command()
def audit():
    """Detailed port and enabled-service audit."""
    console.print("[bold cyan]==> Listening ports (ss -tulpn)[/bold cyan]")
    run(["bash", "-c", "ss -tulpn"], check=False)
    console.print()
    console.print("[bold cyan]==> Enabled services (systemctl list-unit-files --state=enabled)[/bold cyan]")
    run(["bash", "-c", "systemctl list-unit-files --state=enabled --no-pager"], check=False)


@app.command()
def scan(
    deep: bool = typer.Option(False, "--deep", help="Also run rkhunter/lynis and a full, auto-parallel ClamAV scan (slower)."),
):
    """Security score (%) and a clean list of what's wrong. Use --deep for a full scan."""
    checks: list[tuple[str, bool, str, str]] = []
    # Each entry: (name, passed, severity_if_failed, message_if_failed)
    # severity: "high", "medium", "low"

    # --- Firewall ---
    fw = _detect_firewall()
    if fw == "firewalld":
        code, out = capture(["sudo", "firewall-cmd", "--state"])
        active = "running" in out.lower()
        checks.append(("Firewall (firewalld) active", active, "high", "firewalld is installed but not running"))
    elif fw == "ufw":
        code, out = capture(["sudo", "ufw", "status"])
        active = "active" in out.lower() and "inactive" not in out.lower()
        checks.append(("Firewall (ufw) active", active, "high", "ufw is installed but not enabled"))
    else:
        checks.append(("Firewall installed", False, "high", "No firewall (firewalld/ufw) detected"))

    # --- Fail2ban ---
    if have("fail2ban-client"):
        code, out = capture(["sudo", "fail2ban-client", "status"])
        running = code == 0
        checks.append(("Fail2ban running", running, "medium", "fail2ban is installed but not running"))
        if running:
            jails_line = next((l for l in out.splitlines() if "Jail list" in l), "")
            has_jails = bool(jails_line.split(":", 1)[1].strip()) if ":" in jails_line else False
            checks.append(("Fail2ban has active jails", has_jails, "low", "fail2ban is running but no jails are configured"))
    else:
        checks.append(("Fail2ban installed", False, "medium", "fail2ban is not installed"))

    # --- AppArmor ---
    if have("aa-status"):
        code, out = capture(["sudo", "aa-status"])
        enforce_count = 0
        for line in out.splitlines():
            if "profiles are in enforce mode" in line:
                try:
                    enforce_count = int(line.split()[0])
                except (ValueError, IndexError):
                    pass
        checks.append(("AppArmor profiles enforcing", enforce_count > 0, "medium", "AppArmor is installed but no profiles are in enforce mode"))
    else:
        checks.append(("AppArmor installed", False, "medium", "AppArmor is not installed"))

    # --- ClamAV ---
    if have("clamscan"):
        _, db_out = capture(["bash", "-c", "ls /var/lib/clamav/*.cvd /var/lib/clamav/*.cld 2>/dev/null"])
        checks.append(("ClamAV definitions present", bool(db_out), "low", "ClamAV is installed but has no virus definitions (run freshclam)"))
    else:
        checks.append(("ClamAV installed", False, "low", "ClamAV is not installed"))

    # --- rkhunter / chkrootkit ---
    has_rootkit_tool = have("rkhunter") or have("chkrootkit")
    checks.append(("Rootkit scanner installed", has_rootkit_tool, "low", "Neither rkhunter nor chkrootkit is installed"))

    # --- Lynis ---
    checks.append(("Lynis installed", have("lynis"), "low", "Lynis is not installed"))

    # --- DNS ---
    secure_dns_ips = {ip for ips in DNS_PROVIDERS.values() for ip in ips}
    if have("resolvectl"):
        _, out = capture(["bash", "-c", "resolvectl status | grep -i 'dns servers'"])
    else:
        _, out = capture(["bash", "-c", "grep nameserver /etc/resolv.conf"])
    using_secure_dns = any(ip in out for ip in secure_dns_ips)
    checks.append(("Using a known secure DNS provider", using_secure_dns, "low", "DNS is not set to Quad9/Cloudflare/Google (could be ISP default)"))

    # --- SSH root login check (common hardening item) ---
    _, sshd_out = capture(["bash", "-c", "grep -i '^PermitRootLogin' /etc/ssh/sshd_config 2>/dev/null"])
    if sshd_out:
        root_login_disabled = "no" in sshd_out.lower()
        checks.append(("SSH root login disabled", root_login_disabled, "high", "SSH allows root login (PermitRootLogin yes)"))

    # --- Package file integrity ---
    if have("pacman"):
        _, out = capture(["bash", "-c", "pacman -Qkk 2>&1"])
        problem_lines = [l for l in out.splitlines() if l.strip() and not l.strip().endswith("0 missing files")]
        checks.append(("Package file integrity clean", len(problem_lines) == 0, "medium", f"{len(problem_lines)} package(s) have modified/missing files"))
    elif have("debsums"):
        code, _ = capture(["sudo", "debsums", "-c"])
        checks.append(("Package file integrity clean", code == 0, "medium", "debsums found modified package files"))

    # --- SUID/SGID audit ---
    _, suid_out = capture(["bash", "-c", "find / -xdev -type f \\( -perm -4000 -o -perm -2000 \\) 2>/dev/null"])
    suid_files = [l for l in suid_out.splitlines() if l.strip()]
    known_safe_dirs = ("/usr/bin", "/usr/sbin", "/usr/lib", "/bin", "/sbin")
    unusual_suid = [f for f in suid_files if not f.startswith(known_safe_dirs)]
    checks.append(("No SUID/SGID binaries in unusual locations", len(unusual_suid) == 0, "medium", f"{len(unusual_suid)} SUID/SGID binarie(s) found outside standard system directories"))

    # --- Deep scans (optional) ---
    deep_issues: list[str] = []
    if deep:
        if have("rkhunter"):
            code, out = capture(["sudo", "rkhunter", "--check", "--sk", "--report-warnings-only"])
            warnings = [l for l in out.splitlines() if "Warning" in l]
            checks.append(("rkhunter: no warnings", len(warnings) == 0, "high", f"rkhunter found {len(warnings)} warning(s)"))
            deep_issues.extend(warnings[:10])

        if have("clamscan"):
            update_virus_definitions()
            scanned, infected = run_clamscan_parallel("full", ["/"])
            clean = infected == 0
            checks.append(("ClamAV: no infections found", clean, "high", f"ClamAV reported {infected} infected file(s) out of {scanned} scanned"))

        if have("lynis"):
            code, out = capture(["sudo", "lynis", "audit", "system", "--quick"])
            warn_lines = [l for l in out.splitlines() if "Warning" in l or "[ WARNED ]" in l]
            checks.append(("Lynis: no warnings", len(warn_lines) == 0, "medium", f"Lynis reported {len(warn_lines)} warning(s)"))
            deep_issues.extend(warn_lines[:10])

    # --- Score ---
    severity_weight = {"high": 3, "medium": 2, "low": 1}
    total_weight = 0
    earned_weight = 0
    issues: list[tuple[str, str]] = []  # (severity, message)

    for name, passed, severity, message in checks:
        weight = severity_weight[severity]
        total_weight += weight
        if passed:
            earned_weight += weight
        else:
            issues.append((severity, message))

    score = round((earned_weight / total_weight) * 100) if total_weight else 100

    # --- Output ---
    if score >= 85:
        color = "green"
    elif score >= 60:
        color = "yellow"
    else:
        color = "red"

    console.print(f"[bold {color}]Security score: {score}%[/bold {color}]")
    console.print()

    if not issues:
        console.print("[bold green]No issues found.[/bold green]")
    else:
        console.print("[bold]Issues found:[/bold]")
        order = {"high": 0, "medium": 1, "low": 2}
        for severity, message in sorted(issues, key=lambda x: order[x[0]]):
            sev_color = {"high": "red", "medium": "yellow", "low": "dim"}[severity]
            console.print(f"  [{sev_color}]\\[{severity}][/{sev_color}] {message}")

    if deep_issues:
        console.print()
        console.print("[bold]Scan findings:[/bold]")
        for line in deep_issues:
            console.print(f"  {line.strip()}")

    if not deep:
        console.print()
        console.print("[dim]Run 'rudra security scan --deep' to also run rkhunter/clamav/lynis scans (slower).[/dim]")
