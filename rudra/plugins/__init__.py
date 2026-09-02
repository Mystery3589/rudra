"""Plugin system for rudra.

Plugins live in ~/.rudra/plugins/ as directories named rudra-<name>/.
Each plugin directory must contain a plugin.toml manifest and a Python
package (folder with __init__.py) whose name matches the plugin name.

Official plugins are hosted at https://github.com/Mystery3589/rudra-plugins
and can be installed with `rudra plugin install <name>`.

Users can also install from any git URL or local path:
  rudra plugin install https://github.com/someone/rudra-myplugin
  rudra plugin install /path/to/local/rudra-myplugin

Importing this package runs the loader — all installed plugins are
discovered and their Typer apps are registered onto rudra's main app.
The loader is intentionally silent: a missing plugin directory, a plugin
with no __init__.py, or any import error is logged to
~/.rudra/plugin_errors.log rather than crashing the CLI.
"""

from rudra.plugins.loader import load_plugins

__all__ = ["load_plugins"]
