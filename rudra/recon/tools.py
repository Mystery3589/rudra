"""Individual recon tools. Each one works standalone
('rudra recon-tools ports <target>') and is also called by the aggregate
report ('rudra recon <target>'). Every run_X() function returns a clean,
already-parsed list of display lines (Rich-markup-escaped) rather than a raw
tool dump — the goal is a report you can actually read, not a log file.
"""

import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.client import HTTPResponse

import typer
from rich.markup import escape
from rich.table import Table

from rudra.shell import capture, ensure_tool, have, run
from rudra.recon._app import app, console

DNS_RECORD_TYPES = ["A", "AAAA", "MX", "NS", "TXT", "CNAME", "CAA", "SOA", "SRV"]

_SECURITY_HEADERS = [
    "strict-transport-security",
    "content-security-policy",
    "x-frame-options",
    "x-content-type-options",
    "referrer-policy",
    "permissions-policy",
    "cross-origin-opener-policy",
]

_SECURITY_HEADER_RISKS = {
    "strict-transport-security": ("HSTS", "High", "Forces HTTPS — prevents SSL stripping attacks."),
    "content-security-policy": ("CSP", "Medium", "Restricts resource loading — reduces XSS exposure."),
    "x-frame-options": ("XFO", "Medium", "Prevents clickjacking via iframe embedding."),
    "x-content-type-options": ("XCTO", "Low", "Stops MIME-type sniffing."),
    "referrer-policy": ("Referrer-Policy", "Low", "Controls how much referrer info is sent."),
    "permissions-policy": ("Permissions-Policy", "Low", "Restricts browser feature access (camera, mic, etc.)."),
    "cross-origin-opener-policy": ("COOP", "Low", "Isolates browsing context — mitigates XS-Leaks."),
}

_CVE_RE = re.compile(r"CVE-\d{4}-\d{4,7}")

# ── CDN / WAF / reverse-proxy fingerprinting ──────────────────────────────────

_CDN_SIGNATURES: list[tuple[str, str]] = [
    # (header_or_pattern, label)
    ("x-vercel-id",          "Vercel"),
    ("x-vercel-cache",       "Vercel"),
    ("server:vercel",        "Vercel"),
    ("x-netlify",            "Netlify"),
    ("x-nf-request-id",      "Netlify"),
    ("server:cloudflare",    "Cloudflare"),
    ("cf-ray",               "Cloudflare"),
    ("x-amz-cf-id",          "AWS CloudFront"),
    ("x-cache:hit from cloudfront", "AWS CloudFront"),
    ("x-served-by",          "Fastly"),
    ("x-fastly-request-id",  "Fastly"),
    ("server:akamaighost",   "Akamai"),
    ("x-akamai-transformed", "Akamai"),
    ("x-azure-ref",          "Azure CDN"),
    ("server:awselb",        "AWS ELB"),
    ("server:nginx",         "nginx"),
    ("server:apache",        "Apache"),
    ("server:caddy",         "Caddy"),
    ("x-powered-by:express", "Express.js"),
    ("x-powered-by:next.js", "Next.js"),
    ("x-pingback",           "WordPress"),
]

_WAF_SIGNATURES: list[tuple[str, str]] = [
    ("x-sucuri-id",           "Sucuri WAF"),
    ("x-sucuri-cache",        "Sucuri WAF"),
    ("server:sucuri",         "Sucuri WAF"),
    ("x-fw-hash",             "Wordfence"),
    ("x-powered-by:waf",      "Generic WAF"),
    ("x-modsec",              "ModSecurity"),
    ("x-protected-by",        "WAF (generic)"),
]

# ── Technology fingerprinting ─────────────────────────────────────────────────

# (pattern_in_html_or_headers, technology_label, category)
_TECH_SIGNATURES: list[tuple[str, str, str]] = [
    # Frameworks / runtimes via headers
    (r"x-powered-by:next\.js",          "Next.js",     "Framework"),
    (r"x-powered-by:express",           "Express.js",  "Framework"),
    (r"x-powered-by:php/",              "PHP",         "Runtime"),
    (r"x-powered-by:asp\.net",          "ASP.NET",     "Framework"),
    (r"x-powered-by:django",            "Django",      "Framework"),
    # Cookies
    (r"set-cookie:.*laravel_session",   "Laravel",     "Framework"),
    (r"set-cookie:.*django",            "Django",      "Framework"),
    (r"set-cookie:.*rails",             "Ruby on Rails", "Framework"),
    (r"set-cookie:.*jsessionid",        "Java EE",     "Framework"),
    # HTML body signals
    (r'content="next\.js',              "Next.js",     "Framework"),
    (r'__next',                         "Next.js",     "Framework"),
    (r'id="__nuxt"',                    "Nuxt.js",     "Framework"),
    (r'data-reactroot|data-react-',     "React",       "Frontend"),
    (r'ng-version=|ng-app=',            "Angular",     "Frontend"),
    (r'vue\.js|vue\.min\.js|__vue__',   "Vue.js",      "Frontend"),
    (r'svelte',                         "Svelte",      "Frontend"),
    (r'gatsby',                         "Gatsby",      "Framework"),
    (r'remix',                          "Remix",       "Framework"),
    (r'astro',                          "Astro",       "Framework"),
    (r'wordpress|wp-content|wp-json',   "WordPress",   "CMS"),
    (r'drupal',                         "Drupal",      "CMS"),
    (r'joomla',                         "Joomla",      "CMS"),
    (r'ghost',                          "Ghost",       "CMS"),
    (r'shopify',                        "Shopify",     "E-commerce"),
    (r'wix\.com',                       "Wix",         "Hosting"),
    (r'squarespace',                    "Squarespace", "Hosting"),
    (r'webflow',                        "Webflow",     "Hosting"),
    # Analytics / fonts
    (r'plausible\.io',                  "Plausible",   "Analytics"),
    (r'google-analytics\.com|gtag\(',   "Google Analytics", "Analytics"),
    (r'matomo\.js|piwik\.js',           "Matomo",      "Analytics"),
    (r'fonts\.googleapis\.com',         "Google Fonts","Fonts"),
    (r'use\.typekit\.net',              "Adobe Fonts", "Fonts"),
    # Compression (via headers only)
    (r"content-encoding:br",            "Brotli",      "Compression"),
    (r"content-encoding:gzip",          "gzip",        "Compression"),
    # HTTP version
    (r"__http2__",                      "HTTP/2",      "Protocol"),
    (r"__http3__",                      "HTTP/3",      "Protocol"),
]

# ── Well-known endpoints ──────────────────────────────────────────────────────

_WELL_KNOWN_PATHS: list[tuple[str, str]] = [
    ("/robots.txt",       "robots.txt"),
    ("/sitemap.xml",      "sitemap.xml"),
    ("/sitemap_index.xml","sitemap_index.xml"),
    ("/.well-known/security.txt", "security.txt"),
    ("/security.txt",     "security.txt (alt path)"),
    ("/favicon.ico",      "favicon.ico"),
    ("/manifest.json",    "manifest.json"),
    ("/.well-known/apple-app-site-association", "apple-app-site-association"),
    ("/ads.txt",          "ads.txt"),
    ("/humans.txt",       "humans.txt"),
    ("/crossdomain.xml",  "crossdomain.xml"),
]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _normalize_host(target: str) -> str:
    host = target.replace("https://", "").replace("http://", "")
    return host.split("/")[0].split(":")[0]


def _normalize_url(target: str) -> str:
    if target.startswith(("http://", "https://")):
        return target
    return f"https://{target}"


def _e(text: str) -> str:
    return escape(str(text))


def _timed_out(code: int, out: str) -> bool:
    return code == -1 and out.startswith("(timed out after")


def _fetch(url: str, timeout: int = 10, method: str = "GET") -> tuple[int, dict[str, str], str, float]:
    """Fetch a URL with stdlib urllib. Returns (status, headers_lower, body, elapsed_s).
    Returns (0, {}, '', 0.0) on connection failure."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, method=method)
    req.add_header("User-Agent", "rudra-recon/0.1 (github.com/Mystery3589/rudra)")
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            elapsed = time.monotonic() - t0
            hdrs = {k.lower(): v for k, v in resp.getheaders()}
            body = resp.read(65536).decode("utf-8", errors="replace")
            return resp.status, hdrs, body, elapsed
    except urllib.error.HTTPError as e:
        elapsed = time.monotonic() - t0
        hdrs = {k.lower(): v for k, v in e.headers.items()} if e.headers else {}
        return e.code, hdrs, "", elapsed
    except Exception:
        return 0, {}, "", 0.0


# ── Ports (nmap) ──────────────────────────────────────────────────────────────

_PORT_LINE_RE = re.compile(r"^(\d+)/(tcp|udp)\s+(\S+)\s+(\S+)\s*(.*)$")


def run_port_scan(target: str, fast: bool = False, full: bool = False) -> list[str]:
    if not have("nmap"):
        return ["nmap not installed — skipping port scan."]
    args = ["nmap", "-sV", "-T4"]
    if full:
        args += ["-p-"]
    elif fast:
        args += ["-F"]
    else:
        args += ["--top-ports", "1000"]
    args.append(_normalize_host(target))
    scan_timeout = 30 if fast else (300 if full else 60)
    code, out = capture(args, timeout=scan_timeout)
    if _timed_out(code, out):
        return [f"Port scan timed out after {scan_timeout}s. Try --fast, or a smaller port range."]

    open_ports = []
    for line in out.splitlines():
        m = _PORT_LINE_RE.match(line.strip())
        if m:
            port, proto, state, service, version = m.groups()
            if state == "open":
                open_ports.append((f"{port}/{proto}", service, version.strip()))

    if not open_ports:
        return ["No open ports found in the scanned range."]

    lines = [f"{len(open_ports)} open port(s):"]
    for port_proto, service, version in open_ports:
        version_part = f" — {_e(version)}" if version else ""
        lines.append(f"  {port_proto:10} {_e(service):12}{version_part}")
    return lines


@app.command()
def ports(
    target: str,
    fast: bool = typer.Option(False, "--fast", help="Scan only the most common ~100 ports (quicker)."),
    full: bool = typer.Option(False, "--full", help="Scan all 65535 ports (slow)."),
):
    """Port + service scan (nmap)."""
    if not ensure_tool("nmap", "nmap"):
        raise typer.Exit(1)
    for line in run_port_scan(target, fast=fast, full=full):
        console.print(line)


# ── DNS ───────────────────────────────────────────────────────────────────────

def run_dns_lookup(target: str) -> list[str]:
    host = _normalize_host(target)
    if not (have("dig") or have("host")):
        return ["Neither dig nor host is installed — skipping DNS lookup."]

    if have("dig"):
        records: dict[str, list[str]] = {}
        any_timed_out = False
        for rtype in DNS_RECORD_TYPES:
            code, out = capture(["dig", "+short", host, rtype], timeout=10)
            if _timed_out(code, out):
                any_timed_out = True
                continue
            values = [v for v in out.strip().splitlines() if v.strip()]
            if values:
                records[rtype] = values
        if not records:
            return ["DNS lookup timed out for all record types."] if any_timed_out else ["No DNS records found."]

        lines = []
        for rtype, values in records.items():
            for v in values:
                lines.append(f"  {rtype:6} {_e(v)}")

        # DNSSEC check
        code, out = capture(["dig", "+dnssec", "+short", host, "A"], timeout=10)
        if not _timed_out(code, out):
            if "rrsig" in out.lower():
                lines.append("  DNSSEC  enabled")
            else:
                lines.append("  DNSSEC  not detected")

        if any_timed_out:
            lines.append("  (some record types timed out and were skipped)")
        return lines

    code, out = capture(["host", host], timeout=10)
    if _timed_out(code, out):
        return ["DNS lookup timed out."]
    return [_e(line) for line in out.strip().splitlines()] or ["No DNS records found."]


@app.command()
def dns(target: str):
    """DNS record lookup (A/AAAA/MX/NS/TXT/CNAME/CAA/SOA/SRV + DNSSEC)."""
    console.print(f"[bold cyan]DNS records for {target}[/bold cyan]")
    for line in run_dns_lookup(target):
        console.print(line)


# ── WHOIS ─────────────────────────────────────────────────────────────────────

_WHOIS_FIELD_LABELS = {
    "registrar": "Registrar",
    "creation date": "Created",
    "registry expiry date": "Expires",
    "updated date": "Updated",
    "name server": "Name server",
    "domain status": "Status",
    "org": "Org",
    "country": "Country",
}


def _whois_age(created_str: str) -> str | None:
    """Parse a WHOIS creation date and return a human-readable age string."""
    formats = [
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
        "%d-%b-%Y",
        "%d/%m/%Y",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(created_str.strip(), fmt).replace(tzinfo=timezone.utc)
            age_days = (datetime.now(timezone.utc) - dt).days
            years, rem = divmod(age_days, 365)
            months = rem // 30
            if years > 0:
                return f"{years}y {months}mo old"
            return f"{months}mo old"
        except ValueError:
            continue
    return None


def run_whois(target: str) -> list[str]:
    if not have("whois"):
        return ["whois not installed — skipping."]
    host = _normalize_host(target)
    code, out = capture(["whois", host], timeout=10)
    if _timed_out(code, out):
        return ["WHOIS lookup timed out (the whois server may be unreachable or blocked)."]
    if not out.strip():
        return ["No WHOIS data returned."]

    seen: set[tuple[str, str]] = set()
    lines = []
    created_val: str | None = None
    for raw_line in out.splitlines():
        if ":" not in raw_line:
            continue
        key, _, val = raw_line.partition(":")
        key_l = key.strip().lower()
        val = val.strip()
        if key_l in _WHOIS_FIELD_LABELS and val:
            entry = (key_l, val)
            if entry in seen:
                continue
            seen.add(entry)
            label = _WHOIS_FIELD_LABELS[key_l]
            lines.append(f"  {label:13} {_e(val)}")
            if key_l == "creation date" and created_val is None:
                created_val = val

    if created_val:
        age = _whois_age(created_val)
        if age:
            lines.append(f"  {'Domain age':13} {age}")

    return lines if lines else ["No recognized WHOIS fields found (try '--full' for the raw record)."]


def run_whois_raw(target: str) -> str:
    if not have("whois"):
        return "whois not installed — skipping."
    host = _normalize_host(target)
    code, out = capture(["whois", host], timeout=10)
    if _timed_out(code, out):
        return "WHOIS lookup timed out (the whois server may be unreachable or blocked)."
    return out


@app.command()
def whois(
    target: str,
    full: bool = typer.Option(False, "--full", help="Show the full whois record instead of just the key fields."),
):
    """WHOIS lookup, with domain age."""
    if not ensure_tool("whois", "whois"):
        raise typer.Exit(1)
    console.print(f"[bold cyan]WHOIS for {target}[/bold cyan]")
    if full:
        console.print(_e(run_whois_raw(target)))
    else:
        for line in run_whois(target):
            console.print(line)


# ── HTTP headers + fingerprinting ─────────────────────────────────────────────

def _detect_cdn_waf(hdrs: dict[str, str], raw_header_blob: str) -> tuple[list[str], list[str]]:
    """Return (cdn_labels, waf_labels) detected from the header dict."""
    blob = raw_header_blob.lower()

    def _check(sigs: list[tuple[str, str]]) -> list[str]:
        found: list[str] = []
        seen: set[str] = set()
        for pattern, label in sigs:
            if label in seen:
                continue
            if ":" in pattern:
                hname, _, hval = pattern.partition(":")
                if hdrs.get(hname.lower(), "").lower().startswith(hval):
                    found.append(label)
                    seen.add(label)
            else:
                if pattern in blob:
                    found.append(label)
                    seen.add(label)
        return found

    return _check(_CDN_SIGNATURES), _check(_WAF_SIGNATURES)


def _detect_http_version(url: str) -> str:
    """Try to detect HTTP/2 or HTTP/3 via curl."""
    if have("curl"):
        code, out = capture(
            ["curl", "-sI", "--http2", "-o", "/dev/null", "-w", "%{http_version}", "-m", "5", url],
            timeout=8,
        )
        v = out.strip()
        if v == "2":
            return "HTTP/2"
        if v == "3":
            return "HTTP/3"
        if v.startswith("1"):
            return "HTTP/1.1"
    return "unknown"


def _score_security_headers(hdrs: dict[str, str]) -> tuple[int, list[tuple[str, bool, str, str, str]]]:
    """Returns (score_0_100, [(abbr, present, risk, explanation, header_name)])."""
    weights = {
        "strict-transport-security": 25,
        "content-security-policy": 20,
        "x-frame-options": 15,
        "x-content-type-options": 10,
        "referrer-policy": 10,
        "permissions-policy": 10,
        "cross-origin-opener-policy": 10,
    }
    total_weight = sum(weights.values())
    score_raw = 0
    details = []
    for h, (abbr, risk, explanation) in _SECURITY_HEADER_RISKS.items():
        present = h in hdrs
        if present:
            score_raw += weights[h]
        details.append((abbr, present, risk, explanation, h))
    score = round((score_raw / total_weight) * 100)
    return score, details


def run_http_headers(target: str) -> list[str]:
    url = _normalize_url(target)
    if not have("curl"):
        return ["curl not installed — skipping."]

    # Timing breakdown: DNS + TCP + TLS + TTFB via curl write-out
    timing_fmt = json.dumps({
        "dns": "%{time_namelookup}",
        "tcp": "%{time_connect}",
        "tls": "%{time_appconnect}",
        "ttfb": "%{time_starttransfer}",
        "total": "%{time_total}",
        "http_version": "%{http_version}",
        "redirect_url": "%{url_effective}",
    })
    code_curl, timing_raw = capture(
        ["curl", "-sI", "-m", "15", "-L",
         "-w", f"\n__TIMING__{timing_fmt}",
         "--user-agent", "rudra-recon/0.1",
         url],
        timeout=18,
    )

    timing_data: dict = {}
    header_blob = timing_raw
    if "__TIMING__" in timing_raw:
        header_blob, _, timing_json = timing_raw.partition("__TIMING__")
        try:
            timing_data = json.loads(timing_json.strip())
        except Exception:
            pass

    raw_lines = header_blob.strip().splitlines()
    status_line = raw_lines[0] if raw_lines else ""
    hdrs: dict[str, str] = {}
    for line in raw_lines[1:]:
        if ":" in line:
            k, _, v = line.partition(":")
            hdrs[k.strip().lower()] = v.strip()

    lines: list[str] = []

    # Status + redirect
    lines.append(f"  Status:      {_e(status_line.strip())}")
    if timing_data.get("redirect_url") and timing_data["redirect_url"] != url:
        lines.append(f"  Resolved to: {_e(timing_data['redirect_url'])}")

    # Server / HTTP version
    http_ver = f"HTTP/{timing_data['http_version']}" if timing_data.get("http_version") else _detect_http_version(url)
    if http_ver and http_ver != "HTTP/":
        lines.append(f"  Protocol:    {_e(http_ver)}")
    if "server" in hdrs:
        lines.append(f"  Server:      {_e(hdrs['server'])}")
    if "x-powered-by" in hdrs:
        lines.append(f"  Powered-by:  {_e(hdrs['x-powered-by'])}")

    # CDN / WAF
    raw_blob = "\n".join(f"{k}: {v}" for k, v in hdrs.items())
    cdns, wafs = _detect_cdn_waf(hdrs, raw_blob)
    if cdns:
        lines.append(f"  CDN/Proxy:   {_e(', '.join(cdns))}")
    if wafs:
        lines.append(f"  WAF:         {_e(', '.join(wafs))}")

    # Compression
    enc = hdrs.get("content-encoding", "")
    if enc:
        lines.append(f"  Compression: {_e(enc)}")

    # Timing
    if timing_data:
        def _ms(key: str) -> str:
            try:
                return f"{float(timing_data[key]) * 1000:.0f}ms"
            except Exception:
                return "?"
        lines.append("")
        lines.append("  Timing breakdown:")
        lines.append(f"    DNS lookup:  {_ms('dns')}")
        tcp_t = float(timing_data.get("tcp", 0)) - float(timing_data.get("dns", 0))
        lines.append(f"    TCP connect: {tcp_t * 1000:.0f}ms")
        tls_t = float(timing_data.get("tls", 0)) - float(timing_data.get("tcp", 0))
        if tls_t > 0:
            lines.append(f"    TLS handshake: {tls_t * 1000:.0f}ms")
        ttfb = float(timing_data.get("ttfb", 0))
        lines.append(f"    TTFB:        {_ms('ttfb')}")

    # Security score
    score, details = _score_security_headers(hdrs)
    lines.append("")
    colour = "green" if score >= 80 else ("yellow" if score >= 50 else "red")
    lines.append(f"  Security score: [{colour}]{score}/100[/{colour}]")
    lines.append("")
    lines.append("  Security headers:")
    for abbr, present, risk, explanation, hname in details:
        if present:
            lines.append(f"    [green]✔[/green] {abbr}")
        else:
            lines.append(f"    [red]✖[/red] {abbr}  [{risk} risk]  {explanation}")

    # Cookie analysis
    cookies = [v for k, v in hdrs.items() if k == "set-cookie"]
    if not cookies:
        # curl -sI doesn't always give multiple set-cookie — re-fetch with -sD
        code2, raw2 = capture(["curl", "-sb", "", "-sD", "-", "-o", "/dev/null", "-m", "10", "-L", url], timeout=13)
        cookies = re.findall(r"(?i)^set-cookie:\s*(.+)$", raw2, re.MULTILINE)
    if cookies:
        lines.append("")
        lines.append("  Cookies:")
        for cookie in cookies[:5]:
            flags = []
            cl = cookie.lower()
            if "secure" in cl:
                flags.append("[green]Secure[/green]")
            else:
                flags.append("[red]no Secure[/red]")
            if "httponly" in cl:
                flags.append("[green]HttpOnly[/green]")
            else:
                flags.append("[red]no HttpOnly[/red]")
            if "samesite=strict" in cl:
                flags.append("[green]SameSite=Strict[/green]")
            elif "samesite=lax" in cl:
                flags.append("[green]SameSite=Lax[/green]")
            else:
                flags.append("[yellow]SameSite?[/yellow]")
            name = cookie.split("=")[0].strip()
            lines.append(f"    {_e(name)}: {' '.join(flags)}")

    return lines


@app.command()
def http(target: str):
    """HTTP response headers, security score, CDN/WAF detection, timing, cookies."""
    console.print(f"[bold cyan]HTTP analysis for {target}[/bold cyan]")
    for line in run_http_headers(target):
        console.print(line)


# ── TLS certificate ───────────────────────────────────────────────────────────

def run_tls_info(target: str, port: int = 443) -> list[str]:
    if not have("openssl"):
        return ["openssl not installed — skipping."]
    host = _normalize_host(target)
    cmd = (
        f"echo | openssl s_client -connect {host}:{port} -servername {host} "
        f"2>/dev/null | openssl x509 -noout -subject -issuer -dates -fingerprint -ext subjectAltName 2>/dev/null"
    )
    code, out = capture(cmd, shell=True, timeout=10)
    if _timed_out(code, out):
        return [f"TLS connection to {_e(host)}:{port} timed out."]
    if not out.strip():
        return [f"No TLS certificate found on {_e(host)}:{port} (or connection failed)."]

    fields: dict[str, str] = {}
    san_lines: list[str] = []
    in_san = False
    for line in out.strip().splitlines():
        if "=" in line and not in_san:
            key, _, val = line.partition("=")
            fields[key.strip()] = val.strip()
        if "dns:" in line.lower() or "ip address:" in line.lower():
            san_lines.append(line.strip())

    lines = []
    if "subject" in fields:
        subj = fields["subject"]
        is_wildcard = "CN=*." in subj or "cn=*." in subj.lower()
        lines.append(f"  Subject:    {_e(subj)}")
        if is_wildcard:
            lines.append("  Wildcard:   yes")
    if "issuer" in fields:
        issuer = fields["issuer"]
        lines.append(f"  Issuer:     {_e(issuer)}")
        # infer auto-renewal
        if any(x in issuer for x in ["Let's Encrypt", "Google Trust", "ZeroSSL", "R3", "E1"]):
            lines.append("  Auto-renew: likely (short-lived CA)")

    if "notBefore" in fields:
        lines.append(f"  Valid from: {_e(fields['notBefore'])}")
    if "notAfter" in fields:
        lines.append(f"  Expires:    {_e(fields['notAfter'])}")
        try:
            expiry = datetime.strptime(fields["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            days_left = (expiry - datetime.now(timezone.utc)).days
            if days_left < 0:
                lines.append(f"  [bold red]Certificate EXPIRED {-days_left} day(s) ago[/bold red]")
            elif days_left < 30:
                lines.append(f"  [yellow]Expires in {days_left} day(s) — renew soon[/yellow]")
            else:
                lines.append(f"  Days left:  {days_left}")
        except ValueError:
            pass

    if san_lines:
        names = ", ".join(
            s.strip().lstrip("DNS:").lstrip("IP Address:") for s in san_lines[0].split(",")
        )
        lines.append(f"  SANs:       {_e(names[:120])}")

    # TLS version + cipher via openssl
    tls_cmd = (
        f"echo | openssl s_client -connect {host}:{port} -servername {host} 2>&1 | "
        f"grep -E 'Protocol|Cipher'"
    )
    _, tls_out = capture(tls_cmd, shell=True, timeout=10)
    for tline in tls_out.splitlines():
        tline = tline.strip()
        if tline.startswith("Protocol") or tline.startswith("Cipher"):
            k, _, v = tline.partition(":")
            lines.append(f"  {k.strip():11} {_e(v.strip())}")

    return lines if lines else ["Certificate found, but no recognized fields."]


@app.command()
def tls(target: str, port: int = typer.Option(443, "--port", "-p")):
    """TLS certificate info — subject, issuer, expiry, SANs, cipher suite."""
    console.print(f"[bold cyan]TLS certificate for {target}:{port}[/bold cyan]")
    for line in run_tls_info(target, port):
        console.print(line)


# ── Traceroute ────────────────────────────────────────────────────────────────

def run_traceroute(target: str) -> list[str]:
    host = _normalize_host(target)
    if have("traceroute"):
        code, out = capture(["traceroute", "-m", "20", "-w", "2", host], timeout=45)
    elif have("tracepath"):
        code, out = capture(["tracepath", host], timeout=45)
    else:
        return ["Neither traceroute nor tracepath is installed — skipping."]

    if _timed_out(code, out):
        return ["Traceroute timed out."]
    lines = out.strip().splitlines()
    return [f"  {_e(line)}" for line in lines] if lines else ["No route data returned."]


@app.command()
def traceroute(target: str):
    """Trace the network path to a target."""
    if not (have("traceroute") or have("tracepath")):
        if not ensure_tool("traceroute", "traceroute"):
            raise typer.Exit(1)
    console.print(f"[bold cyan]Traceroute to {target}[/bold cyan]")
    for line in run_traceroute(target):
        console.print(line)


# ── Ping ──────────────────────────────────────────────────────────────────────

_PING_STATS_RE = re.compile(
    r"(\d+) packets transmitted, (\d+) (?:packets )?received,.*?([\d.]+)% packet loss"
)
_PING_RTT_RE = re.compile(r"= ([\d.]+)/([\d.]+)/([\d.]+)")


def run_ping(target: str) -> list[str]:
    host = _normalize_host(target)
    if not have("ping"):
        return ["ping not installed — skipping."]

    lines: list[str] = []

    # IPv4
    code, out = capture(["ping", "-c", "4", "-W", "2", host], timeout=15)
    if not _timed_out(code, out):
        stats_match = _PING_STATS_RE.search(out)
        if stats_match:
            sent, received, loss = stats_match.groups()
            reachable = int(received) > 0
            lines.append(f"  IPv4 reachable: {'yes' if reachable else 'no'} (packet loss: {loss}%)")
            rtt_match = _PING_RTT_RE.search(out)
            if rtt_match:
                rtt_min, rtt_avg, rtt_max = rtt_match.groups()
                lines.append(f"  Latency (min/avg/max): {rtt_min}/{rtt_avg}/{rtt_max} ms")
        else:
            lines.append(f"  IPv4: no reply from {_e(host)} (host appears down or blocking ICMP).")
    else:
        lines.append("  IPv4 ping timed out.")

    # IPv6
    if have("ping6") or have("ping"):
        ping_cmd = "ping6" if have("ping6") else "ping"
        code6, out6 = capture([ping_cmd, "-6", "-c", "2", "-W", "2", host], timeout=8)
        if not _timed_out(code6, out6):
            stats6 = _PING_STATS_RE.search(out6)
            if stats6 and int(stats6.group(2)) > 0:
                lines.append("  IPv6 reachable: yes")
            else:
                lines.append("  IPv6 reachable: no")

    return lines if lines else [f"  No ping data for {_e(host)}."]


@app.command()
def ping(target: str):
    """Basic reachability + latency check (IPv4 + IPv6)."""
    console.print(f"[bold cyan]Ping {target}[/bold cyan]")
    for line in run_ping(target):
        console.print(line)


# ── Technology fingerprinting ─────────────────────────────────────────────────

def run_tech_fingerprint(target: str) -> list[str]:
    """Detect frameworks, runtimes, CDNs, analytics, fonts by probing headers + HTML body."""
    url = _normalize_url(target)
    status, hdrs, body, _ = _fetch(url)
    if status == 0:
        # try http fallback
        url_http = url.replace("https://", "http://")
        status, hdrs, body, _ = _fetch(url_http)
    if status == 0:
        return ["Could not connect to target for technology fingerprinting."]

    # Build a single blob with headers + body for regex matching
    header_blob = "\n".join(f"{k}: {v}" for k, v in hdrs.items()).lower()

    # HTTP version from headers
    if hdrs.get(":status"):
        header_blob += "\n__http2__"  # h2 uses pseudo-headers

    # Compression
    enc = hdrs.get("content-encoding", "")
    if enc:
        header_blob += f"\ncontent-encoding:{enc.lower()}"

    combined = header_blob + "\n" + body.lower()

    detected: dict[str, list[str]] = {}  # category -> [labels]
    seen: set[str] = set()
    for pattern, label, category in _TECH_SIGNATURES:
        if label in seen:
            continue
        if re.search(pattern, combined):
            detected.setdefault(category, []).append(label)
            seen.add(label)

    if not detected:
        return ["No specific technologies detected from headers/body."]

    lines: list[str] = []
    for category in ["Hosting", "Framework", "Frontend", "CMS", "E-commerce", "Runtime",
                     "Analytics", "Fonts", "Compression", "Protocol"]:
        if category in detected:
            lines.append(f"  {category:13} {', '.join(detected[category])}")
    for category, labels in detected.items():
        if category not in ["Hosting", "Framework", "Frontend", "CMS", "E-commerce",
                             "Runtime", "Analytics", "Fonts", "Compression", "Protocol"]:
            lines.append(f"  {category:13} {', '.join(labels)}")
    return lines


@app.command()
def tech(target: str):
    """Detect frameworks, runtimes, CDNs, analytics, fonts."""
    console.print(f"[bold cyan]Technology fingerprint for {target}[/bold cyan]")
    for line in run_tech_fingerprint(target):
        console.print(line)


# ── Well-known endpoints ──────────────────────────────────────────────────────

def run_endpoint_probe(target: str) -> list[str]:
    """Check for common well-known paths. Only HTTP 200 counts as 'found'."""
    url_base = _normalize_url(target).rstrip("/")
    found: list[str] = []
    missing: list[str] = []
    seen_labels: set[str] = set()

    for path, label in _WELL_KNOWN_PATHS:
        if label in seen_labels:
            continue
        status, _, _, _ = _fetch(f"{url_base}{path}", timeout=8)
        if status == 200:
            found.append(label)
            seen_labels.add(label)
        else:
            if label not in seen_labels:
                missing.append(label)

    lines: list[str] = []
    if found:
        lines.append("  Found:")
        for f in found:
            lines.append(f"    [green]✔[/green] {f}")
    if missing:
        lines.append("  Not found:")
        for m in missing:
            lines.append(f"    [dim]✖ {m}[/dim]")
    if not found and not missing:
        lines.append("  Could not reach target.")
    return lines


@app.command()
def endpoints(target: str):
    """Check for well-known paths: robots.txt, sitemap, security.txt, etc."""
    console.print(f"[bold cyan]Well-known endpoints for {target}[/bold cyan]")
    for line in run_endpoint_probe(target):
        console.print(line)


# ── Vulnerability scan (nmap NSE vuln scripts + nikto) ───────────────────────

_NSE_SCRIPT_HEADER_RE = re.compile(r"^\|\s([\w.\-]+):\s*$")
_NIKTO_METADATA_PREFIXES = (
    "target ip:", "target hostname:", "target port:", "start time:", "end time:",
    "server:", "no web server found",
)


def _parse_nmap_vuln_blocks(out: str) -> list[dict]:
    blocks: list[tuple[str, list[str]]] = []
    current_script: str | None = None
    current_lines: list[str] = []

    for line in out.splitlines():
        header_match = _NSE_SCRIPT_HEADER_RE.match(line)
        if header_match:
            if current_script is not None:
                blocks.append((current_script, current_lines))
            current_script = header_match.group(1)
            current_lines = []
            continue
        if current_script is not None:
            if line.startswith("|") or line.startswith("|_"):
                current_lines.append(line)
            else:
                blocks.append((current_script, current_lines))
                current_script = None
                current_lines = []
    if current_script is not None:
        blocks.append((current_script, current_lines))

    findings = []
    for script_name, lines in blocks:
        block_text = "\n".join(lines)
        if "VULNERABLE:" not in block_text:
            continue
        title = None
        for i, line in enumerate(lines):
            if "VULNERABLE:" in line:
                for nxt in lines[i + 1:]:
                    stripped = nxt.lstrip("|_ \t")
                    if stripped and not stripped.startswith(("State:", "IDs:")):
                        title = stripped
                        break
                break
        cves = sorted(set(_CVE_RE.findall(block_text)))
        findings.append({"script": script_name, "title": title or script_name, "cves": cves})

    return findings


def run_vuln_scan(target: str, port: int | None = None, timeout_seconds: int = 300) -> list[str]:
    host = _normalize_host(target)
    lines: list[str] = []

    if have("nmap"):
        args = ["nmap", "-sV", "--script", "vuln"]
        if port:
            args += ["-p", str(port)]
        else:
            args += ["--top-ports", "200"]
        args.append(host)
        code, out = capture(args, timeout=timeout_seconds)

        if _timed_out(code, out):
            lines.append(f"  nmap: scan timed out after {timeout_seconds}s — results incomplete.")
        else:
            findings = _parse_nmap_vuln_blocks(out)
            if findings:
                lines.append(f"  nmap: {len(findings)} potential issue(s) found:")
                for f in findings:
                    cve_part = f" ({', '.join(f['cves'])})" if f["cves"] else ""
                    lines.append(f"    - {_e(f['title'])}{_e(cve_part)} {_e('[' + f['script'] + ']')}")
            else:
                lines.append("  nmap: no known vulnerabilities flagged on the scanned ports.")
    else:
        lines.append("  nmap not installed — skipping vulnerability script scan.")

    if have("nikto"):
        url = _normalize_url(target)
        args = ["nikto", "-h", url, "-Tuning", "x1234567890ab"]
        code, out = capture(args, timeout=timeout_seconds)
        if _timed_out(code, out):
            lines.append(f"  nikto: scan timed out after {timeout_seconds}s — results incomplete.")
        else:
            findings = [
                line.strip() for line in out.splitlines()
                if line.strip().startswith("+")
                and "nikto v" not in line.strip().lower()
                and "host(s) tested" not in line.strip().lower()
                and "requests:" not in line.strip().lower()
                and not line.strip().lower().lstrip("+ ").startswith(_NIKTO_METADATA_PREFIXES)
            ]
            if findings:
                lines.append(f"  nikto: {len(findings)} finding(s):")
                for f in findings[:20]:
                    lines.append(f"    {_e(f)}")
                if len(findings) > 20:
                    lines.append(f"    ... and {len(findings) - 20} more (run 'rudra recon-tools vuln' for the full list)")
            else:
                lines.append("  nikto: no findings, or no web server detected.")
    else:
        lines.append("  nikto not installed — skipping web vulnerability scan (optional; 'rudra install nikto').")

    return lines


@app.command()
def vuln(
    target: str,
    port: int = typer.Option(None, "--port", "-p", help="Limit the nmap vuln scripts to a single port."),
    timeout_seconds: int = typer.Option(300, "--timeout", help="Max seconds to let the scan run."),
):
    """Check for known vulnerabilities (nmap NSE vuln scripts + nikto). Slow."""
    console.print(f"[bold cyan]Vulnerability scan for {target}[/bold cyan]")
    console.print("[dim]This runs nmap's vulnerability-detection scripts and nikto — can take a while.[/dim]")
    console.print("[dim]Only use this against systems you own or are authorized to test.[/dim]")
    for line in run_vuln_scan(target, port=port, timeout_seconds=timeout_seconds):
        console.print(line)

# ── Phase 3: Deeper technology fingerprinting ─────────────────────────────────

# Generator meta tags: <meta name="generator" content="...">
_GENERATOR_RE = re.compile(r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)["\']', re.IGNORECASE)
# JS globals that reliably indicate a framework
_JS_GLOBALS_RE = re.compile(
    r'\b(window\.__NEXT_DATA__|window\.__nuxt__|window\.angular|window\.Vue|'
    r'window\.Svelte|window\.React|__gatsby|window\.__remix_manifest|'
    r'window\.Astro|window\.Turbo|Stimulus\.Application)\b'
)
_JS_GLOBALS_MAP = {
    "window.__NEXT_DATA__":       ("Next.js",  "Framework"),
    "window.__nuxt__":            ("Nuxt.js",  "Framework"),
    "window.angular":             ("Angular",  "Frontend"),
    "window.Vue":                 ("Vue.js",   "Frontend"),
    "window.Svelte":              ("Svelte",   "Frontend"),
    "window.React":               ("React",    "Frontend"),
    "__gatsby":                   ("Gatsby",   "Framework"),
    "window.__remix_manifest":    ("Remix",    "Framework"),
    "window.Astro":               ("Astro",    "Framework"),
    "window.Turbo":               ("Hotwire",  "Framework"),
    "Stimulus.Application":       ("Stimulus", "Framework"),
}

# Inline <script src="..."> patterns that reveal frameworks
_SCRIPT_SRC_RE = re.compile(r'<script[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)
_SCRIPT_SRC_PATTERNS: list[tuple[str, str, str]] = [
    (r"/_next/",          "Next.js",  "Framework"),
    (r"/nuxt/",           "Nuxt.js",  "Framework"),
    (r"react(?:\.min)?\.js", "React", "Frontend"),
    (r"vue(?:\.min)?\.js", "Vue.js",  "Frontend"),
    (r"angular(?:\.min)?\.js", "Angular", "Frontend"),
    (r"svelte",           "Svelte",   "Frontend"),
    (r"gatsby",           "Gatsby",   "Framework"),
    (r"remix",            "Remix",    "Framework"),
    (r"wp-content",       "WordPress","CMS"),
    (r"wp-includes",      "WordPress","CMS"),
    (r"assets/application", "Ruby on Rails", "Framework"),
    (r"jquery(?:\.min)?\.js", "jQuery", "Library"),
    (r"bootstrap(?:\.min)?\.js", "Bootstrap", "UI Library"),
    (r"tailwind",         "Tailwind", "UI Library"),
    (r"alpinejs",         "Alpine.js","Frontend"),
    (r"htmx",             "htmx",     "Frontend"),
    (r"ember(?:\.min)?\.js", "Ember.js", "Frontend"),
    (r"backbone(?:\.min)?\.js", "Backbone.js", "Frontend"),
]

# Favicon hash (MurmurHash3 / Shodan-compatible). We implement MMH3 in pure
# Python so there's no dependency — the stdlib doesn't include it.

def _mmh3_32(data: bytes, seed: int = 0) -> int:
    """MurmurHash3 32-bit, same algorithm Shodan uses for favicon fingerprinting."""
    c1, c2 = 0xCC9E2D51, 0x1B873593
    length = len(data)
    h1 = seed & 0xFFFFFFFF
    nblocks = length // 4
    for i in range(nblocks):
        k1 = int.from_bytes(data[i * 4: i * 4 + 4], "little")
        k1 = (k1 * c1) & 0xFFFFFFFF
        k1 = ((k1 << 15) | (k1 >> 17)) & 0xFFFFFFFF
        k1 = (k1 * c2) & 0xFFFFFFFF
        h1 ^= k1
        h1 = ((h1 << 13) | (h1 >> 19)) & 0xFFFFFFFF
        h1 = (h1 * 5 + 0xE6546B64) & 0xFFFFFFFF
    tail = data[nblocks * 4:]
    k1 = 0
    tail_size = length & 3
    if tail_size >= 3:
        k1 ^= tail[2] << 16
    if tail_size >= 2:
        k1 ^= tail[1] << 8
    if tail_size >= 1:
        k1 ^= tail[0]
        k1 = (k1 * c1) & 0xFFFFFFFF
        k1 = ((k1 << 15) | (k1 >> 17)) & 0xFFFFFFFF
        k1 = (k1 * c2) & 0xFFFFFFFF
        h1 ^= k1
    h1 ^= length
    h1 ^= h1 >> 16
    h1 = (h1 * 0x85EBCA6B) & 0xFFFFFFFF
    h1 ^= h1 >> 13
    h1 = (h1 * 0xC2B2AE35) & 0xFFFFFFFF
    h1 ^= h1 >> 16
    # Return signed 32-bit (Shodan convention)
    return h1 if h1 < 0x80000000 else h1 - 0x100000000


def _favicon_hash(url_base: str) -> str | None:
    """Fetch /favicon.ico and return its Shodan-compatible MurmurHash3 as a string."""
    import base64
    import urllib.request, ssl
    favicon_url = url_base.rstrip("/") + "/favicon.ico"
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(favicon_url, headers={"User-Agent": "rudra-recon/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
            if resp.status != 200:
                return None
            raw = resp.read(131072)
    except Exception:
        return None
    encoded = base64.encodebytes(raw)  # encodebytes adds \n every 76 chars — Shodan uses this
    return str(_mmh3_32(encoded))


def run_tech_fingerprint_deep(target: str) -> list[str]:
    """Extended technology fingerprint: generator meta tags, JS globals,
    script src patterns, favicon MurmurHash3 (Shodan-compatible).
    Returns lines to append after the basic fingerprint."""
    url = _normalize_url(target)
    status, hdrs, body, _ = _fetch(url)
    if status == 0:
        status, hdrs, body, _ = _fetch(url.replace("https://", "http://"))
    if status == 0:
        return ["  Could not connect for deep fingerprinting."]

    detected: dict[str, set[str]] = {}

    def _add(label: str, category: str) -> None:
        detected.setdefault(category, set()).add(label)

    # Generator meta tag
    for m in _GENERATOR_RE.finditer(body):
        _add(m.group(1).strip(), "Generator")

    # JS globals in inline scripts
    for m in _JS_GLOBALS_RE.finditer(body):
        label, category = _JS_GLOBALS_MAP.get(m.group(1), (m.group(1), "Frontend"))
        _add(label, category)

    # <script src="..."> patterns
    for src_match in _SCRIPT_SRC_RE.finditer(body):
        src = src_match.group(1)
        for pattern, label, category in _SCRIPT_SRC_PATTERNS:
            if re.search(pattern, src, re.IGNORECASE):
                _add(label, category)

    lines: list[str] = []
    for category in ["Generator", "Framework", "Frontend", "Library", "UI Library"]:
        if category in detected:
            lines.append(f"  {category:13} {', '.join(sorted(detected[category]))}")
    for category, labels in detected.items():
        if category not in ["Generator", "Framework", "Frontend", "Library", "UI Library"]:
            lines.append(f"  {category:13} {', '.join(sorted(labels))}")

    # Favicon hash — independent of body fetch
    fav_hash = _favicon_hash(url)
    if fav_hash:
        lines.append(f"  Favicon hash  {fav_hash}")
        lines.append(f"  [dim]Shodan: https://www.shodan.io/search?query=http.favicon.hash:{fav_hash}[/dim]")

    return lines if lines else ["  No additional signals detected."]


@app.command()
def tech_deep(target: str):
    """Deep tech fingerprint: generator tags, JS globals, script srcs, favicon hash."""
    console.print(f"[bold cyan]Deep tech fingerprint for {target}[/bold cyan]")
    for line in run_tech_fingerprint_deep(target):
        console.print(line)


# ── Phase 7: Historical / passive intel (crt.sh, Wayback Machine) ─────────────

def _curl_json(url: str, timeout: int = 15) -> tuple[int, str]:
    """Fetch a URL via curl and return (returncode, stdout)."""
    code, out = capture(
        ["curl", "-s", "-m", str(timeout), "-A", "rudra-recon/0.1",
         "-H", "Accept: application/json", url],
        timeout=timeout + 3,
    )
    return code, out


def run_historical(target: str) -> list[str]:
    """Pull passive intel from crt.sh (subdomains + cert history) and the
    Wayback Machine (first/last seen). No API key required for either."""
    host = _normalize_host(target)
    lines: list[str] = []

    # ── crt.sh: certificate transparency logs ─────────────────────────────────
    lines.append("  Certificate transparency (crt.sh):")
    code, out = _curl_json(f"https://crt.sh/?q=%.{host}&output=json", timeout=15)
    if not out.strip() or "not in allowlist" in out:
        # try exact domain too
        code, out = _curl_json(f"https://crt.sh/?q={host}&output=json", timeout=15)

    if "not in allowlist" in out:
        lines.append("    crt.sh is not reachable from this environment — run locally.")
    elif out.strip():
        try:
            certs = json.loads(out)
            # Collect unique SANs / CNs (each entry may have newline-separated names)
            all_names: set[str] = set()
            issuers: list[tuple[str, str]] = []  # (not_before, issuer_name)
            for entry in certs:
                for name in entry.get("name_value", "").splitlines():
                    name = name.strip().lstrip("*.")
                    if name:
                        all_names.add(name)
                if entry.get("not_before") and entry.get("issuer_name"):
                    issuers.append((entry["not_before"], entry["issuer_name"]))

            subdomains = sorted(n for n in all_names if n != host and not n.startswith("www."))
            www_and_apex = sorted(n for n in all_names if n == host or n.startswith("www."))

            if www_and_apex:
                lines.append(f"    Apex/www: {', '.join(www_and_apex[:5])}")
            if subdomains:
                lines.append(f"    Subdomains ({len(subdomains)} unique):")
                for s in subdomains[:20]:
                    lines.append(f"      {_e(s)}")
                if len(subdomains) > 20:
                    lines.append(f"      ... and {len(subdomains) - 20} more")

            # Cert issuance history — earliest and most recent
            if issuers:
                issuers_sorted = sorted(issuers, key=lambda x: x[0])
                earliest_date, earliest_issuer = issuers_sorted[0]
                latest_date, latest_issuer = issuers_sorted[-1]
                lines.append(f"    Earliest cert: {_e(earliest_date[:10])} — {_e(earliest_issuer[:60])}")
                if latest_date != earliest_date:
                    lines.append(f"    Latest cert:   {_e(latest_date[:10])} — {_e(latest_issuer[:60])}")
                lines.append(f"    Total cert records: {len(certs)}")
        except (json.JSONDecodeError, KeyError):
            lines.append(f"    Could not parse crt.sh response.")
    else:
        lines.append("    No response from crt.sh.")

    # ── Wayback Machine: first/last snapshot ──────────────────────────────────
    lines.append("")
    lines.append("  Wayback Machine (archive.org):")
    wb_url = f"https://archive.org/wayback/available?url={host}"
    code, out = _curl_json(wb_url, timeout=10)

    if "not in allowlist" in out:
        lines.append("    archive.org is not reachable from this environment — run locally.")
    elif out.strip():
        try:
            wb = json.loads(out)
            snap = wb.get("archived_snapshots", {}).get("closest", {})
            if snap.get("available"):
                ts = snap.get("timestamp", "")
                snap_url = snap.get("url", "")
                # Format: YYYYMMDDHHMMSS
                if len(ts) >= 8:
                    ts_fmt = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
                    lines.append(f"    Closest snapshot: {_e(ts_fmt)}")
                if snap_url:
                    lines.append(f"    URL: {_e(snap_url)}")
            else:
                lines.append("    No snapshots found.")
        except (json.JSONDecodeError, KeyError):
            lines.append("    Could not parse Wayback Machine response.")
    else:
        lines.append("    No response from archive.org.")

    # ── CDN/IP history via crt.sh IPs (best-effort) ───────────────────────────
    # Note: full IP history requires SecurityTrails/Shodan (API key). We give
    # a hint pointing to the right place.
    lines.append("")
    lines.append("  [dim]Tip: for historical IPs and full subdomain enumeration, see:[/dim]")
    lines.append(f"  [dim]  https://securitytrails.com/domain/{host}/history/a[/dim]")
    lines.append(f"  [dim]  https://www.shodan.io/search?query=hostname:{host}[/dim]")

    return lines


@app.command()
def historical(target: str):
    """Passive intel: crt.sh certificate history + subdomains, Wayback Machine first/last seen."""
    console.print(f"[bold cyan]Historical intel for {target}[/bold cyan]")
    console.print("[dim]Uses crt.sh and archive.org — no API key required.[/dim]")
    for line in run_historical(target):
        console.print(line)


# ── Phase 8: Streaming port scan with live progress ───────────────────────────

def run_port_scan_live(
    target: str,
    fast: bool = False,
    full: bool = False,
) -> list[str]:
    """Like run_port_scan, but streams nmap output live so the user sees
    progress. Returns the same parsed list as run_port_scan for report use."""
    import subprocess
    import sys

    if not have("nmap"):
        return ["nmap not installed — skipping port scan."]

    host = _normalize_host(target)
    args = ["nmap", "-sV", "-T4", "--stats-every", "5s"]
    if full:
        args += ["-p-"]
    elif fast:
        args += ["-F"]
    else:
        args += ["--top-ports", "1000"]
    args.append(host)
    scan_timeout = 30 if fast else (300 if full else 60)

    open_ports: list[tuple[str, str, str]] = []
    console.print("[dim]  Starting nmap — progress lines will appear every ~5s[/dim]")

    try:
        proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        import signal, threading

        def _kill_after(seconds: int) -> None:
            import time as _time
            _time.sleep(seconds)
            try:
                proc.kill()
            except Exception:
                pass

        timer = threading.Thread(target=_kill_after, args=(scan_timeout,), daemon=True)
        timer.start()

        for line in proc.stdout:  # type: ignore[union-attr]
            line = line.rstrip()
            # Progress / stats lines from --stats-every
            if "Stats:" in line or "Timing:" in line or "%" in line:
                console.print(f"  [dim]{_e(line)}[/dim]")
                continue
            # Open port lines
            m = _PORT_LINE_RE.match(line.strip())
            if m:
                port, proto, state, service, version = m.groups()
                if state == "open":
                    open_ports.append((f"{port}/{proto}", service, version.strip()))
                    console.print(f"  [green]found[/green] {port}/{proto}  {_e(service)}  {_e(version.strip())}")

        proc.wait()
    except Exception as exc:
        return [f"nmap failed: {_e(str(exc))}"]

    if not open_ports:
        return ["No open ports found in the scanned range."]

    lines = [f"{len(open_ports)} open port(s):"]
    for port_proto, service, version in open_ports:
        version_part = f" — {_e(version)}" if version else ""
        lines.append(f"  {port_proto:10} {_e(service):12}{version_part}")
    return lines


@app.command()
def ports_live(
    target: str,
    fast: bool = typer.Option(False, "--fast", help="Scan only the most common ~100 ports (quicker)."),
    full: bool = typer.Option(False, "--full", help="Scan all 65535 ports (slow)."),
):
    """Port scan with live progress output (nmap --stats-every 5s)."""
    if not ensure_tool("nmap", "nmap"):
        raise typer.Exit(1)
    console.print(f"[bold cyan]Live port scan for {target}[/bold cyan]")
    console.print("[dim]Only use this against systems you own or are authorized to test.[/dim]")
    run_port_scan_live(target, fast=fast, full=full)
