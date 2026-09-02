"""Aggregate recon report: run every available tool against a target and
present one consolidated, readable report. Registered as 'rudra recon <target>'
in main.py. Individual tools are under 'rudra recon-tools <tool> <target>'.

Output modes:
  (default)   Rich terminal output
  --json      Machine-readable JSON to stdout
  --html      Self-contained HTML file (path echoed to stdout)
"""

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import typer

from rudra.recon._app import console
from rudra.recon.tools import (
    run_dns_lookup,
    run_endpoint_probe,
    run_historical,
    run_http_headers,
    run_ping,
    run_port_scan,
    run_tech_fingerprint,
    run_tech_fingerprint_deep,
    run_tls_info,
    run_traceroute,
    run_vuln_scan,
    run_whois,
)

# ── Rich markup stripper (for JSON / HTML plain text) ─────────────────────────

_RICH_TAG_RE = re.compile(r"\[/?[^\[\]]*\]")

def _strip_rich(text: str) -> str:
    return _RICH_TAG_RE.sub("", text)


# ── Section runner: collect lines + optionally print them ─────────────────────

def _run_section(
    title: str,
    fn,
    *args,
    print_output: bool = True,
    **kwargs,
) -> list[str]:
    lines = fn(*args, **kwargs)
    if print_output:
        console.print()
        console.print(f"[bold cyan]── {title} ──[/bold cyan]")
        if not lines:
            console.print("  [dim](no output)[/dim]")
        else:
            for line in lines:
                console.print(line)
    return lines


# ── JSON output ───────────────────────────────────────────────────────────────

def _emit_json(target: str, sections: dict[str, list[str]]) -> None:
    out = {
        "target": target,
        "generated": datetime.now(timezone.utc).isoformat(),
        "sections": {
            k: [_strip_rich(line) for line in v]
            for k, v in sections.items()
        },
    }
    print(json.dumps(out, indent=2))


# ── HTML output ───────────────────────────────────────────────────────────────

_HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rudra Recon — {target}</title>
<style>
  :root {{
    --bg: #0d1117; --surface: #161b22; --border: #30363d;
    --text: #c9d1d9; --muted: #8b949e;
    --cyan: #58a6ff; --green: #3fb950; --red: #f85149; --yellow: #d29922;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ background: var(--bg); color: var(--text); font-family: ui-monospace, 'Cascadia Code', 'Fira Code', monospace; font-size: 14px; line-height: 1.6; padding: 2rem; }}
  h1 {{ color: var(--cyan); margin-bottom: .25rem; font-size: 1.4rem; }}
  .meta {{ color: var(--muted); margin-bottom: 2rem; font-size: .85rem; }}
  .section {{ background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 1rem 1.25rem; margin-bottom: 1.25rem; }}
  .section-title {{ color: var(--cyan); font-weight: bold; margin-bottom: .75rem; font-size: 1rem; border-bottom: 1px solid var(--border); padding-bottom: .5rem; }}
  .line {{ white-space: pre-wrap; word-break: break-all; padding: 1px 0; }}
  .line.green {{ color: var(--green); }}
  .line.red {{ color: var(--red); }}
  .line.yellow {{ color: var(--yellow); }}
  .line.dim {{ color: var(--muted); }}
  .empty {{ color: var(--muted); font-style: italic; }}
</style>
</head>
<body>
<h1>Recon — {target}</h1>
<p class="meta">Generated {generated} · rudra recon</p>
{sections_html}
</body>
</html>
"""

_RICH_COLOUR_MAP = [
    (re.compile(r"\[green\](.*?)\[/green\]", re.DOTALL), r'<span class="green">\1</span>'),
    (re.compile(r"\[red\](.*?)\[/red\]", re.DOTALL),     r'<span class="red">\1</span>'),
    (re.compile(r"\[yellow\](.*?)\[/yellow\]", re.DOTALL),r'<span class="yellow">\1</span>'),
    (re.compile(r"\[bold red\](.*?)\[/bold red\]", re.DOTALL), r'<span class="red"><b>\1</b></span>'),
    (re.compile(r"\[dim\](.*?)\[/dim\]", re.DOTALL),     r'<span class="dim">\1</span>'),
    (re.compile(r"\[bold[^\]]*\](.*?)\[/bold[^\]]*\]", re.DOTALL), r'<b>\1</b>'),
]

def _rich_to_html(text: str) -> str:
    for pat, repl in _RICH_COLOUR_MAP:
        text = pat.sub(repl, text)
    text = _RICH_TAG_RE.sub("", text)  # strip any remaining tags
    return text


def _build_html(target: str, sections: dict[str, list[str]]) -> str:
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    section_blocks: list[str] = []
    for title, lines in sections.items():
        inner = ""
        if not lines:
            inner = '<p class="empty">(no output)</p>'
        else:
            inner = "\n".join(
                f'<div class="line">{_rich_to_html(line)}</div>'
                for line in lines
            )
        section_blocks.append(
            f'<div class="section"><div class="section-title">{title}</div>{inner}</div>'
        )
    return _HTML_TEMPLATE.format(
        target=target,
        generated=generated,
        sections_html="\n".join(section_blocks),
    )


def _emit_html(target: str, sections: dict[str, list[str]], out_path: Path) -> None:
    html = _build_html(target, sections)
    out_path.write_text(html, encoding="utf-8")
    console.print(f"[green]HTML report saved:[/green] {out_path}")


# ── Main report entry point ───────────────────────────────────────────────────

def recon(
    target: str = typer.Argument(..., help="Target host/IP/domain to recon."),
    fast: bool = typer.Option(False, "--fast", help="Faster/lighter scans (fewer ports)."),
    vuln: bool = typer.Option(
        False, "--vuln",
        help="Also check for known vulnerabilities (nmap NSE + nikto). Slow.",
    ),
    no_trace: bool = typer.Option(False, "--no-trace", help="Skip traceroute."),
    hist: bool = typer.Option(False, "--hist", help="Include crt.sh + Wayback Machine historical intel."),
    deep: bool = typer.Option(False, "--deep", help="Include deep tech fingerprint (JS globals, favicon hash)."),
    output_json: bool = typer.Option(False, "--json", help="Output machine-readable JSON to stdout."),
    output_html: str = typer.Option(
        "", "--html",
        help="Write a self-contained HTML report to this path (e.g. --html report.html).",
    ),
) -> None:
    """Run every recon tool against TARGET and print one consolidated report.

    Covers: ping (IPv4+IPv6), DNS (A/AAAA/MX/NS/TXT/CAA/SRV/DNSSEC), WHOIS
    (with domain age), ports/services, HTTP (security score, CDN/WAF, timing,
    cookies), TLS cert (expiry countdown, SANs, cipher), technologies,
    well-known endpoints. Optionally: --vuln (nmap NSE + nikto), --hist
    (crt.sh + Wayback), --deep (JS globals + favicon hash), --json, --html.
    """
    silent = output_json  # suppress Rich output when writing JSON
    if not silent:
        console.print(f"[bold green]Recon report for {target}[/bold green]")
        console.print("[dim]Only use this against systems you own or are authorized to test.[/dim]")

    sections: dict[str, list[str]] = {}

    def _s(title: str, fn, *args, **kwargs) -> None:
        lines = fn(*args, **kwargs)
        sections[title] = lines
        if not silent:
            console.print()
            console.print(f"[bold cyan]── {title} ──[/bold cyan]")
            for line in lines:
                console.print(line)

    _s("Ping",                   run_ping,               target)
    _s("DNS",                    run_dns_lookup,         target)
    _s("WHOIS",                  run_whois,              target)
    _s("Ports / Services",       run_port_scan,          target, fast=fast)
    _s("HTTP Headers & Security",run_http_headers,       target)
    _s("TLS Certificate",        run_tls_info,           target)
    _s("Technologies",           run_tech_fingerprint,   target)

    if deep:
        _s("Technologies (deep)", run_tech_fingerprint_deep, target)

    _s("Well-known Endpoints",   run_endpoint_probe,     target)

    if not no_trace:
        _s("Traceroute",         run_traceroute,         target)

    if hist:
        if not silent:
            console.print()
            console.print("[dim]Fetching historical intel (crt.sh + Wayback)...[/dim]")
        _s("Historical Intel",   run_historical,         target)

    if vuln:
        if not silent:
            console.print()
            console.print("[dim]Running vulnerability checks — this can take a few minutes...[/dim]")
        _s("Known Vulnerabilities", run_vuln_scan,       target)

    if not silent:
        console.print()
        console.print("[bold green]Recon complete.[/bold green]")

    # ── Output modes ──────────────────────────────────────────────────────────
    if output_json:
        _emit_json(target, sections)

    if output_html:
        _emit_html(target, sections, Path(output_html))
