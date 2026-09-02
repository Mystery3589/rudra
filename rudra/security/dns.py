"""Secure DNS shortcuts (Quad9 / Cloudflare / Google)."""

import typer

from rudra.shell import capture, have, run
from rudra.security._app import app, console

dns_app = typer.Typer(help="Secure DNS shortcuts (Quad9 / Cloudflare).")
app.add_typer(dns_app, name="dns")

DNS_PROVIDERS = {
    "quad9": ["9.9.9.9", "149.112.112.112"],
    "cloudflare": ["1.1.1.1", "1.0.0.1"],
    "google": ["8.8.8.8", "8.8.4.4"],
}


@dns_app.command("status")
def dns_status():
    """Show current DNS configuration."""
    if have("resolvectl"):
        run(["resolvectl", "status"], "DNS status (systemd-resolved)", check=False)
    else:
        run(["cat", "/etc/resolv.conf"], "Current /etc/resolv.conf", check=False)


@dns_app.command("set")
def dns_set(provider: str):
    """Set secure DNS (quad9, cloudflare, or google)."""
    provider = provider.lower()
    if provider not in DNS_PROVIDERS:
        console.print(f"[bold red]Unknown provider '{provider}'. Choose from: {', '.join(DNS_PROVIDERS)}[/bold red]")
        raise typer.Exit(1)

    servers = DNS_PROVIDERS[provider]

    if have("resolvectl"):
        # Find the default link (best-effort: use the link with a default route)
        code, out = capture(["bash", "-c", "ip route show default | awk '{print $5}' | head -1"])
        link = out.strip() or "eth0"
        cmd = ["sudo", "resolvectl", "dns", link, *servers]
        run(cmd, f"Setting DNS to {provider} ({', '.join(servers)}) on {link}")
        run(["sudo", "resolvectl", "domain", link, "~."], "Routing all DNS through this resolver")
    else:
        content = "\n".join(f"nameserver {s}" for s in servers) + "\n"
        console.print(f"[bold cyan]==> Writing /etc/resolv.conf ({provider})[/bold cyan]")
        run(f"sudo tee /etc/resolv.conf > /dev/null << 'EOF'\n{content}EOF", shell=True)

    console.print(f"[bold green]DNS set to {provider}: {', '.join(servers)}[/bold green]")
