"""Shared subprocess helpers.

run()     — stream a command, optionally auto-heal on syntax failure
capture() — run silently and return (returncode, output)
have()    — True if a binary is on PATH
"""

import shlex
import shutil
import subprocess
import threading

import typer
from rich.console import Console

console = Console()


def _popen_stream(
    cmd, shell: bool
) -> tuple[subprocess.Popen, list[bytes], list[bytes]]:
    """Start a Popen and return (proc, stdout_chunks, stderr_chunks).
    Caller must join the threads and call proc.wait()."""
    stdout_chunks: list[bytes] = []
    stderr_chunks: list[bytes] = []

    proc = subprocess.Popen(
        cmd, shell=shell, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )

    def _read_stdout() -> None:
        for line in proc.stdout:
            stdout_chunks.append(line)
            console.print(line.decode("utf-8", errors="replace"), end="")

    def _read_stderr() -> None:
        for line in proc.stderr:
            stderr_chunks.append(line)

    t_out = threading.Thread(target=_read_stdout, daemon=True)
    t_err = threading.Thread(target=_read_stderr, daemon=True)
    t_out.start()
    t_err.start()
    proc.wait()
    t_out.join()
    t_err.join()

    return proc, stdout_chunks, stderr_chunks


def run(
    cmd: list[str] | str,
    description: str | None = None,
    shell: bool = False,
    check: bool = True,
    operation: str | None = None,
    heal: bool = True,
    interactive: bool = True,
) -> subprocess.CompletedProcess:
    """Run a command, streaming output live.

    On failure, if `heal=True` and `operation` is provided, rudra will attempt
    to recover the correct syntax from manpages, --help, changelogs, and wiki
    docs — then re-run automatically.

    Parameters
    ----------
    cmd         : command as list of args or a shell string
    description : human-readable label shown as '==> description'
    shell       : pass True for shell-string commands (e.g. pipes)
    check       : raise typer.Exit on non-zero exit code
    operation   : semantic operation name — enables healing when set
    heal        : set False to skip healing (e.g. on the healed retry itself)
    interactive : set True to use direct terminal stdio (supports password prompts & TTY progress)
    """
    if description:
        console.print(f"[bold cyan]==> {description}[/bold cyan]")
    shown = cmd if isinstance(cmd, str) else " ".join(cmd)
    console.print(f"[dim]$ {shown}[/dim]")

    # Friendly error and auto-install prompt when the binary is not installed
    binary = cmd.split()[0] if isinstance(cmd, str) else cmd[0]
    if binary == "sudo" and not isinstance(cmd, str) and len(cmd) > 1:
        binary = cmd[1]

    if interactive:
        try:
            res = subprocess.run(cmd, shell=shell)
            if res.returncode != 0 and check:
                console.print(f"[bold red]Command exited with code {res.returncode}[/bold red]")
                raise typer.Exit(res.returncode)
            return res
        except FileNotFoundError:
            console.print(f"[bold yellow]'{binary}' was not found on your system.[/bold yellow]")
            try:
                if typer.confirm(f"Would you like to install '{binary}' now?", default=True):
                    from rudra.system.packages import install as sys_install
                    console.print(f"[bold cyan]==> Installing {binary}...[/bold cyan]")
                    sys_install(packages=[binary])
                    if have(binary):
                        console.print(f"[bold green]✓ '{binary}' installed. Retrying command...[/bold green]")
                        return run(cmd, description=description, shell=shell, check=check, operation=operation, heal=heal, interactive=interactive)
            except Exception:
                pass
            if check:
                raise typer.Exit(1)
            return subprocess.CompletedProcess(args=cmd, returncode=127)

    try:
        proc, stdout_chunks, stderr_chunks = _popen_stream(cmd, shell)
    except FileNotFoundError:
        console.print(f"[bold yellow]'{binary}' was not found on your system.[/bold yellow]")
        installed = False
        try:
            if typer.confirm(f"Would you like to install '{binary}' now?", default=True):
                from rudra.system.packages import install as sys_install
                console.print(f"[bold cyan]==> Installing {binary}...[/bold cyan]")
                sys_install(packages=[binary])
                if have(binary):
                    console.print(f"[bold green]✓ '{binary}' installed. Retrying command...[/bold green]")
                    return run(cmd, description=description, shell=shell, check=check, operation=operation, heal=heal, interactive=interactive)
        except Exception:
            pass

        console.print(f"[dim]You can install it with: rudra install {binary}[/dim]")
        if check:
            raise typer.Exit(1)
        return subprocess.CompletedProcess(args=cmd, returncode=127, stdout=b"", stderr=b"")

    stdout_bytes = b"".join(stdout_chunks)
    stderr_bytes = b"".join(stderr_chunks)

    if stderr_bytes:
        stderr_text = stderr_bytes.decode("utf-8", errors="replace")
        console.print(stderr_text, end="")
    else:
        stderr_text = ""

    result = subprocess.CompletedProcess(
        args=cmd,
        returncode=proc.returncode,
        stdout=stdout_bytes,
        stderr=stderr_bytes,
    )

    if result.returncode == 0:
        return result

    console.print(f"[bold red]Command failed (exit {result.returncode})[/bold red]")

    if heal and operation and not shell:
        from rudra.heal import try_heal, is_syntax_error

        if is_syntax_error(stderr_text):
            cmd_list = shlex.split(cmd) if isinstance(cmd, str) else list(cmd)
            healed = try_heal(cmd_list, operation, stderr=stderr_text)

            if healed:
                console.print("[bold cyan]==> Retrying with healed command…[/bold cyan]")
                console.print(f"[dim]$ {' '.join(healed)}[/dim]")

                retry_proc, retry_out, retry_err = _popen_stream(healed, shell=False)

                if retry_err:
                    console.print(
                        b"".join(retry_err).decode("utf-8", errors="replace"), end=""
                    )

                retry = subprocess.CompletedProcess(
                    args=healed,
                    returncode=retry_proc.returncode,
                    stdout=b"".join(retry_out),
                    stderr=b"".join(retry_err),
                )

                if retry.returncode == 0:
                    console.print("[bold green]✓ Healed command succeeded.[/bold green]")
                    return retry

                console.print(
                    f"[bold red]Healed command also failed (exit {retry.returncode})[/bold red]"
                )
                if check:
                    raise typer.Exit(retry.returncode)
                return retry

    if check:
        raise typer.Exit(result.returncode)
    return result


def capture(
    cmd: list[str] | str,
    shell: bool = False,
    timeout: float | None = None,
) -> tuple[int, str]:
    """Run silently, capture stdout+stderr. No healing — this is for internal use."""
    try:
        result = subprocess.run(
            cmd,
            shell=shell,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return -1, f"(timed out after {timeout}s)"
    except Exception as e:
        return -1, f"(failed to execute: {e})"

    stdout_str = result.stdout or ""
    stderr_str = result.stderr or ""
    return result.returncode, (stdout_str + stderr_str).strip()


def have(cmd: str) -> bool:
    """True if `cmd` is found on PATH."""
    return shutil.which(cmd) is not None


def ensure_tool(tool: str, package: str | None = None, prompt: bool = True) -> bool:
    """Check if `tool` is installed on PATH.
    If missing and `prompt=True`, ask the user if they want to install it using rudra.
    Returns True if the tool is available (or was just installed), False otherwise.
    """
    if have(tool):
        return True

    pkg = package or tool
    console.print(f"[bold yellow]'{tool}' is not installed.[/bold yellow]")

    if not prompt:
        console.print(f"[dim]Install it with: rudra install {pkg}[/dim]")
        return False

    try:
        confirm = typer.confirm(f"Would you like to install '{pkg}' now?", default=True)
    except Exception:
        confirm = False

    if confirm:
        try:
            from rudra.system.packages import install as sys_install
            console.print(f"[bold cyan]==> Installing {pkg}...[/bold cyan]")
            sys_install(packages=[pkg])
            if have(tool):
                console.print(f"[bold green]✓ '{tool}' installed successfully.[/bold green]")
                return True
        except Exception as e:
            console.print(f"[bold red]Failed to install '{pkg}': {e}[/bold red]")
            return False

    console.print(f"[dim]You can install it later with: rudra install {pkg}[/dim]")
    return False
