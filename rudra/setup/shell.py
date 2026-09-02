"""Setup section: shell — zsh/bash, oh-my-zsh, plugins."""

from rudra.setup._app import console
from rudra.setup.helpers import (
    ask_choice, ask_multi, ask_section, info, install_packages, ok,
    section_header, section_skip, warn,
)
from rudra.shell import capture, have, run


def setup_shell() -> None:
    section_header("Shell", "Set up your default shell and prompt framework.")

    if not ask_section("Shell"):
        section_skip("Shell")
        return

    shell_choice = ask_choice(
        "Which shell do you want as default?",
        ["zsh", "bash", "skip (keep current)"],
        default=0,
    )

    if shell_choice == "skip (keep current)":
        info("Keeping current shell.")
    elif shell_choice == "zsh":
        if not have("zsh"):
            install_packages(["zsh"], "shell")
        _, zsh_path = capture(["which", "zsh"])
        zsh_path = zsh_path.strip()
        if zsh_path:
            run(["chsh", "-s", zsh_path], "Setting zsh as default shell", check=False)
            ok("Default shell set to zsh.")
        else:
            warn("Could not find zsh path after install.")

        _setup_omz()
    elif shell_choice == "bash":
        _, bash_path = capture(["which", "bash"])
        bash_path = bash_path.strip()
        if bash_path:
            run(["chsh", "-s", bash_path], "Setting bash as default shell", check=False)
            ok("Default shell set to bash.")
        _setup_bash_extras()


def _setup_omz() -> None:
    if not ask_section("oh-my-zsh (zsh framework)"):
        return

    if have("omz"):
        ok("oh-my-zsh already installed.")
    else:
        console.print("  [dim]Installing oh-my-zsh...[/dim]")
        run(
            "sh -c \"$(curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)\" -- --unattended",
            "Installing oh-my-zsh",
            shell=True,
            check=False,
        )
        ok("oh-my-zsh installed.")

    plugins = ask_multi(
        "Which zsh plugins do you want?",
        [
            "zsh-autosuggestions",
            "zsh-syntax-highlighting",
            "zsh-z (directory jumper)",
            "fzf-tab (fzf-powered tab completion)",
        ],
        defaults=[0, 1],
    )

    omz_custom = "$HOME/.oh-my-zsh/custom/plugins"
    plugin_repos = {
        "zsh-autosuggestions": "https://github.com/zsh-users/zsh-autosuggestions",
        "zsh-syntax-highlighting": "https://github.com/zsh-users/zsh-syntax-highlighting",
        "zsh-z (directory jumper)": "https://github.com/agkozak/zsh-z",
        "fzf-tab (fzf-powered tab completion)": "https://github.com/Aloxaf/fzf-tab",
    }
    plugin_dirnames = {
        "zsh-autosuggestions": "zsh-autosuggestions",
        "zsh-syntax-highlighting": "zsh-syntax-highlighting",
        "zsh-z (directory jumper)": "zsh-z",
        "fzf-tab (fzf-powered tab completion)": "fzf-tab",
    }

    for plugin in plugins:
        dirname = plugin_dirnames[plugin]
        repo = plugin_repos[plugin]
        run(
            f"git clone --depth 1 {repo} {omz_custom}/{dirname} 2>/dev/null || true",
            f"Installing plugin: {dirname}",
            shell=True,
            check=False,
        )
        ok(f"Plugin ready: {dirname}")

    if plugins:
        names = " ".join(plugin_dirnames[p] for p in plugins)
        console.print(
            f"\n  [dim]Add these to the plugins=(...) line in your ~/.zshrc:[/dim]"
            f"\n  [cyan]{names}[/cyan]"
        )

    # Prompt theme
    theme = ask_choice(
        "Which prompt theme do you want?",
        ["robbyrussell (default)", "agnoster", "powerlevel10k", "starship (cross-shell)", "skip"],
        default=0,
    )

    if theme == "powerlevel10k":
        run(
            "git clone --depth 1 https://github.com/romkatv/powerlevel10k.git $HOME/.oh-my-zsh/custom/themes/powerlevel10k 2>/dev/null || true",
            "Installing powerlevel10k",
            shell=True,
            check=False,
        )
        console.print("  [dim]Set ZSH_THEME=\"powerlevel10k/powerlevel10k\" in ~/.zshrc, then run 'p10k configure'.[/dim]")
        ok("powerlevel10k installed.")
    elif theme == "starship (cross-shell)":
        run(
            "sh -c \"$(curl -fsSL https://starship.rs/install.sh)\" -- -y",
            "Installing starship",
            shell=True,
            check=False,
        )
        console.print("  [dim]Add 'eval \"$(starship init zsh)\"' to the end of your ~/.zshrc.[/dim]")
        ok("starship installed.")
    elif theme != "skip":
        theme_name = theme.split()[0]
        console.print(f"  [dim]Set ZSH_THEME=\"{theme_name}\" in ~/.zshrc.[/dim]")


def _setup_bash_extras() -> None:
    if not ask_section("bash extras (bash-completion, powerline-go)"):
        return
    install_packages(["bash-completion"], "bash extras")
    ok("bash-completion installed.")
