"""Archive shortcuts: extract and create tar/zip/gzip/etc. without remembering flags."""

from pathlib import Path

import typer
from rich.console import Console

from rudra.archive import formats

app = typer.Typer(help="Extract or create archives without remembering tar/zip flags.")
console = Console()


@app.command()
def extract(
    file: str,
    dest: str = typer.Option(None, "--dest", "-d", help="Destination directory (default: current dir, or a new folder for zip)"),
):
    """Extract any common archive (.tar, .tar.gz, .tgz, .tar.bz2, .tar.xz, .zip, .gz, .bz2, .xz, .7z, .rar)."""
    path = Path(file).expanduser().resolve()
    if not path.exists():
        console.print(f"[bold red]File not found: {file}[/bold red]")
        raise typer.Exit(1)

    ext = formats.suffixes(path)
    dest_given = dest is not None
    dest_path = Path(dest).expanduser().resolve() if dest_given else Path.cwd()

    handler = formats.EXTRACT_HANDLERS.get(ext)
    if handler is None:
        console.print(f"[bold red]Unsupported archive type: {ext or path.suffix}[/bold red]")
        raise typer.Exit(1)

    console.print(f"[bold cyan]==> Extracting {path.name}[/bold cyan]")
    out = handler(path, dest_path, ext, dest_given)
    console.print(f"[bold green]Extracted to {out}[/bold green]")


@app.command()
def create(
    output: str,
    paths: list[str] = typer.Argument(..., help="Files/directories to include"),
):
    """Create an archive from files/directories. Format is inferred from the output filename."""
    out_path = Path(output).expanduser().resolve()
    ext = formats.suffixes(out_path)

    for p in paths:
        if not Path(p).exists():
            console.print(f"[bold red]Path not found: {p}[/bold red]")
            raise typer.Exit(1)

    handler = formats.CREATE_HANDLERS.get(ext)
    if handler is None:
        console.print(f"[bold red]Unsupported output format: {ext or out_path.suffix}. Use .zip, .tar, .tar.gz, .tar.bz2, or .tar.xz[/bold red]")
        raise typer.Exit(1)

    console.print(f"[bold cyan]==> Creating {out_path.name}[/bold cyan]")
    handler(out_path, ext, paths)
    console.print(f"[bold green]Created {out_path}[/bold green]")


@app.command()
def list_contents(file: str):
    """List the contents of an archive without extracting."""
    path = Path(file).expanduser().resolve()
    if not path.exists():
        console.print(f"[bold red]File not found: {file}[/bold red]")
        raise typer.Exit(1)

    ext = formats.suffixes(path)

    if ext in formats.TAR_READ_MODES:
        for member in formats.list_tar(path, ext):
            console.print(member)
    elif ext == ".zip":
        for name in formats.list_zip(path):
            console.print(name)
    else:
        console.print(f"[bold red]Unsupported archive type for listing: {ext or path.suffix}[/bold red]")
        raise typer.Exit(1)
