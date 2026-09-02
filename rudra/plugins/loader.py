"""Plugin discovery and loading.

Called once at rudra startup (from main.py). Walks ~/.rudra/plugins/ for
any directory named rudra-<name>/, validates its plugin.toml, imports its
Python package, and calls its register(app) function to attach its Typer
sub-app onto rudra's main CLI.

Failures are isolated: a broken plugin is skipped and its traceback written
to ~/.rudra/plugin_errors.log. Other plugins and rudra's own commands are
never affected.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    import typer

try:
    import tomllib
except ImportError:
    import tomli as tomllib  # type: ignore[no-reuse-import]

# ── Paths ─────────────────────────────────────────────────────────────────────

RUDRA_DIR = Path.home() / ".rudra"
PLUGINS_DIR = RUDRA_DIR / "plugins"
ERROR_LOG = RUDRA_DIR / "plugin_errors.log"
DISABLED_PLUGINS_FILE = RUDRA_DIR / "disabled_plugins.json"


def get_disabled_plugins() -> set[str]:
    """Return set of disabled plugin names."""
    if not DISABLED_PLUGINS_FILE.exists():
        return set()
    try:
        data = json.loads(DISABLED_PLUGINS_FILE.read_text(encoding="utf-8"))
        return set(data) if isinstance(data, list) else set()
    except Exception:
        return set()


def set_plugin_enabled(name: str, enabled: bool) -> None:
    """Enable or disable a plugin."""
    DISABLED_PLUGINS_FILE.parent.mkdir(parents=True, exist_ok=True)
    disabled = get_disabled_plugins()
    slug = name if name.startswith("rudra-") else f"rudra-{name}"
    short = name.removeprefix("rudra-")

    if enabled:
        disabled.discard(slug)
        disabled.discard(short)
    else:
        disabled.add(short)

    DISABLED_PLUGINS_FILE.write_text(json.dumps(sorted(list(disabled)), indent=2), encoding="utf-8")


# ── Manifest ──────────────────────────────────────────────────────────────────

REQUIRED_MANIFEST_KEYS = {"name", "version", "description", "author"}


@dataclass
class PluginManifest:
    name: str           # short name, e.g. "backup" for rudra-backup
    version: str
    description: str
    author: str
    rudra_min: str = "0.1.0"           # minimum rudra version required
    commands: list[str] = field(default_factory=list)   # subcommand names exposed
    homepage: str = ""
    license: str = ""


@dataclass
class LoadedPlugin:
    manifest: PluginManifest
    path: Path          # directory: ~/.rudra/plugins/rudra-<name>/


# ── Internal helpers ──────────────────────────────────────────────────────────

def _log_error(plugin_dir: Path, exc: Exception) -> None:
    """Append a failure record to plugin_errors.log. Never raises."""
    try:
        RUDRA_DIR.mkdir(parents=True, exist_ok=True)
        with ERROR_LOG.open("a") as f:
            f.write(f"\n[plugin load failure: {plugin_dir.name}]\n")
            traceback.print_exc(file=f)
    except Exception:
        pass  # logging must never crash the CLI


def _parse_manifest(plugin_dir: Path) -> Optional[PluginManifest]:
    """Read and validate plugin.toml. Returns None if invalid."""
    manifest_path = plugin_dir / "plugin.toml"
    if not manifest_path.exists():
        return None

    try:
        raw = tomllib.loads(manifest_path.read_text())
    except Exception as e:
        _log_error(plugin_dir, e)
        return None

    plugin_section = raw.get("plugin", raw)  # support [plugin] table or flat
    missing = REQUIRED_MANIFEST_KEYS - set(plugin_section.keys())
    if missing:
        _log_error(
            plugin_dir,
            ValueError(f"plugin.toml missing required keys: {', '.join(sorted(missing))}"),
        )
        return None

    return PluginManifest(
        name=plugin_section["name"],
        version=plugin_section["version"],
        description=plugin_section["description"],
        author=plugin_section["author"],
        rudra_min=plugin_section.get("rudra_min", "0.1.0"),
        commands=plugin_section.get("commands", []),
        homepage=plugin_section.get("homepage", ""),
        license=plugin_section.get("license", ""),
    )


def _import_plugin(plugin_dir: Path, manifest: PluginManifest) -> Optional[object]:
    """Import the plugin's Python package from its directory. Returns the module or None."""
    package_name = manifest.name.replace("-", "_")
    package_dir = plugin_dir / package_name

    if not package_dir.is_dir():
        # Some plugins may use a single-file layout: rudra-backup/backup.py
        single_file = plugin_dir / f"{package_name}.py"
        if single_file.exists():
            spec = importlib.util.spec_from_file_location(
                f"rudra_plugin_{package_name}", single_file
            )
        else:
            _log_error(
                plugin_dir,
                FileNotFoundError(
                    f"Plugin package not found: expected '{package_name}/' directory "
                    f"or '{package_name}.py' inside {plugin_dir}"
                ),
            )
            return None
    else:
        init = package_dir / "__init__.py"
        if not init.exists():
            _log_error(
                plugin_dir,
                FileNotFoundError(f"Plugin package has no __init__.py: {package_dir}"),
            )
            return None
        spec = importlib.util.spec_from_file_location(
            f"rudra_plugin_{package_name}",
            str(init),
            submodule_search_locations=[str(package_dir)],
        )

    if spec is None or spec.loader is None:
        _log_error(plugin_dir, ImportError(f"Could not create module spec for {plugin_dir}"))
        return None

    # Add plugin_dir to sys.path so the plugin can use relative imports.
    # Insert at position 0 so it takes priority over any stale copies that
    # may have been bundled into the rudra package by mistake.
    plugin_dir_str = str(plugin_dir)
    if plugin_dir_str not in sys.path:
        sys.path.insert(0, plugin_dir_str)

    module = importlib.util.module_from_spec(spec)

    # Register under the internal rudra_plugin_<name> key AND the natural
    # package name (e.g. "rudra_lab").  Without the natural name, any
    # `from rudra_lab.proxy import ...` inside the plugin resolves to whatever
    # stale copy happens to be on sys.path rather than the loaded plugin.
    sys.modules[f"rudra_plugin_{package_name}"] = module
    sys.modules[package_name] = module  # e.g. "rudra_lab"

    # Ensure __path__ and __package__ are set so submodule imports like
    # `from rudra_lab.proxy import ...` resolve to the plugin's own directory.
    if not hasattr(module, "__path__"):
        module.__path__ = [str(package_dir)]
    module.__package__ = package_name

    try:
        spec.loader.exec_module(module)  # type: ignore[union-attr]
    except Exception as e:
        _log_error(plugin_dir, e)
        sys.modules.pop(f"rudra_plugin_{package_name}", None)
        return None

    return module


# ── Public API ────────────────────────────────────────────────────────────────

def discover_plugins() -> list[tuple[Path, PluginManifest]]:
    """Scan PLUGINS_DIR and return (path, manifest) for every valid plugin."""
    if not PLUGINS_DIR.is_dir():
        return []

    found: list[tuple[Path, PluginManifest]] = []
    for entry in sorted(PLUGINS_DIR.iterdir()):
        if not entry.is_dir():
            continue
        if not entry.name.startswith("rudra-"):
            continue  # convention: all plugin dirs must be named rudra-<name>

        manifest = _parse_manifest(entry)
        if manifest is not None:
            found.append((entry, manifest))

    return found


def load_plugins(app: "typer.Typer") -> list[LoadedPlugin]:
    """Discover all installed plugins and register them onto `app`.

    Each plugin must expose a `register(app)` function in its package's
    __init__.py. That function receives rudra's main Typer app and calls
    app.add_typer(...) to attach its subcommands.

    Returns the list of successfully loaded plugins (used by `rudra plugin list`).
    """
    loaded: list[LoadedPlugin] = []
    disabled = get_disabled_plugins()

    for plugin_dir, manifest in discover_plugins():
        short_name = manifest.name.removeprefix("rudra-")
        if short_name in disabled or manifest.name in disabled or plugin_dir.name in disabled:
            continue

        module = _import_plugin(plugin_dir, manifest)
        if module is None:
            continue  # error already logged

        register_fn = getattr(module, "register", None)
        if register_fn is None or not callable(register_fn):
            _log_error(
                plugin_dir,
                AttributeError(
                    f"Plugin '{manifest.name}' has no register(app) function in its __init__.py"
                ),
            )
            continue

        try:
            register_fn(app)
        except Exception as e:
            _log_error(plugin_dir, e)
            continue

        loaded.append(LoadedPlugin(manifest=manifest, path=plugin_dir))

    return loaded


# Module-level list populated by main.py after load_plugins() runs.
# Other modules (e.g. plugin commands) can read this to display plugin info.
_loaded_plugins: list[LoadedPlugin] = []


def get_loaded_plugins() -> list[LoadedPlugin]:
    return _loaded_plugins


def set_loaded_plugins(plugins: list[LoadedPlugin]) -> None:
    global _loaded_plugins
    _loaded_plugins = plugins
