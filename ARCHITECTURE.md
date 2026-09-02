# Architecture

```
rudra/
├── main.py              Top-level CLI: registers all sub-apps and top-level aliases
├── shell.py             Shared subprocess helpers: run(), capture(), have()
├── pkgmanagers.py       Package-manager detection and Backend dataclasses
│
├── archive/
│   ├── formats.py       Format dispatch tables (EXTRACT_HANDLERS, CREATE_HANDLERS)
│   └── commands.py      extract / create / list-contents commands
│
├── project/
│   ├── storage.py       Load/save projects.json and config.json
│   ├── markers.py       Read/write project.toml marker files + .gitignore/README scaffolding
│   ├── classify.py      Project tree categorizer (_explore, _candidate_init_dirs, _discover_marker_projects)
│   ├── templates.py     Starter file templates for 'project new --template <lang>'
│   ├── init.py          'project init' command (scan, register, write markers, --sudo)
│   ├── settings.py      'project dir' command
│   ├── lifecycle.py     new / list / remove / info commands
│   ├── tasks.py         add-task / tasks / done / remove-task commands
│   ├── notes.py         note / notes commands
│   └── search.py        _all_projects() merge, fuzzy search, 'project open'
│
├── system/
│   ├── _app.py          Shared Typer app instance for the system package
│   ├── backends.py      Backend selection / interactive prompt logic
│   ├── packages.py      update / upgrade / full-upgrade / autoremove / install / remove / search / managers
│   └── services.py      service start/stop/restart/enable/disable/toggle/search/create/edit/delete
│
├── security/
│   ├── _app.py          Shared Typer app instance for the security package
│   ├── packages.py      'security install' command and per-tool setup dispatch
│   ├── firewall.py      FirewallBackend strategy (FirewalldBackend / UfwBackend) + commands
│   ├── fail2ban.py      fail2ban commands
│   ├── apparmor.py      AppArmor commands
│   ├── dns.py           Secure DNS (Quad9/Cloudflare/Google) commands
│   ├── report.py        details / audit / scan commands
│   ├── flatseal.py      flatseal launcher
│   └── scans/
│       ├── _app.py      Shared scan_app Typer instance (registered as 'scan-tools')
│       ├── virus.py     ClamAV scan (auto-parallel based on CPU/RAM)
│       ├── rootkit.py   rkhunter + chkrootkit
│       ├── lynis.py     Lynis audit
│       ├── integrity.py pacman -Qkk / debsums
│       ├── suid.py      SUID/SGID binary audit
│       └── aggregate.py 'scan-tools all' and 'scan-tools schedule'
│
├── recon/
│   ├── _app.py          Shared Typer app instance (registered as 'recon-tools')
│   ├── tools.py         Individual tools: ping, dns, whois, ports, http, tls, traceroute, vuln
│   └── report.py        recon() — aggregate report combining all tools
│
└── setup/
    ├── _app.py          Shared Typer app instance for the setup package
    ├── helpers.py       section_header(), ask_section(), ask_choice(), ask_multi(), install_packages()
    ├── shell.py         Shell setup (zsh/bash, oh-my-zsh, plugins, theme)
    ├── tools.py         Core tools + git config
    ├── editor.py        Editor (neovim/VSCode) + neovim distro
    ├── fonts.py         Nerd Fonts downloader + fc-cache
    ├── dev.py           Dev environment (Python/Node/Rust/Go/Java/Lua/C)
    ├── desktop.py       Desktop/WM (Hyprland/GNOME/KDE/i3/sway)
    ├── dotfiles.py      Dotfile cloning + installer detection
    ├── security.py      Security setup (delegates to security package)
    ├── rudra_config.py  Rudra self-config (projects dir + init)
    └── wizard.py        Main wizard command + 'setup section <name>'
```

---

## Conventions

### `_app.py` pattern

Every subpackage has a `_app.py` that creates its `Typer` app instance and `Console`. This avoids circular imports between sibling modules that both need to register commands and share a console — each one imports from `_app.py` instead of from each other.

```python
# security/_app.py
app = typer.Typer(...)
console = Console()

# security/firewall.py
from rudra.security._app import app, console
firewall_app = typer.Typer(...)
app.add_typer(firewall_app, name="firewall")
```

### Dispatch tables instead of if/elif

Anywhere a decision is made on a string key (tool name, archive format, firewall backend, package manager), we use a dict instead of an if/elif chain. Adding support for a new format/tool/backend means a one-line dict addition, not a new branch buried in a function.

```python
# archive/formats.py
EXTRACT_HANDLERS = {ext: _extract_tar for ext in TAR_READ_MODES} | {
    ".zip": _extract_zip,
    ".gz":  _extract_gz,
    # add a new format: ".zst": _extract_zst
}
```

### `shell.run()` and `shell.capture()`

All subprocess calls go through `rudra.shell`. Never call `subprocess.run` directly in command modules — this ensures consistent output streaming, error handling, and timeouts.

```python
from rudra.shell import run, capture, have

run(["sudo", "systemctl", "restart", "sshd"], "Restarting sshd")
code, out = capture(["dig", "+short", host, "A"], timeout=10)
if have("nmap"):
    ...
```

### Adding a new command

1. Put it in the appropriate subpackage module (or create a new one).
2. Decorate it with `@app.command()` using the subpackage's shared `app` from `_app.py`.
3. Import the module in the subpackage's `__init__.py` (this is what actually registers the command — decorators only run on import).
4. If it's a top-level alias (like `rudra update` for `rudra system update`), add it to `main.py`.

### Adding a new language template

Add one entry to `_PROJECT_TEMPLATES` in `project/templates.py`:

```python
"mylang": {
    "mylang.toml": '[package]\nname = "{name}"\n',
    "src/main.ml": 'print_string "Hello from {name}\\n"\n',
}
```

If the indicator file has a non-fixed filename (e.g. `.cabal`, `.rockspec`), also add its extension to `_PROJECT_MARKER_EXTENSIONS` in `project/classify.py`.

### Adding a new recon tool

1. Add a `run_<tool>(target) -> list[str]` function in `recon/tools.py` returning clean display lines (Rich-escaped with `_e()`).
2. Add a `@app.command()` wrapper.
3. Call it from `report.recon()` in `recon/report.py`.

---

## `pyproject.toml`

```toml
[tool.setuptools.packages.find]
include = ["rudra*"]
```

This is `include = ["rudra*"]`, not `packages = ["rudra"]`. The `*` glob tells setuptools to auto-discover all subpackages (`rudra.project`, `rudra.security`, `rudra.security.scans`, etc.). Without this, only the top-level `rudra` package is included in the install and all subpackages raise `ImportError`.
