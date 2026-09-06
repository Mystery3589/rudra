"""rudra cheat — Interactive practical cheatsheets for commands, languages & sysadmin tools."""

from __future__ import annotations

import os
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

console = Console()

cheat_app = typer.Typer(
    name="cheat",
    help="📚 Interactive practical cheatsheets for CLI tools and languages.",
    no_args_is_help=False,
)

CACHE_DIR = Path.home() / ".rudra" / "cheat" / "cache"


def _t():
    try:
        from rudra.theme import get_current_theme
        return get_current_theme()
    except Exception:
        from rudra.theme import ThemeConfig
        return ThemeConfig()


# ── Built-in Offline Cheatsheets ──────────────────────────────────────────────

BUILTIN_CHEATS = {
    "tar": """# tar — Tape Archive
# Extract archive to current directory:
tar -xvf archive.tar.gz

# Extract archive to a specific directory:
tar -xvf archive.tar.gz -C /target/directory

# Create gzip compressed archive:
tar -czvf archive.tar.gz /path/to/folder

# Create bzip2 compressed archive:
tar -cjvf archive.tar.bz2 /path/to/folder

# List archive contents without extracting:
tar -tvf archive.tar.gz
""",
    "find": """# find — Search files in directory tree
# Find files by name (case-insensitive):
find /path -iname "*.log"

# Find files modified in the last 24 hours:
find /path -type f -mtime -1

# Find files larger than 100MB:
find /path -type f -size +100M

# Find files and execute a command on them:
find /path -type f -name "*.tmp" -exec rm -f {} +

# Find directories only:
find /path -mindepth 1 -maxdepth 2 -type d
""",
    "grep": """# grep — Pattern searcher
# Recursive search with line numbers:
grep -rn "pattern" /path/to/dir/

# Case-insensitive search:
grep -ri "pattern" .

# Invert match (lines NOT matching pattern):
grep -v "pattern" file.txt

# Count matching lines:
grep -c "pattern" file.txt

# Search with regex and show only matched portion:
grep -oP "\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}" access.log
""",
    "systemctl": """# systemctl — Manage systemd units & services
# Start, stop, restart a service:
systemctl start <service>
systemctl stop <service>
systemctl restart <service>

# Check service status:
systemctl status <service>

# Enable/disable service at boot:
systemctl enable --now <service>
systemctl disable <service>

# List running or failed services:
systemctl list-units --type=service --state=running
systemctl --failed

# Reload systemd configuration:
systemctl daemon-reload
""",
    "journalctl": """# journalctl — Query systemd journal logs
# Follow logs in real-time (like tail -f):
journalctl -f

# Follow logs for a specific unit/service:
journalctl -u <service> -f

# Logs from the current boot only:
journalctl -b

# Logs with error priority or higher:
journalctl -p err..emerg

# Logs since 1 hour ago:
journalctl --since "1 hour ago"
""",
    "ssh": """# ssh — Secure Shell client
# Connect with key file and custom port:
ssh -i ~/.ssh/id_ed25519 -p 2222 user@hostname

# Local port forwarding (tunnel remote 5432 to local 5432):
ssh -L 5432:127.0.0.1:5432 user@remote-host

# Remote port forwarding (expose local 3000 on remote 8080):
ssh -R 8080:127.0.0.1:3000 user@remote-host

# Execute remote command without opening shell:
ssh user@remote-host "ls -la /var/log"

# Copy SSH public key to server:
ssh-copy-id -i ~/.ssh/id_ed25519.pub user@hostname
""",
    "rsync": """# rsync — Fast incremental file transfer
# Copy folder locally with archive mode & progress:
rsync -avh --progress /source/ /destination/

# Sync folder to remote server over SSH:
rsync -avz -e "ssh -p 22" /local/dir/ user@remote:/remote/dir/

# Sync remote folder to local:
rsync -avz user@remote:/remote/dir/ /local/dir/

# Mirror folder (delete files in destination that no longer exist in source):
rsync -avh --delete /source/ /destination/

# Dry run (test what would be transferred):
rsync -avhn /source/ /destination/
""",
    "chmod": """# chmod — Change file permissions
# Common permission octals:
chmod 755 file.sh       # rwxr-xr-x (executable for everyone, owner write)
chmod 644 file.txt      # rw-r--r-- (standard read/write owner, read others)
chmod 600 id_rsa        # rw------- (owner only read/write, secure keys)
chmod 700 ~/.ssh        # rwx------ (owner only access directory)

# Recursive directory vs file permissions:
find . -type d -exec chmod 755 {} +
find . -type f -exec chmod 644 {} +

# Add / remove flags:
chmod +x script.sh      # make executable
chmod -w file.txt       # make read-only
""",
    "docker": """# docker — Container management
# List running containers / all containers:
docker ps
docker ps -a

# Run container in background with port mapping:
docker run -d --name my-app -p 8080:80 nginx:latest

# Open interactive bash in running container:
docker exec -it <container_id> /bin/bash

# View live container logs:
docker logs -f --tail 100 <container_id>

# Clean unused containers, networks & dangling images:
docker system prune -af --volumes
""",
    "git": """# git — Version control
# Undo last commit but keep changes staged:
git reset --soft HEAD~1

# Discard all unstaged local changes:
git restore .

# Interactive rebase of last 3 commits:
git rebase -i HEAD~3

# Stash unstaged changes with a message:
git stash push -m "wip changes"
git stash pop

# Pretty oneline git log with graph:
git log --graph --oneline --decorate --all

# Change last commit message:
git commit --amend -m "new message"
""",
    "ffmpeg": """# ffmpeg — Media converter & processor
# Convert video to MP4 (H.264 + AAC):
ffmpeg -i input.mov -c:v libx264 -c:a aac output.mp4

# Extract audio from video without re-encoding:
ffmpeg -i input.mp4 -vn -c:a copy output.m4a

# Trim video without re-encoding (instant):
ffmpeg -ss 00:01:00 -to 00:02:30 -i input.mp4 -c copy trimmed.mp4

# Compress video (adjust CRF 18-28, higher = smaller size):
ffmpeg -i input.mp4 -vcodec libx264 -crf 24 output.mp4

# Convert video to animated GIF:
ffmpeg -i input.mp4 -vf "fps=10,scale=640:-1:flags=lanczos" output.gif
""",
    "tmux": """# tmux — Terminal multiplexer
# Start new session with name:
tmux new -s work

# Attach to existing session:
tmux attach -t work

# List active sessions:
tmux ls

# Key shortcuts (Default prefix is Ctrl+b):
Ctrl+b %    # Split pane vertically
Ctrl+b "    # Split pane horizontally
Ctrl+b o    # Switch between panes
Ctrl+b z    # Toggle zoom current pane
Ctrl+b c    # Create new window
Ctrl+b n/p  # Next / previous window
Ctrl+b d    # Detach from session
""",
}


# ── Online Fetcher ────────────────────────────────────────────────────────────

def _safe_filename(query: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]", "_", query).strip("_") + ".txt"


def _get_cached_sheet(query: str) -> Optional[str]:
    fname = _safe_filename(query)
    fpath = CACHE_DIR / fname
    if fpath.exists():
        try:
            return fpath.read_text(encoding="utf-8")
        except Exception:
            return None
    return None


def _save_cached_sheet(query: str, content: str) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        (CACHE_DIR / _safe_filename(query)).write_text(content, encoding="utf-8")
    except Exception:
        pass


def fetch_cheatsheet(topic: str, query: Optional[str] = None, offline_only: bool = False) -> tuple[str, str]:
    """
    Retrieve cheatsheet. Returns (source_label, content).
    1. Check built-in cheatsheets (if exact match and no subquery)
    2. Check local disk cache
    3. If online, fetch from cht.sh
    """
    clean_topic = topic.strip().lower()
    full_query = f"{clean_topic}/{query.strip()}" if query else clean_topic

    # 1. Built-in exact topic
    if not query and clean_topic in BUILTIN_CHEATS:
        return "built-in offline", BUILTIN_CHEATS[clean_topic]

    # 2. Local cache
    cached = _get_cached_sheet(full_query)
    if cached:
        return "local cache (offline)", cached

    if offline_only:
        if clean_topic in BUILTIN_CHEATS:
            return "built-in offline", BUILTIN_CHEATS[clean_topic]
        return "error", f"No offline cheatsheet found for '{full_query}'."

    # 3. Fetch from cht.sh
    url_path = urllib.parse.quote(full_query)
    url = f"https://cht.sh/{url_path}?QT"
    headers = {"User-Agent": "curl/7.88.1"}
    req = urllib.request.Request(url, headers=headers)

    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            # If cht.sh returns empty or 404 message
            if not raw.strip() or "Unknown cheat sheet" in raw or "404 NOT FOUND" in raw:
                if clean_topic in BUILTIN_CHEATS:
                    return "built-in offline", BUILTIN_CHEATS[clean_topic]
                return "error", f"Cheatsheet not found on cht.sh for: '{full_query}'"

            _save_cached_sheet(full_query, raw)
            return "cheat.sh", raw
    except Exception as exc:
        if clean_topic in BUILTIN_CHEATS:
            return "built-in offline (network failed)", BUILTIN_CHEATS[clean_topic]
        return "error", f"Network fetch failed: {exc}. Run with --offline for cached/built-in sheets."


# ── Commands ──────────────────────────────────────────────────────────────────

@cheat_app.callback(invoke_without_command=True)
def cheat_main(
    ctx: typer.Context,
    topic: Annotated[Optional[str], typer.Argument(help="Tool or language name (e.g. tar, git, docker, python).")] = None,
    query: Annotated[Optional[str], typer.Argument(help="Subtopic or specific question (e.g. rebase, 'read file', regex).")] = None,
    offline: Annotated[bool, typer.Option("--offline", "-o", help="Use only offline/cached sheets.")] = False,
):
    """
    Interactive practical cheatsheets for CLI tools and languages.

    \b
    Examples:
      rudra cheat tar
      rudra cheat git rebase
      rudra cheat docker
      rudra cheat python "reverse list"
      rudra cheat list
      rudra cheat search port
    """
    if ctx.invoked_subcommand is not None:
        return

    th = _t()
    if not topic:
        list_cmd()
        return

    clean = topic.strip().lower()
    if clean in ("list", "ls"):
        list_cmd()
        return
    if clean == "search":
        if query:
            search_cmd(query)
        else:
            console.print(f"[{th.warning}]Please specify a search term: [bold]rudra cheat search <keyword>[/bold][/{th.warning}]")
        return
    if clean in ("clear", "clean"):
        clear_cache_cmd()
        return

    source, content = fetch_cheatsheet(topic, query=query, offline_only=offline)

    if source == "error":
        console.print(f"[bold {th.error}]✖ {content}[/bold {th.error}]")
        console.print(f"[{th.dim}]Type [bold]rudra cheat list[/bold] to see built-in sheets.[/{th.dim}]")
        raise typer.Exit(1)

    title_label = f"📖 Cheatsheet: {topic}" + (f" → {query}" if query else "")
    console.print(f"[{th.dim}]Source: {source}[/{th.dim}]")

    # Render formatted syntax
    syntax = Syntax(content, "bash", theme="monokai", line_numbers=False, word_wrap=True)
    console.print(
        Panel(
            syntax,
            title=f"[{th.primary}]{th.prompt_char} {title_label}[/{th.primary}]",
            border_style=th.panel_border,
        )
    )


@cheat_app.command(name="list")
@cheat_app.command(name="ls")
def list_cmd():
    """List all available built-in and cached cheatsheets."""
    th = _t()
    table = Table(
        title=f"[{th.table_header}]📚 Curated Cheatsheet Directory[/{th.table_header}]",
        border_style=th.panel_border,
        show_lines=True,
    )
    table.add_column("Topic", style=f"bold {th.accent}", width=14)
    table.add_column("Type", justify="center", width=12)
    table.add_column("Description / Examples", style=th.secondary)

    descriptions = {
        "tar": "Archive extraction, compression (gzip, bzip2), listing",
        "find": "File search by name, size, modification date, exec",
        "grep": "Recursive text search, regex, line counts, invert match",
        "systemctl": "Service lifecycle, status, boot enablement, failed units",
        "journalctl": "System logs, follow mode, priority filter, boot logs",
        "ssh": "Key auth, local/remote port tunnels, ssh-copy-id",
        "rsync": "Incremental sync, progress, SSH transfer, mirror/delete",
        "chmod": "Permission octals (755, 644, 600), recursive rules",
        "docker": "Container lifecycle, interactive exec, logs, pruning",
        "git": "Undo commits, restore files, interactive rebase, stashes",
        "ffmpeg": "Video conversion, audio extraction, lossless trim, gif",
        "tmux": "Panes, split, zoom, window navigation, detach/attach",
    }

    for name in sorted(BUILTIN_CHEATS.keys()):
        table.add_row(name, "[bold green]Built-in[/bold green]", descriptions.get(name, "Built-in reference"))

    # Also list cached files
    if CACHE_DIR.exists():
        for cf in sorted(CACHE_DIR.glob("*.txt")):
            topic_clean = cf.stem.replace("_", " ")
            if topic_clean not in BUILTIN_CHEATS:
                table.add_row(topic_clean, "[dim]Cached[/dim]", "Offline cached from cheat.sh")

    console.print(table)
    console.print(f"\n[{th.dim}]Usage: [bold]rudra cheat <topic>[/bold] (e.g. rudra cheat tar, rudra cheat git commit)[/{th.dim}]")


@cheat_app.command(name="search")
def search_cmd(keyword: Annotated[str, typer.Argument(help="Search term across cheatsheets.")]):
    """Search for a keyword across built-in and cached cheatsheets."""
    th = _t()
    matches = []
    kw_lower = keyword.lower()

    # Search built-ins
    for topic, text in BUILTIN_CHEATS.items():
        for line in text.splitlines():
            if kw_lower in line.lower():
                matches.append((topic, line.strip()))

    # Search cached
    if CACHE_DIR.exists():
        for cf in CACHE_DIR.glob("*.txt"):
            try:
                text = cf.read_text(encoding="utf-8")
                topic = cf.stem.replace("_", " ")
                for line in text.splitlines():
                    if kw_lower in line.lower() and not line.startswith("#"):
                        matches.append((topic, line.strip()))
            except Exception:
                pass

    if not matches:
        console.print(f"[{th.warning}]No matches found for '{keyword}'.[/{th.warning}]")
        console.print(f"[{th.dim}]Try fetching online: [bold]rudra cheat {keyword}[/bold][/{th.dim}]")
        return

    table = Table(
        title=f"[{th.table_header}]🔍 Search Results for '{keyword}' ({len(matches[:20])})[/{th.table_header}]",
        border_style=th.panel_border,
        show_lines=True,
    )
    table.add_column("Topic", style=f"bold {th.accent}", width=14)
    table.add_column("Matching Command / Hint", style=th.primary)

    for topic, snippet in matches[:20]:
        table.add_row(topic, snippet)

    console.print(table)


@cheat_app.command(name="clear")
def clear_cache_cmd():
    """Clear locally cached cheatsheets."""
    th = _t()
    if CACHE_DIR.exists():
        count = len(list(CACHE_DIR.glob("*.txt")))
        for f in CACHE_DIR.glob("*.txt"):
            f.unlink(missing_ok=True)
        console.print(f"[bold {th.success}]✓ Cleared {count} cached cheatsheets.[/bold {th.success}]")
    else:
        console.print(f"[{th.dim}]No cached cheatsheets to clear.[/{th.dim}]")
