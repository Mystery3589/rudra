"""Setup section: configure rudra itself — projects directory and initial project scan."""

from pathlib import Path

from rudra.setup._app import console
from rudra.setup.helpers import ask_section, ask_text, info, ok, section_header, section_skip
from rudra.shell import capture


def setup_rudra() -> None:
    section_header("Rudra Config", "Set your projects directory and register existing projects.")

    if not ask_section("Configure rudra"):
        section_skip("Rudra config")
        return

    # Suggest reasonable defaults
    default_dir = str(Path.home() / "programming" / "projects")
    projects_dir = ask_text("Your projects directory", default=default_dir)

    resolved = Path(projects_dir).expanduser()
    if not resolved.exists():
        import typer
        if typer.confirm(f"  {resolved} does not exist. Create it?", default=True):
            resolved.mkdir(parents=True, exist_ok=True)
            ok(f"Created {resolved}")

    # Set in rudra's config
    from rudra.project.storage import load_config, save_config
    config = load_config()
    config["projects_dir"] = str(resolved)
    save_config(config)
    ok(f"Projects directory set to: {resolved}")

    # Run init to scan and register existing projects
    import typer
    if resolved.is_dir() and typer.confirm("  Run 'rudra project init' to register existing projects?", default=True):
        from rudra.project.classify import _candidate_init_dirs
        from rudra.project.markers import write_marker_file
        from rudra.project.classify import _read_native_project_name
        from rudra.project.storage import load, save
        from datetime import datetime

        candidates = _candidate_init_dirs(resolved)
        if not candidates:
            info("No unmarked project folders found.")
        else:
            console.print(f"  [dim]Found {len(candidates)} candidate(s):[/dim]")
            data = load()
            written = 0
            registered = 0
            for folder, group, has_indicator in candidates:
                label = f"{group}/{folder.name}" if group else folder.name
                if has_indicator:
                    name = _read_native_project_name(folder) or folder.name
                    if name not in data["projects"]:
                        data["projects"][name] = {
                            "path": str(folder),
                            "group": group,
                            "created": datetime.now().isoformat(timespec="seconds"),
                            "tasks": [],
                            "notes": [],
                        }
                    registered += 1
                    info(f"  Registered (native): {label}")
                else:
                    try:
                        write_marker_file(folder, folder.name, group)
                        written += 1
                        info(f"  Marked: {label}")
                    except (PermissionError, OSError) as e:
                        console.print(f"  [yellow]Skipped {label}: {e}[/yellow]")
            if written or registered:
                save(data)
            ok(f"{registered} registered (native indicator), {written} project.toml(s) written.")
