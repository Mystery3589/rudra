# rudra

A shortcut CLI for common Linux admin tasks, project management, recon, and fresh-system setup.

```
rudra --help
```

---

## Install

```bash
pipx install git+https://github.com/Mystery3589/rudra.git
```

Or clone and install in editable mode for development:

```bash
git clone https://github.com/Mystery3589/rudra.git
cd rudra
pipx install -e .
```

**Requires Python 3.9+.**

---

## Commands

### System

```bash
rudra update                    # Refresh package databases
rudra upgrade                   # Upgrade all packages
rudra full-upgrade              # Upgrade system + flatpak + snap
rudra autoremove                # Remove orphaned packages
rudra install <pkg>             # Install a package
rudra remove <pkg>              # Remove a package
rudra search <term>             # Search across package managers
rudra managers                  # List detected package managers

rudra service start <name>      # Start a systemd service
rudra service stop <name>
rudra service restart <name>
rudra service status <name>
rudra service enable <name>
rudra service disable <name>
rudra service toggle <name>     # Start if stopped, stop if running
rudra service list              # List services
rudra service search <term>     # Search service names
rudra service create <name> --exec <cmd>   # Create a new service unit
rudra service edit <name>
rudra service delete <name>
```

Supports **pacman**, **yay**, **paru**, **apt**, **dnf**, **zypper**, **flatpak**, **snap** — auto-detected. Pass `--with <manager>` to target a specific one.

---

### Project Management

```bash
rudra project dir <path>           # Set your projects root directory
rudra project init                 # Scan for projects and register them
rudra project init --sudo          # Also handle root-owned folders
rudra project init --include-empty # Also register folders with no code/manifest
rudra project new <name>           # Create a blank project (tracked only)
rudra project new <name> --template python   # Scaffold a starter project
rudra project list                 # List all projects
rudra project info <name>          # Show project details
rudra project open <name>          # Open in $EDITOR
rudra project remove <name>        # Untrack a project

rudra project add-task <name> <task>
rudra project tasks <name>
rudra project done <name> <task-id>
rudra project remove-task <name> <task-id>

rudra project note <name> <text>
rudra project notes <name>
```

**`rudra project init` is smart about what counts as a project:**
- Folders with a manifest file (`pyproject.toml`, `package.json`, `Cargo.toml`, `.git`, `go.mod`, `Makefile`, `pubspec.yaml`, etc.) are registered directly — **no `project.toml` is written on top**. The project name is read from the manifest.
- Folders with source code but no manifest get a `project.toml` marker written.
- Folders that are purely assets/resources (no code, no manifest) are skipped.
- Virtualenvs (`myvenv`, `.venv`, `env`, etc.) are never recursed into.
- Existing `project.toml` files are never overwritten.

**Available templates for `--template`:**
`python`, `node`, `typescript`, `rust`, `go`, `java`, `kotlin`, `scala`, `swift`, `elixir`, `haskell`, `ruby`, `php`, `dotnet`, `c`, `cpp`, `flutter`, `dart`, `perl`, `lua`, `react`, `vue`, `express`, `django`, `flask`

---

### Archive

```bash
rudra extract <file>              # Extract any archive (auto-detects format)
rudra extract <file> --dest <dir>
rudra archive create <output> <files...>   # Create an archive
rudra archive list-contents <file>         # List contents without extracting
```

Supports: `.tar`, `.tar.gz`, `.tgz`, `.tar.bz2`, `.tar.xz`, `.zip`, `.gz`, `.bz2`, `.xz`, `.7z`, `.rar`

---

### Security

```bash
rudra security install                          # Install the full security stack
rudra security install firewall fail2ban        # Install specific tools only
rudra security details                          # Verbose security status report
rudra security audit                            # Port + enabled service dump
rudra scan                                      # Security score + issues list
rudra scan --deep                               # Also run rkhunter/clamav/lynis

rudra security firewall status
rudra security firewall allow 8080/tcp
rudra security firewall deny ssh
rudra security firewall enable / disable

rudra security fail2ban status
rudra security fail2ban banned
rudra security fail2ban unban <ip>

rudra security apparmor status
rudra security apparmor enforce <profile>
rudra security apparmor complain <profile>

rudra security dns status
rudra security dns set quad9          # quad9 / cloudflare / google

rudra security scan-tools rootkit     # Run rkhunter + chkrootkit
rudra security scan-tools virus       # ClamAV scan (auto-parallel)
rudra security scan-tools virus --full
rudra security scan-tools lynis       # Lynis system audit
rudra security scan-tools integrity   # Package file integrity check
rudra security scan-tools suid        # SUID/SGID binary audit
rudra security scan-tools all         # Run everything
rudra security scan-tools schedule --frequency weekly   # Set up a systemd timer

rudra security flatseal               # Launch Flatseal (Flatpak permissions)
```

---

### Recon

For information gathering against systems you own or are authorized to test.

```bash
rudra recon <target>              # Full report: ping, DNS, WHOIS, ports, HTTP, TLS, traceroute
rudra recon <target> --fast       # Faster scan (fewer ports)
rudra recon <target> --vuln       # Also check for known CVEs (slower)

# Individual tools:
rudra recon-tools ping <target>
rudra recon-tools dns <target>
rudra recon-tools whois <target>
rudra recon-tools ports <target>
rudra recon-tools ports <target> --fast / --full
rudra recon-tools http <target>
rudra recon-tools tls <target>
rudra recon-tools traceroute <target>
rudra recon-tools vuln <target>   # nmap NSE vuln scripts + nikto
```

---

### Setup

Fresh Linux setup wizard — walks through every section interactively.

```bash
rudra setup wizard                # Full guided setup
rudra setup section dotfiles      # Re-run a single section

# Available sections:
# shell, tools, git, editor, fonts, dev, desktop, dotfiles, security, rudra
```

**What each section covers:**

| Section | What it sets up |
|---|---|
| shell | zsh/bash as default, oh-my-zsh, plugins, prompt theme (powerlevel10k/starship) |
| tools | ripgrep, fd, bat, eza, fzf, htop, btop, tmux, zoxide, jq, wget, curl, stow, git, tree |
| git | user.name, email, default editor, default branch |
| editor | neovim, VSCode, vim, emacs, helix + neovim distro (LazyVim/AstroNvim/NvChad) |
| fonts | Nerd Fonts: JetBrainsMono, FiraCode, Hack, CascadiaCode, Meslo, and more |
| dev | Python (pyenv/uv), Node (nvm/fnm), Rust (rustup), Go, Java (OpenJDK/SDKMAN), Lua, C/C++ |
| desktop | Hyprland + companion tools, GNOME tweaks, KDE tweaks, i3, or sway |
| dotfiles | Clone from GitHub URL (default: [ML4W Hyprland dotfiles](https://github.com/mylinuxforwork/dotfiles.git)), run installer |
| security | Firewall, fail2ban, AppArmor, ClamAV, SSH hardening, secure DNS |
| rudra | Set projects directory, run `rudra project init` |

---

## Self-upgrade

```bash
rudra self-upgrade                        # Upgrade from GitHub (uses pipx if available)
rudra self-upgrade --branch dev           # Install a specific branch
```

---

## Requirements

- Python 3.9+
- Linux (Ubuntu/Debian, Arch/Manjaro, Fedora, openSUSE)
- Tools are used if present, skipped if not — nothing hard-requires everything to be installed
