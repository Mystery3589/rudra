"""Setup section: security — firewall, fail2ban, AppArmor, ClamAV, SSH hardening, DNS."""

from rudra.setup._app import console
from rudra.setup.helpers import (
    ask_choice, ask_multi, ask_section, info, ok, section_header,
    section_skip, warn,
)
from rudra.shell import have, run, capture


def setup_security() -> None:
    section_header("Security", "Set up firewall, fail2ban, AppArmor, AV, SSH hardening, and secure DNS.")

    if not ask_section("Security"):
        section_skip("Security")
        return

    parts = ask_multi(
        "Which security components do you want?",
        [
            "Firewall (firewalld/ufw)",
            "fail2ban (brute-force protection)",
            "AppArmor (mandatory access control)",
            "ClamAV (antivirus)",
            "rkhunter + chkrootkit (rootkit detection)",
            "Lynis (security audit)",
            "SSH hardening",
            "Secure DNS (Quad9 / Cloudflare)",
        ],
        defaults=[0, 1, 5, 6, 7],
    )

    if not parts:
        section_skip("Security (nothing selected)")
        return

    # Delegate package install to the security module which already knows per-distro pkg names
    stack_parts = [
        p.split(" ")[0].lower()
        for p in parts
        if not p.startswith("SSH") and not p.startswith("Secure DNS")
    ]
    stack_map = {
        "firewall": "firewall",
        "fail2ban": "fail2ban",
        "apparmor": "apparmor",
        "clamav": "clamav",
        "rkhunter": "rkhunter",
        "lynis": "lynis",
    }
    tools_to_install = [stack_map[s] for s in stack_parts if s in stack_map]
    # Also add chkrootkit alongside rkhunter
    if "rkhunter" in tools_to_install:
        tools_to_install.append("chkrootkit")

    if tools_to_install:
        from rudra.security.packages import install as sec_install
        sec_install(tools=tools_to_install, setup=True)
        for tool in tools_to_install:
            ok(f"Set up: {tool}")

    if "SSH hardening" in parts:
        _harden_ssh()

    if "Secure DNS (Quad9 / Cloudflare)" in parts:
        _setup_dns()


def _harden_ssh() -> None:
    console.print()
    console.print("  [bold]SSH Hardening[/bold]")

    sshd_config = "/etc/ssh/sshd_config"
    if not have("sshd") and not have("ssh"):
        warn("SSH server not found — skipping SSH hardening.")
        return

    changes = ask_multi(
        "Which SSH hardening steps do you want?",
        [
            "Disable root login (PermitRootLogin no)",
            "Disable password authentication (use keys only)",
            "Change SSH port from 22",
        ],
        defaults=[0],
    )

    for change in changes:
        if change == "Disable root login (PermitRootLogin no)":
            run(
                f"sudo sed -i 's/^#*PermitRootLogin.*/PermitRootLogin no/' {sshd_config}",
                "Disabling root SSH login", shell=True, check=False,
            )
            ok("PermitRootLogin no")

        elif change == "Disable password authentication (use keys only)":
            from rudra.setup.helpers import warn as hw
            hw("Make sure your SSH key is already in ~/.ssh/authorized_keys before applying this!")
            import typer
            if typer.confirm("  Confirmed — I have SSH key auth set up already?", default=False):
                run(
                    f"sudo sed -i 's/^#*PasswordAuthentication.*/PasswordAuthentication no/' {sshd_config}",
                    "Disabling SSH password auth", shell=True, check=False,
                )
                ok("PasswordAuthentication no")

        elif change == "Change SSH port from 22":
            from rudra.setup.helpers import ask_text
            port = ask_text("New SSH port", default="2222")
            if port.isdigit():
                run(
                    f"sudo sed -i 's/^#*Port.*/Port {port}/' {sshd_config}",
                    f"Changing SSH port to {port}", shell=True, check=False,
                )
                ok(f"SSH port set to {port}. Update your firewall rules accordingly.")

    # Restart sshd
    run(["sudo", "systemctl", "restart", "sshd"], "Restarting sshd", check=False)
    ok("sshd restarted.")


def _setup_dns() -> None:
    console.print()
    console.print("  [bold]Secure DNS[/bold]")

    provider = ask_choice(
        "Which DNS provider?",
        ["Quad9 (privacy + malware-blocking)", "Cloudflare (1.1.1.1 — fast)", "Google (8.8.8.8)"],
        default=0,
    )

    name_map = {"Quad9 (privacy + malware-blocking)": "quad9", "Cloudflare (1.1.1.1 — fast)": "cloudflare", "Google (8.8.8.8)": "google"}
    from rudra.security.dns import dns_set
    dns_set(name_map[provider])
    ok(f"DNS set to {provider}.")
