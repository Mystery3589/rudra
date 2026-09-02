"""Setup section: dev environment — language runtimes and version managers."""

from rudra.setup._app import console
from rudra.setup.helpers import (
    ask_choice, ask_multi, ask_section, info, install_packages, ok,
    section_header, section_skip, warn,
)
from rudra.shell import have, run, capture


def setup_dev() -> None:
    section_header("Dev Environment", "Install language runtimes, version managers, and common tooling.")

    if not ask_section("Dev environment"):
        section_skip("Dev environment")
        return

    stacks = ask_multi(
        "Which language stacks do you want to set up?",
        ["Python", "Node / JavaScript", "Rust", "Go", "Java / JVM", "Lua", "C / C++"],
        defaults=[0, 1, 2],
    )

    handlers = {
        "Python":             _setup_python,
        "Node / JavaScript":  _setup_node,
        "Rust":               _setup_rust,
        "Go":                 _setup_go,
        "Java / JVM":         _setup_java,
        "Lua":                _setup_lua,
        "C / C++":            _setup_c,
    }

    for stack in stacks:
        if stack in handlers:
            handlers[stack]()


# ── Python ────────────────────────────────────────────────────────────────────

def _setup_python() -> None:
    console.print()
    console.print("  [bold]Python[/bold]")

    method = ask_choice(
        "Python version manager?",
        ["pyenv (manage multiple Python versions)", "uv (fast all-in-one: pyenv + pip + venv)", "system Python only", "skip"],
        default=1,
    )

    if method == "skip":
        return

    if method == "system Python only":
        install_packages(["python3", "python3-pip"], "Python")
        ok("System Python installed.")
        return

    if method == "uv (fast all-in-one: pyenv + pip + venv)":
        if have("uv"):
            ok("uv already installed.")
        else:
            run(
                'curl -LsSf https://astral.sh/uv/install.sh | sh',
                "Installing uv", shell=True, check=False,
            )
            ok("uv installed.")
        console.print("  [dim]Add '$HOME/.local/bin' to PATH if not already present.[/dim]")
        return

    # pyenv
    if have("pyenv"):
        ok("pyenv already installed.")
    else:
        run(
            'curl -fsSL https://pyenv.run | bash',
            "Installing pyenv", shell=True, check=False,
        )
        ok("pyenv installed.")
    console.print(
        "  [dim]Add to ~/.zshrc / ~/.bashrc:\n"
        "  export PYENV_ROOT=\"$HOME/.pyenv\"\n"
        "  command -v pyenv >/dev/null && eval \"$(pyenv init -)\"[/dim]"
    )


# ── Node ──────────────────────────────────────────────────────────────────────

def _setup_node() -> None:
    console.print()
    console.print("  [bold]Node / JavaScript[/bold]")

    method = ask_choice(
        "Node version manager?",
        ["nvm (most common)", "fnm (fast, Rust-based)", "system Node only", "skip"],
        default=0,
    )

    if method == "skip":
        return

    if method == "system Node only":
        install_packages(["nodejs", "npm"], "Node")
        ok("System Node installed.")
        return

    if method == "fnm (fast, Rust-based)":
        if have("fnm"):
            ok("fnm already installed.")
        else:
            run(
                'curl -fsSL https://fnm.vercel.app/install | bash',
                "Installing fnm", shell=True, check=False,
            )
            ok("fnm installed.")
        console.print("  [dim]Add 'eval \"$(fnm env --use-on-cd)\"' to your shell rc.[/dim]")
    else:
        # nvm
        if have("nvm"):
            ok("nvm already installed.")
        else:
            run(
                'curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/HEAD/install.sh | bash',
                "Installing nvm", shell=True, check=False,
            )
            ok("nvm installed.")
        console.print("  [dim]Restart your shell or 'source ~/.nvm/nvm.sh', then run 'nvm install --lts'.[/dim]")


# ── Rust ──────────────────────────────────────────────────────────────────────

def _setup_rust() -> None:
    console.print()
    console.print("  [bold]Rust[/bold]")

    if have("rustup"):
        ok("rustup already installed.")
        code, out = capture(["rustup", "show"])
        info(out.splitlines()[0] if out else "")
    else:
        run(
            'curl --proto \'=https\' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y',
            "Installing rustup + stable toolchain", shell=True, check=False,
        )
        ok("Rust installed via rustup.")
    console.print("  [dim]Run 'source $HOME/.cargo/env' or restart your shell.[/dim]")


# ── Go ────────────────────────────────────────────────────────────────────────

def _setup_go() -> None:
    console.print()
    console.print("  [bold]Go[/bold]")

    if have("go"):
        code, out = capture(["go", "version"])
        ok(f"Go already installed: {out.strip()}")
        return

    method = ask_choice(
        "How to install Go?",
        ["Package manager (system Go)", "g (Go version manager — like nvm for Go)", "skip"],
        default=0,
    )

    if method == "skip":
        return

    if method == "g (Go version manager — like nvm for Go)":
        run(
            'curl -sSL https://git.io/g-install | sh -s -- -y',
            "Installing g (Go version manager)", shell=True, check=False,
        )
        ok("g installed. Run 'g install latest' to get the latest Go.")
    else:
        install_packages(["go"], "Go")
        ok("Go installed via package manager.")

    console.print("  [dim]Ensure $GOPATH/bin (~/.local/go/bin) is in your PATH.[/dim]")


# ── Java ──────────────────────────────────────────────────────────────────────

def _setup_java() -> None:
    console.print()
    console.print("  [bold]Java / JVM[/bold]")

    if have("java"):
        code, out = capture(["java", "--version"])
        ok(f"Java already installed: {out.splitlines()[0] if out else 'unknown version'}")
        return

    method = ask_choice(
        "Which Java distribution?",
        [
            "OpenJDK (system package manager)",
            "SDKMAN (manage multiple JVMs, Kotlin, Gradle, Maven)",
            "skip",
        ],
        default=0,
    )

    if method == "skip":
        return

    if method == "SDKMAN (manage multiple JVMs, Kotlin, Gradle, Maven)":
        run(
            'curl -s "https://get.sdkman.io" | bash',
            "Installing SDKMAN", shell=True, check=False,
        )
        ok("SDKMAN installed.")
        console.print("  [dim]Run 'source ~/.sdkman/bin/sdkman-init.sh', then 'sdk install java'.[/dim]")
    else:
        install_packages(["default-jdk"], "Java")
        ok("OpenJDK installed.")


# ── Lua ───────────────────────────────────────────────────────────────────────

def _setup_lua() -> None:
    console.print()
    console.print("  [bold]Lua[/bold]")

    pkgs = ["lua", "luarocks"]
    install_packages(pkgs, "Lua")
    ok("Lua + luarocks installed.")


# ── C / C++ ───────────────────────────────────────────────────────────────────

def _setup_c() -> None:
    console.print()
    console.print("  [bold]C / C++[/bold]")

    pkgs_choice = ask_multi(
        "Which C/C++ tooling do you want?",
        ["gcc + g++", "clang + clang++", "cmake", "make", "gdb", "valgrind"],
        defaults=[0, 2, 3],
    )

    pkg_names = {
        "gcc + g++": "gcc",
        "clang + clang++": "clang",
        "cmake": "cmake",
        "make": "make",
        "gdb": "gdb",
        "valgrind": "valgrind",
    }

    to_install = [pkg_names[p] for p in pkgs_choice]
    if to_install:
        install_packages(to_install, "C/C++")
        ok("C/C++ toolchain installed.")
