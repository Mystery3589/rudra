"""The project categorizer used by 'project init': recursively walks a
directory tree at unlimited depth, recognizing project roots by file
indicator (package.json, .git, Cargo.toml, a venv inside the folder, ...),
and treats everything above that point as group/category folders.
"""

from pathlib import Path

from rudra.project._app import MARKER_FILE
from rudra.project.markers import read_marker_file

def _discover_marker_projects(root: Path) -> dict[str, dict]:
    """Recursively walk `root` for projects, at any depth. Returns
    name -> {"path": str, "group": str|None, "tags": list[str]}.

    Discovers two kinds:
    1. Folders with a project.toml marker (explicitly registered by rudra).
    2. Folders with a native indicator (pyproject.toml, package.json,
       Cargo.toml, .git, etc.) but no project.toml — these were registered
       directly by 'rudra project init' without writing a redundant marker,
       so their existence is implied by their native indicator alone.

    project.toml takes precedence if both exist (it may carry custom metadata
    like tags or an explicit group override).
    """
    if not root.is_dir():
        return {}

    found: dict[str, dict] = {}

    # Pass 1: folders with a project.toml marker (full metadata available)
    for marker_path in root.rglob(MARKER_FILE):
        project_dir = marker_path.parent
        meta = read_marker_file(marker_path)
        if not meta:
            continue

        name = meta.get("name") or project_dir.name
        group = meta.get("group")
        if group is None:
            try:
                rel = project_dir.relative_to(root)
                group = str(rel.parent) if str(rel.parent) != "." else None
            except ValueError:
                group = None

        found[name] = {
            "path": str(project_dir),
            "group": group,
            "tags": meta.get("tags", []),
            "native": False,
        }

    # Pass 2: folders with a native indicator but no project.toml — these
    # were registered without a marker file by design (no redundant toml).
    # We walk depth-first and stop at the first indicator found per branch.
    existing_paths = {v["path"] for v in found.values()}

    def _walk_for_natives(folder: Path) -> None:
        if not folder.is_dir():
            return
        try:
            entries = list(folder.iterdir())
        except (PermissionError, FileNotFoundError):
            return

        has_marker = (folder / MARKER_FILE).exists()
        if has_marker:
            return  # already covered by pass 1; don't look inside

        if _has_strong_project_signal(folder):
            # Skip if this path is already known (registered in pass 1 under
            # any name — avoids double-listing a project that has both a
            # project.toml AND a native indicator file).
            if str(folder) in existing_paths:
                return
            name = _read_native_project_name(folder) or folder.name
            if name not in found:
                try:
                    rel = folder.relative_to(root)
                    group = str(rel.parent) if str(rel.parent) != "." else None
                except ValueError:
                    group = None
                found[name] = {
                    "path": str(folder),
                    "group": group,
                    "tags": [],
                    "native": True,
                }
                existing_paths.add(str(folder))
            return  # stop descending once we've found the project root

        for entry in sorted(e for e in entries if e.is_dir()):
            if not _is_ignorable_dir(entry):
                _walk_for_natives(entry)

    _walk_for_natives(root)
    return found


# Folders that are never themselves treated as a project, when scanning for things to init.
_IGNORED_DIR_NAMES = {
    ".git", ".svn", ".hg", "node_modules", "__pycache__", ".venv", "venv",
    "dist", "build", ".idea", ".vscode", "target", ".pytest_cache", ".mypy_cache",
    "env", "virtualenv", "site-packages",
}

# Files/dirs whose presence in a folder is a strong signal "this is a project
# root" by itself, regardless of how many subfolders it has.
_PROJECT_MARKER_FILES = {
    # VCS
    ".git", ".hg", ".svn",
    # Node / JS / TS
    "package.json",
    # Python
    "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "Pipfile", "environment.yml",
    # Rust
    "Cargo.toml",
    # Go
    "go.mod",
    # Java / Kotlin / Scala
    "pom.xml", "build.gradle", "build.gradle.kts", "build.sbt",
    # Swift
    "Package.swift",
    # PHP
    "composer.json",
    # Ruby
    "Gemfile",
    # Perl
    "cpanfile",
    # C / C++ / generic build
    "CMakeLists.txt", "Makefile",
    # Elixir / Erlang
    "mix.exs", "rebar.config",
    # Clojure
    "project.clj", "deps.edn",
    # Dart / Flutter
    "pubspec.yaml",
    # Containers / infra-as-code
    "Dockerfile", "docker-compose.yml", "docker-compose.yaml", "Vagrantfile",
    # Local config/secrets — a running app/service of some kind lives here
    ".env",
}

# File/dir extensions whose presence (anywhere directly inside a folder)
# signals a project root, for ecosystems where the marker isn't one fixed
# filename — e.g. a .NET solution is some-name.sln, not always the same name.
_PROJECT_MARKER_EXTENSIONS = {
    ".csproj", ".sln", ".fsproj", ".vbproj",   # .NET
    ".xcodeproj", ".xcworkspace",              # Xcode
    ".iml",                                    # IntelliJ/JetBrains module
    ".tf",                                     # Terraform
    ".cabal",                                  # Haskell
    ".rockspec",                               # Lua / LuaRocks
}

# Extensions that mean "there is actual source code here" — as opposed to
# assets (images, audio, fonts), data, or plain documentation. Used as a gate
# before any fallback ever registers a folder as a project: a folder (or a
# whole branch of folders) with no manifest file of its own AND no code
# anywhere inside it isn't a software project at all — e.g. a folder of
# icon/sound/material sub-folders for a GUI — and should be skipped entirely
# rather than force-classified as "the project" just because it happens to be
# a dead end or a branching point in the directory tree.
_CODE_FILE_EXTENSIONS = {
    ".py", ".pyw", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx",
    ".go", ".rs", ".java", ".kt", ".kts", ".scala",
    ".c", ".h", ".cpp", ".hpp", ".cc", ".cxx", ".cs",
    ".rb", ".php", ".swift", ".lua", ".pl", ".pm",
    ".sh", ".bash", ".zsh", ".ps1",
    ".ex", ".exs", ".erl", ".hs", ".clj", ".cljs", ".ml", ".fs", ".fsx",
    ".dart", ".vue", ".svelte", ".m", ".mm", ".r", ".jl", ".groovy",
}


def _is_venv_dir(folder: Path) -> bool:
    """True if `folder` looks like a Python virtual environment root.

    Checked via pyvenv.cfg (the canonical marker, written by venv/virtualenv
    regardless of the folder's name) as well as common naming patterns, since
    venvs are often named things like 'myvenv' rather than just 'venv'.
    """
    if (folder / "pyvenv.cfg").exists():
        return True
    name_l = folder.name.lower()
    return "venv" in name_l or name_l in {"env", "virtualenv"}


def _is_ignorable_dir(folder: Path) -> bool:
    """True if `folder` should never be descended into or treated as a candidate."""
    if folder.name in _IGNORED_DIR_NAMES or folder.name.startswith("."):
        return True
    return _is_venv_dir(folder)


def _has_strong_project_signal(folder: Path) -> bool:
    """True if `folder` contains a file/dir that conventionally marks a project root:
    a known marker filename, a known marker extension (.csproj, .xcodeproj, ...),
    or a venv living directly inside it."""
    if any((folder / marker).exists() for marker in _PROJECT_MARKER_FILES):
        return True
    if not folder.is_dir():
        return False
    for entry in folder.iterdir():
        if entry.is_dir() and _is_venv_dir(entry):
            return True
        if entry.suffix in _PROJECT_MARKER_EXTENSIONS:
            return True
    return False


def _relevant_children(folder: Path) -> list[Path]:
    """Subdirectories of `folder` worth considering, excluding hidden/ignored/venv dirs."""
    if not folder.is_dir():
        return []
    return sorted(
        d for d in folder.iterdir()
        if d.is_dir() and not _is_ignorable_dir(d)
    )


def _group_for(folder: Path, root: Path) -> str | None:
    """The group label for `folder`, derived from its path relative to `root`."""
    rel_parent = folder.relative_to(root).parent
    return str(rel_parent) if str(rel_parent) != "." else None


def _has_code_in_subtree(folder: Path) -> bool:
    """True if `folder`, or anything beneath it (excluding ignorable dirs),
    contains at least one file with a recognized source-code extension.
    Short-circuits on the first match. This is the gate every fallback
    registration has to pass: a folder (or a whole branch of folders) with no
    manifest of its own and no actual code anywhere inside isn't a software
    project — e.g. a folder of icon/sound/material sub-folders for a GUI —
    so it should be skipped entirely rather than force-classified as 'the
    project' just because it happens to be a dead end or a branching point.
    """
    if not folder.is_dir():
        return False
    try:
        entries = list(folder.iterdir())
    except (PermissionError, FileNotFoundError):
        return False

    if any(e.is_file() and e.suffix.lower() in _CODE_FILE_EXTENSIONS for e in entries):
        return True

    return any(
        _has_code_in_subtree(e)
        for e in entries
        if e.is_dir() and not _is_ignorable_dir(e)
    )


def _explore(folder: Path, include_empty: bool = False) -> tuple[bool, list[Path]]:
    """Bottom-up search of `folder`'s subtree for confirmed project indicators.

    Returns (any_confirmed, project_paths):
    - If `folder` itself carries a real indicator, that's the project: (True, [folder]).
    - If some of its children's subtrees are confirmed and others aren't, only
      the confirmed ones are kept — an unconfirmed sibling branch next to a
      confirmed one is simply left alone (not promoted, not merged in).
    - If NOTHING anywhere in `folder`'s subtree is confirmed, AND folder has
      more than one child, AND (there's actual code evidence somewhere in the
      subtree, OR include_empty is True), `folder` itself becomes the one
      project for that whole unconfirmed branch — this is the case that
      matters: several sibling sub-folders (component folders, whatever
      they're named) that individually carry no manifest shouldn't each be
      separately guessed at as their own project; they collapse together at
      the point where they actually branch. But if there's no code anywhere
      in the branch either (just assets/resources, e.g. a folder of
      icon/material sub-folders) and include_empty is False, nothing gets
      collapsed or registered — it isn't a software project at all, so the
      fallback doesn't apply.
    - If folder has zero or exactly one child, or nothing collapses here,
      defer the decision to the caller instead — this is what lets recursion
      pass straight through single-child wrapper folders (e.g.
      web_projects -> Lore -> lore-engine) so the eventual collapse lands at
      the deepest folder that actually branches, not at an arbitrary wrapper
      above it.
    """
    if (folder / MARKER_FILE).exists():
        return True, []  # already a project; nothing new, but this subtree "has one"

    if _is_ignorable_dir(folder):
        return False, []

    if _has_strong_project_signal(folder):
        return True, [folder]

    children = _relevant_children(folder)
    if not children:
        return False, []  # true dead end with no signal of its own; let the caller decide

    child_results = [_explore(child, include_empty) for child in children]

    if any(confirmed for confirmed, _ in child_results):
        paths = [p for confirmed, ps in child_results if confirmed for p in ps]
        return True, paths

    if len(children) > 1 and (include_empty or _has_code_in_subtree(folder)):
        # A genuine branching point where every sibling came up empty, but
        # there's real code somewhere in here (or include_empty says don't
        # bother checking): collapse the whole branch into one project here.
        return True, [folder]

    # Either a single unconfirmed child (keep deferring upward), or no code
    # evidence anywhere in this branch and include_empty is off (not a
    # project at all).
    return False, []


def _read_native_project_name(folder: Path) -> str | None:
    """Try to read a human-friendly project name from a native indicator file
    (pyproject.toml, package.json, Cargo.toml, go.mod, pubspec.yaml, pom.xml,
    mix.exs). Falls back to None if the file isn't parseable or has no name
    field — caller should then fall back to folder.name."""
    # pyproject.toml — [project] name = "..."  or [tool.poetry] name = "..."
    for fname in ("pyproject.toml",):
        f = folder / fname
        if f.exists():
            try:
                import tomllib  # type: ignore
            except ImportError:
                try:
                    import tomli as tomllib  # type: ignore
                except ImportError:
                    break
            try:
                data = tomllib.loads(f.read_text())
                return (data.get("project", {}).get("name")
                        or data.get("tool", {}).get("poetry", {}).get("name"))
            except Exception:
                pass

    # package.json — "name": "..."
    pj = folder / "package.json"
    if pj.exists():
        try:
            import json
            data = json.loads(pj.read_text())
            return data.get("name") or None
        except Exception:
            pass

    # Cargo.toml — [package] name = "..."
    ct = folder / "Cargo.toml"
    if ct.exists():
        try:
            import tomllib  # type: ignore
        except ImportError:
            try:
                import tomli as tomllib  # type: ignore
            except ImportError:
                return None
        try:
            data = tomllib.loads(ct.read_text())
            return data.get("package", {}).get("name")
        except Exception:
            pass

    # go.mod — first line: "module <name>"
    gm = folder / "go.mod"
    if gm.exists():
        try:
            first = gm.read_text().splitlines()[0]
            if first.startswith("module "):
                return first.split()[1].split("/")[-1]
        except Exception:
            pass

    # pubspec.yaml — "name: <name>"
    ps = folder / "pubspec.yaml"
    if ps.exists():
        try:
            for line in ps.read_text().splitlines():
                if line.startswith("name:"):
                    return line.split(":", 1)[1].strip()
        except Exception:
            pass

    # pom.xml — <artifactId>...</artifactId>
    pom = folder / "pom.xml"
    if pom.exists():
        try:
            import re
            m = re.search(r"<artifactId>([^<]+)</artifactId>", pom.read_text())
            if m:
                return m.group(1).strip()
        except Exception:
            pass

    # mix.exs — app: :<name>
    mx = folder / "mix.exs"
    if mx.exists():
        try:
            import re
            m = re.search(r"app:\s*:(\w+)", mx.read_text())
            if m:
                return m.group(1)
        except Exception:
            pass

    return None


def _candidate_init_dirs(
    root: Path, include_empty: bool = False
) -> list[tuple[Path, str | None, bool, list[str]]]:
    """Find folders to treat as projects for 'init', returning a list of
    (folder, group, has_native_indicator) tuples.

    `has_native_indicator` is True when the folder already has a real manifest
    file (pyproject.toml, package.json, Cargo.toml, .git, etc.) — these
    folders should be registered in rudra's registry directly WITHOUT writing
    a project.toml on top of their existing manifest. False means the folder
    has only source code (no manifest), so a project.toml is needed to track
    it.

    For each top-level entry under `root`, _explore() searches its whole
    subtree bottom-up for confirmed project indicators. Branches with a real
    indicator are registered individually, however many of them there are or
    whatever they're named (this is what correctly splits e.g. several
    independent sub-projects sitting in one folder). A branch with no
    indicator anywhere collapses to a single project at the deepest point
    where it actually branches into multiple unconfirmed children — but only
    if there's real code evidence somewhere in that branch (unless
    include_empty is True). A top-level entry (or branch) with no manifest
    and no code anywhere in it at all — e.g. a folder that's purely
    images/icons/audio/material sub-folders — isn't registered as anything by
    default; it's simply not a software project. Pass include_empty=True to
    register such folders anyway. Skips anything already containing a
    project.toml."""
    candidates: list[tuple[Path, str | None, bool, list[str]]] = []
    if not root.is_dir():
        return candidates

    for entry in _relevant_children(root):
        if (entry / MARKER_FILE).exists():
            continue  # already a project

        confirmed, paths = _explore(entry, include_empty)
        if confirmed:
            for p in paths:
                has_indicator = _has_strong_project_signal(p)
                lang = _detect_language(p)
                tags = _detect_tags(p, lang)
                candidates.append((p, _group_for(p, root), has_indicator, tags))
        elif include_empty or _has_code_in_subtree(entry):
            lang = _detect_language(entry)
            tags = _detect_tags(entry, lang)
            candidates.append((entry, _group_for(entry, root), False, tags))
        # else: no manifest and no code anywhere — not a project, skip.

    return sorted(candidates, key=lambda c: str(c[0]))



# ---------------------------------------------------------------------------
# Language / tag detection — maps which indicator files are present in a
# project folder to a human-readable language/stack name and a tag list.
# ---------------------------------------------------------------------------

_INDICATOR_TO_LANGUAGE: dict[str, str] = {
    "pyproject.toml": "python",
    "setup.py": "python",
    "setup.cfg": "python",
    "requirements.txt": "python",
    "Pipfile": "python",
    "environment.yml": "python",
    "package.json": "node",
    "Cargo.toml": "rust",
    "go.mod": "go",
    "pom.xml": "java",
    "build.gradle": "java",
    "build.gradle.kts": "kotlin",
    "build.sbt": "scala",
    "Package.swift": "swift",
    "mix.exs": "elixir",
    "Gemfile": "ruby",
    "composer.json": "php",
    "pubspec.yaml": "flutter",
    "cpanfile": "perl",
    "rebar.config": "erlang",
    "project.clj": "clojure",
    "deps.edn": "clojure",
    "CMakeLists.txt": "cpp",
    "Makefile": "c",
    "Dockerfile": "docker",
    "docker-compose.yml": "docker",
    "docker-compose.yaml": "docker",
    "Vagrantfile": "vagrant",
    ".env": "config",
}

_EXTENSION_TO_LANGUAGE: dict[str, str] = {
    ".csproj": "dotnet",
    ".sln": "dotnet",
    ".fsproj": "dotnet",
    ".vbproj": "dotnet",
    ".xcodeproj": "swift",
    ".xcworkspace": "swift",
    ".cabal": "haskell",
    ".rockspec": "lua",
    ".tf": "terraform",
    ".iml": "java",
}

# Extra tags derived from co-presence of certain files alongside the main language
_EXTRA_TAG_INDICATORS: list[tuple[str, str]] = [
    ("Dockerfile", "docker"),
    ("docker-compose.yml", "docker"),
    ("docker-compose.yaml", "docker"),
    ("compose.yaml", "docker"),
    ("compose.yml", "docker"),
    (".github", "ci"),
    (".gitlab-ci.yml", "ci"),
    (".travis.yml", "ci"),
    ("Jenkinsfile", "ci"),
    ("tsconfig.json", "typescript"),
    ("tailwind.config.js", "tailwind"),
    ("tailwind.config.ts", "tailwind"),
    ("vite.config.js", "vite"),
    ("vite.config.ts", "vite"),
    ("next.config.js", "nextjs"),
    ("next.config.mjs", "nextjs"),
    ("next.config.ts", "nextjs"),
    ("svelte.config.js", "svelte"),
    ("vue.config.js", "vue"),
    ("manage.py", "django"),
    ("app.py", "flask"),
    ("main.py", "python"),
    ("Cargo.lock", "rust"),
    ("go.sum", "go"),
    ("pubspec.yaml", "flutter"),
]


def _detect_language(folder: Path) -> str | None:
    """Return the primary language/stack for `folder` based on which indicator
    files are present. Returns None for VCS-only or unknown projects."""
    # Check pubspec for flutter vs dart
    if (folder / "pubspec.yaml").exists():
        try:
            content = (folder / "pubspec.yaml").read_text(encoding="utf-8", errors="ignore")
            if "flutter:" in content or "sdk: flutter" in content:
                return "flutter"
            return "dart"
        except Exception:
            return "flutter"

    # Check fixed filenames first (most reliable)
    for fname, lang in _INDICATOR_TO_LANGUAGE.items():
        if (folder / fname).exists() and lang not in ("docker", "vagrant", "config"):
            return lang
    # Fall back to extension-based detection
    try:
        for entry in folder.iterdir():
            lang = _EXTENSION_TO_LANGUAGE.get(entry.suffix)
            if lang:
                return lang
    except (PermissionError, FileNotFoundError):
        pass
    # VCS-only (.git present but nothing else matched above)
    if (folder / ".git").exists():
        return "git"
    return None


def _detect_tags(folder: Path, primary_language: str | None = None) -> list[str]:
    """Build a tag list for `folder`. Starts with the primary language, then
    adds framework and tool context tags (docker, nextjs, vite, tailwind, etc.)."""
    tags: list[str] = []
    if primary_language and primary_language not in ("git", "config"):
        tags.append(primary_language)

    # 1. File-based indicators
    for fname, tag in _EXTRA_TAG_INDICATORS:
        if tag not in tags and (folder / fname).exists():
            tags.append(tag)

    # 2. Package.json framework inspection
    pj = folder / "package.json"
    if pj.exists():
        try:
            import json
            data = json.loads(pj.read_text(encoding="utf-8", errors="ignore"))
            all_deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            framework_checks = [
                ("react", "react"),
                ("next", "nextjs"),
                ("vue", "vue"),
                ("svelte", "svelte"),
                ("@angular/core", "angular"),
                ("express", "express"),
                ("fastify", "fastify"),
                ("tailwindcss", "tailwind"),
                ("vite", "vite"),
                ("electron", "electron"),
                ("@tauri-apps/api", "tauri"),
            ]
            for dep_pkg, tag_name in framework_checks:
                if dep_pkg in all_deps and tag_name not in tags:
                    tags.append(tag_name)
        except Exception:
            pass

    # 3. Python pyproject.toml / requirements.txt framework inspection
    reqs = folder / "requirements.txt"
    if reqs.exists():
        try:
            content = reqs.read_text(encoding="utf-8", errors="ignore").lower()
            if "fastapi" in content and "fastapi" not in tags:
                tags.append("fastapi")
            if "flask" in content and "flask" not in tags:
                tags.append("flask")
            if "django" in content and "django" not in tags:
                tags.append("django")
            if "torch" in content or "tensorflow" in content:
                tags.append("ai/ml")
        except Exception:
            pass

    return tags
