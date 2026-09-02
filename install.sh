#!/usr/bin/env bash
# ==============================================================================
#  ⚡ Rudra Universal Installer & Updater
#  Auto-detects OS, installs system prerequisites, and configures Rudra CLI
#
#  Usage:
#    ./install.sh             # Full clean installation
#    ./install.sh --update    # Update Rudra to latest version from GitHub
#    ./install.sh --dev       # Install in editable development mode
#    ./install.sh --ssh       # Use SSH clone URL instead of HTTPS
#    ./install.sh --help      # Show options
# ==============================================================================
set -e

# --- Visual Styling ---
BOLD='\033[1m'
CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
DIM='\033[2m'
NC='\033[0m' # No Color

REPO_HTTPS="https://github.com/Mystery3589/rudra.git"
REPO_SSH="git@github.com:Mystery3589/rudra.git"
REPO_URL="${REPO_HTTPS}"
DEFAULT_BRANCH="master"
MODE="install"
DEV_MODE=false
BRANCH="${DEFAULT_BRANCH}"

# Parse command-line arguments
while [ "$#" -gt 0 ]; do
    case "$1" in
        --update|-u|update)
            MODE="update"
            shift
            ;;
        --dev|-e|--editable)
            DEV_MODE=true
            shift
            ;;
        --ssh)
            REPO_URL="${REPO_SSH}"
            shift
            ;;
        --https)
            REPO_URL="${REPO_HTTPS}"
            shift
            ;;
        --branch|-b)
            BRANCH="$2"
            shift 2
            ;;
        --help|-h)
            echo -e "${BOLD}Rudra Installer & Updater${NC}"
            echo -e "Usage: ./install.sh [options]\n"
            echo -e "Options:"
            echo -e "  --update, -u       Update Rudra to the latest version from GitHub"
            echo -e "  --dev, -e          Install in editable mode from current directory"
            echo -e "  --ssh              Use SSH repo URL (${REPO_SSH})"
            echo -e "  --https            Use HTTPS repo URL (${REPO_HTTPS})"
            echo -e "  --branch, -b NAME  Target specific branch/tag (default: master)"
            echo -e "  --help, -h         Show this message"
            exit 0
            ;;
        *)
            echo -e "${YELLOW}Unknown option: $1${NC}. Use --help for usage."
            shift
            ;;
    esac
done

LOCAL_SRC_DIR=""
if [ -f "pyproject.toml" ] && grep -q 'name = "rudra"' "pyproject.toml" 2>/dev/null; then
    LOCAL_SRC_DIR="$(pwd)"
fi

echo -e "${CYAN}${BOLD}"
cat << "BANNER"
  ██████╗ ██╗   ██╗██████╗ ██████╗  █████╗ 
  ██╔══██╗██║   ██║██╔══██╗██╔══██╗██╔══██╗
  ██████╔╝██║   ██║██║  ██║██████╔╝███████║
  ██╔══██╗██║   ██║██║  ██║██╔══██╗██╔══██║
  ██║  ██║╚██████╔╝██████╔╝██║  ██║██║  ██║
  ╚═╝  ╚═╝ ╚═════╝ ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝
BANNER
if [ "${MODE}" = "update" ]; then
    echo -e "${NC}${BOLD}⚡ Rudra Updater — Upgrading from GitHub (${BRANCH})${NC}\n"
else
    echo -e "${NC}${BOLD}⚡ Universal Operating System & Hardware Manager Installer${NC}\n"
fi

# --- 1. Detect Environment ---
OS_TYPE="$(uname -s)"
ARCH_TYPE="$(uname -m)"
DISTRO="unknown"

echo -e "${BOLD}🔍 Detecting Environment...${NC}"
echo -e "  • Kernel / OS : ${CYAN}${OS_TYPE}${NC}"
echo -e "  • Architecture: ${CYAN}${ARCH_TYPE}${NC}"
echo -e "  • Target Repo : ${CYAN}${REPO_URL}${NC} (${BRANCH})"

SUDO=""
if [ "$(id -u)" -ne 0 ]; then
    if command -v sudo >/dev/null 2>&1; then
        SUDO="sudo"
    fi
fi

# --- 2. Resolve Package Manager & Dependencies (only in install mode or if tools missing) ---
install_dependencies() {
    if command -v python3 >/dev/null 2>&1 && (command -v pipx >/dev/null 2>&1 || python3 -m venv --help >/dev/null 2>&1) && command -v git >/dev/null 2>&1 && command -v curl >/dev/null 2>&1; then
        echo -e "  • Core prerequisites (${GREEN}Python, Pip/Venv, Git, Curl${NC}) verified."
        return 0
    fi

    echo -e "\n${BOLD}📦 Resolving System Dependencies & Toolchains...${NC}"

    if [ "${OS_TYPE}" = "Linux" ]; then
        if [ -f /etc/os-release ]; then
            . /etc/os-release
            DISTRO="${ID:-linux}"
        fi
        echo -e "  • Linux Distribution: ${CYAN}${DISTRO}${NC}"

        case "${DISTRO}" in
            arch|manjaro|endeavouros|cachyos|garuda)
                echo -e "  • Installing prerequisites via pacman..."
                ${SUDO} pacman -Sy --noconfirm --needed python python-pip python-pipx git curl pciutils usbutils base-devel 2>/dev/null || true
                ;;
            ubuntu|debian|linuxmint|pop|raspbian)
                echo -e "  • Installing prerequisites via apt..."
                ${SUDO} apt-get update -qq
                ${SUDO} apt-get install -y -qq python3 python3-pip python3-venv pipx git curl pciutils usbutils build-essential 2>/dev/null || true
                ;;
            fedora|rhel|centos|almalinux|rocky)
                echo -e "  • Installing prerequisites via dnf..."
                ${SUDO} dnf install -y python3 python3-pip pipx git curl pciutils usbutils gcc 2>/dev/null || true
                ;;
            opensuse*|suse)
                echo -e "  • Installing prerequisites via zypper..."
                ${SUDO} zypper install -y python3 python3-pip pipx git curl pciutils usbutils gcc 2>/dev/null || true
                ;;
            alpine)
                echo -e "  • Installing prerequisites via apk..."
                ${SUDO} apk add python3 py3-pip git curl pciutils usbutils build-base 2>/dev/null || true
                ;;
            *)
                echo -e "  ${YELLOW}⚠ Proceeding with existing system toolchain...${NC}"
                ;;
        esac

    elif [ "${OS_TYPE}" = "Darwin" ]; then
        if command -v brew >/dev/null 2>&1; then
            echo -e "  • Ensuring Python & pipx via Homebrew..."
            brew install python pipx git curl 2>/dev/null || true
        fi
    fi
}

install_dependencies

# --- 3. Verify Python 3.9+ ---
PYTHON_BIN=""
for p in python3 python python3.14 python3.13 python3.12 python3.11 python3.10; do
    if command -v "$p" >/dev/null 2>&1; then
        PY_VER="$("$p" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null || echo "0.0")"
        PY_MAJOR="${PY_VER%%.*}"
        PY_MINOR="${PY_VER##*.}"
        if [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -ge 9 ]; then
            PYTHON_BIN="$p"
            break
        fi
    fi
done

if [ -z "${PYTHON_BIN}" ]; then
    echo -e "${RED}${BOLD}✖ Error: Python 3.9 or higher is required but not found.${NC}"
    exit 1
fi
echo -e "  • Using Python : ${GREEN}${PYTHON_BIN}${NC} (${PY_VER})"

# --- 4. Handle Update / Installation Execution ---
CORE_DEPS=("cryptography" "python-multipart" "fastapi" "uvicorn" "websockets" "pydantic")

# Resolve pipx binary
PIPX_BIN="$(command -v pipx || true)"
if [ -z "${PIPX_BIN}" ] && [ -n "${LOCAL_SRC_DIR}" ] && [ -x "${LOCAL_SRC_DIR}/.venv/bin/pipx" ]; then
    PIPX_BIN="${LOCAL_SRC_DIR}/.venv/bin/pipx"
fi

if [ "${MODE}" = "update" ]; then
    echo -e "\n${BOLD}🔄 Updating Rudra to Latest Version...${NC}"

    # If running inside a git checkout of Rudra, pull the latest changes
    if [ -n "${LOCAL_SRC_DIR}" ] && [ -d "${LOCAL_SRC_DIR}/.git" ]; then
        echo -e "  • Pulling latest code from ${CYAN}origin/${BRANCH}${NC}..."
        git -C "${LOCAL_SRC_DIR}" fetch origin "${BRANCH}" 2>/dev/null || true
        git -C "${LOCAL_SRC_DIR}" pull origin "${BRANCH}" 2>/dev/null || true

        if [ -n "${PIPX_BIN}" ]; then
            echo -e "  • Updating pipx deployment in editable mode..."
            "${PIPX_BIN}" install -e "${LOCAL_SRC_DIR}" --force
        else
            echo -e "  • Updating ~/.rudra/venv deployment..."
            VENV_DIR="${HOME}/.rudra/venv"
            "${VENV_DIR}/bin/pip" install -e "${LOCAL_SRC_DIR}" --upgrade --quiet
        fi
    else
        # Standalone update from remote GitHub URL
        TARGET_INSTALL="git+${REPO_URL}@${BRANCH}"
        echo -e "  • Deploying latest release from ${CYAN}${TARGET_INSTALL}${NC}..."
        if [ -n "${PIPX_BIN}" ]; then
            "${PIPX_BIN}" install "${TARGET_INSTALL}" --force
        else
            VENV_DIR="${HOME}/.rudra/venv"
            "${VENV_DIR}/bin/pip" install --upgrade "${TARGET_INSTALL}" --quiet
        fi
    fi

else
    # Standard Installation
    echo -e "\n${BOLD}🚀 Installing Rudra...${NC}"

    TARGET_INSTALL="${REPO_URL}"
    if [ -n "${LOCAL_SRC_DIR}" ]; then
        TARGET_INSTALL="${LOCAL_SRC_DIR}"
        echo -e "  • Installing from local workspace: ${CYAN}${LOCAL_SRC_DIR}${NC}"
    else
        TARGET_INSTALL="git+${REPO_URL}@${BRANCH}"
        echo -e "  • Installing from GitHub: ${CYAN}${TARGET_INSTALL}${NC}"
    fi

    INSTALL_SUCCESS=false

    # Method A: Pipx
    if [ -n "${PIPX_BIN}" ]; then
        echo -e "  • Deploying via ${CYAN}pipx${NC}..."
        if [ "${DEV_MODE}" = true ] || [ -n "${LOCAL_SRC_DIR}" ]; then
            "${PIPX_BIN}" install -e "${TARGET_INSTALL}" --force
        else
            "${PIPX_BIN}" install "${TARGET_INSTALL}" --force
        fi
        "${PIPX_BIN}" ensurepath >/dev/null 2>&1 || true
        INSTALL_SUCCESS=true
    fi

    # Method B: Isolated Virtualenv Fallback
    if [ "${INSTALL_SUCCESS}" = false ]; then
        echo -e "  • Deploying via standalone venv in ${CYAN}~/.rudra/venv${NC}..."
        VENV_DIR="${HOME}/.rudra/venv"
        mkdir -p "${HOME}/.rudra"
        "${PYTHON_BIN}" -m venv "${VENV_DIR}"
        "${VENV_DIR}/bin/pip" install --upgrade pip setuptools wheel --quiet
        if [ "${DEV_MODE}" = true ] || [ -n "${LOCAL_SRC_DIR}" ]; then
            "${VENV_DIR}/bin/pip" install -e "${TARGET_INSTALL}" --quiet
        else
            "${VENV_DIR}/bin/pip" install "${TARGET_INSTALL}" --quiet
        fi

        mkdir -p "${HOME}/.local/bin"
        ln -sf "${VENV_DIR}/bin/rudra" "${HOME}/.local/bin/rudra"
        INSTALL_SUCCESS=true
    fi
fi

# --- 5. Inject Required Dependencies & Configure Plugins ---
echo -e "\n${BOLD}🧩 Configuring Plugins & Runtime Dependencies...${NC}"
if [ -n "${PIPX_BIN}" ]; then
    for dep in "${CORE_DEPS[@]}"; do
        "${PIPX_BIN}" inject rudra "${dep}" --include-apps 2>/dev/null || true
    done
fi

# Initialize Rudra directories
mkdir -p "${HOME}/.rudra/plugins"
mkdir -p "${HOME}/.rudra/projects"
mkdir -p "${HOME}/.rudra/history"
mkdir -p "${HOME}/.rudra/backups"
mkdir -p "${HOME}/.rudra/vault/blobs"
chmod 700 "${HOME}/.rudra/vault" 2>/dev/null || true
chmod 700 "${HOME}/.rudra/vault/blobs" 2>/dev/null || true

# Synchronize plugins from local repo mirror if present
POSSIBLE_PLUGIN_SOURCES=(
    "${LOCAL_SRC_DIR}/../rudra-plugins-repo"
    "${LOCAL_SRC_DIR}/rudra-plugins-repo"
    "${HOME}/mystery/projects/python_projects/cmd_tool/rudra-plugins-repo"
    "${HOME}/mystery/projects/python_projects/rudra/rudra-plugins-repo"
)

for p_src in "${POSSIBLE_PLUGIN_SOURCES[@]}"; do
    if [ -d "${p_src}" ]; then
        for p_dir in "${p_src}"/rudra-*/; do
            if [ -d "${p_dir}" ] && [ -f "${p_dir}/plugin.toml" ]; then
                p_name="$(basename "${p_dir}")"
                cp -rf "${p_dir}" "${HOME}/.rudra/plugins/${p_name}" 2>/dev/null || true
            fi
        done
        # Ensure plugins.json is copied
        if [ -f "${p_src}/plugins.json" ]; then
            cp -f "${p_src}/plugins.json" "${HOME}/.rudra/plugins/plugins.json" 2>/dev/null || true
        fi
        break
    fi
done

# Ensure rudra_vault path linkage in active environments
if [ -d "${HOME}/.rudra/plugins/rudra-vault" ]; then
    # In pipx venv
    for pth_dir in "${HOME}/.local/share/pipx/venvs/rudra"/lib/python*/site-packages; do
        if [ -d "${pth_dir}" ]; then
            echo "${HOME}/.rudra/plugins/rudra-vault" > "${pth_dir}/rudra_vault.pth"
        fi
    done
    # In standalone venv
    for pth_dir in "${HOME}/.rudra/venv"/lib/python*/site-packages; do
        if [ -d "${pth_dir}" ]; then
            echo "${HOME}/.rudra/plugins/rudra-vault" > "${pth_dir}/rudra_vault.pth"
        fi
    done
fi

# --- 6. Configure Shell PATH ---
add_path_to_profile() {
    local profile_file="$1"
    local line='export PATH="$HOME/.local/bin:$PATH"'
    if [ -f "${profile_file}" ]; then
        if ! grep -qs 'HOME/.local/bin' "${profile_file}"; then
            echo -e "\n# Rudra CLI PATH\n${line}" >> "${profile_file}"
            echo -e "  • Added ~/.local/bin to ${CYAN}${profile_file}${NC}"
        fi
    fi
}

add_path_to_profile "${HOME}/.bashrc"
add_path_to_profile "${HOME}/.zshrc"
add_path_to_profile "${HOME}/.profile"
if [ -d "${HOME}/.config/fish" ]; then
    FISH_CONFIG="${HOME}/.config/fish/config.fish"
    if [ -f "${FISH_CONFIG}" ] && ! grep -qs 'HOME/.local/bin' "${FISH_CONFIG}"; then
        echo -e "\n# Rudra CLI PATH\nfish_add_path \$HOME/.local/bin" >> "${FISH_CONFIG}"
        echo -e "  • Added ~/.local/bin to ${CYAN}${FISH_CONFIG}${NC}"
    fi
fi

export PATH="${HOME}/.local/bin:${PATH}"

# --- 7. Verification & Launch ---
echo -e "\n${BOLD}🧪 Verifying Installation...${NC}"

RUDRA_EXEC="$(command -v rudra || echo "${HOME}/.local/bin/rudra")"
if [ -x "${RUDRA_EXEC}" ]; then
    echo -e "${GREEN}${BOLD}✓ Rudra operation confirmed!${NC} (${RUDRA_EXEC})"
    echo -e "\n${CYAN}─────────────────────────────────────────────────────────────${NC}"
    if [ "${MODE}" = "update" ]; then
        echo -e "${BOLD}🎉 Rudra successfully upgraded to the latest version!${NC}"
        echo -e "  • Run: ${CYAN}rudra --help${NC} to view available commands"
        echo -e "  • Run: ${CYAN}rudra plugin doctor${NC} to verify installed plugins"
        echo -e "  • Run: ${CYAN}rudra web start${NC} to launch the web dashboard"
    else
        echo -e "${BOLD}🚀 Quickstart Commands:${NC}"
        echo -e "  ${CYAN}rudra vault status${NC}      - Encrypted Secret Safe & Digital Locker"
        echo -e "  ${CYAN}rudra web start${NC}         - Launch modern web dashboard (localhost:7070)"
        echo -e "  ${CYAN}rudra self-update${NC}       - Update Rudra to latest GitHub version"
        echo -e "  ${CYAN}rudra plugin browse${NC}     - Browse & install official plugins"
        echo -e "  ${CYAN}rudra driver doctor${NC}     - Diagnose & auto-repair hardware drivers"
        echo -e "  ${CYAN}rudra system update${NC}     - Cross-platform system package updater"
    fi
    echo -e "${CYAN}─────────────────────────────────────────────────────────────${NC}\n"
else
    echo -e "${YELLOW}⚠ Rudra installed, but binary not found in current session PATH.${NC}"
    echo -e "Run: ${BOLD}export PATH=\"\$HOME/.local/bin:\$PATH\"${NC} or restart your shell.\n"
fi
