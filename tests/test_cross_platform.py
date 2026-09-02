import platform
from pathlib import Path
from rudra.pkgmanagers import _KNOWN, _sudo
from rudra.project.search import get_user_shell
from rudra.project.env import _venv_bin_dir, _venv_pip


def test_cross_platform_shell():
    shell = get_user_shell()
    assert isinstance(shell, str)
    assert len(shell) > 0


def test_cross_platform_venv_paths():
    p = Path("/tmp/test_project/.venv")
    bin_dir = _venv_bin_dir(p)
    pip_path = _venv_pip(p)
    if platform.system() == "Windows":
        assert bin_dir == p / "Scripts"
        assert pip_path == p / "Scripts" / "pip.exe"
    else:
        assert bin_dir == p / "bin"
        assert pip_path == p / "bin" / "pip"


def test_known_backends_include_cross_platform():
    # macOS
    assert "brew" in _KNOWN
    assert "port" in _KNOWN
    # Windows
    assert "winget" in _KNOWN
    assert "choco" in _KNOWN
    assert "scoop" in _KNOWN
    # Universal / modern language
    assert "uv" in _KNOWN
    assert "pnpm" in _KNOWN
    assert "yarn" in _KNOWN
    assert "bun" in _KNOWN


def test_sudo_cross_platform_safety():
    cmd = _sudo("apt", "update")
    if platform.system() == "Windows":
        assert cmd[0] != "sudo"
    assert isinstance(cmd, list)
