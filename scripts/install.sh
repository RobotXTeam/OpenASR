#!/bin/bash
# ============================================================
#  Speech2Text for GNOME - Installation Script
#  Ubuntu 22.04/24.04, GNOME Shell 42+, Wayland
# ============================================================

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
EXTENSION_UUID="speech2text@local"
EXTENSION_DIR="$HOME/.local/share/gnome-shell/extensions/$EXTENSION_UUID"
SERVICE_DIR="$HOME/.local/share/speech2text"
DBUS_SERVICE_DIR="$HOME/.local/share/dbus-1/services"
SYSTEMD_DIR="$HOME/.config/systemd/user"
SCHEMA_DIR="$EXTENSION_DIR/schemas"
PYTHON="/usr/bin/python3.10"

# ---- Helper functions ----

info() { echo -e "${BLUE}[INFO]${NC} $1"; }
success() { echo -e "${GREEN}[OK]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
error() { echo -e "${RED}[ERROR]${NC} $1"; }

check_command() {
    if command -v "$1" &>/dev/null; then
        success "$1 found: $(command -v "$1")"
        return 0
    else
        warn "$1 not found"
        return 1
    fi
}

# ============================================================
#  Phase 1: System Detection
# ============================================================

echo ""
echo "============================================"
echo "  Speech2Text for GNOME - Installer"
echo "============================================"
echo ""

info "Detecting system environment..."

# Ubuntu version
if [ -f /etc/os-release ]; then
    . /etc/os-release
    info "OS: $PRETTY_NAME"
    UBUNTU_VERSION="$VERSION_ID"
else
    error "Cannot detect OS. This script requires Ubuntu."
    exit 1
fi

# GNOME Shell version
GNOME_VERSION=$(gnome-shell --version 2>/dev/null | grep -oP '\d+' | head -1)
info "GNOME Shell: $(gnome-shell --version 2>/dev/null || echo 'not found')"

# Display server
info "Display: ${XDG_SESSION_TYPE:-unknown}"

# NVIDIA GPU
if command -v nvidia-smi &>/dev/null; then
    GPU_INFO=$(nvidia-smi --query-gpu=name,driver_version --format=csv,noheader 2>/dev/null || echo "driver error")
    info "NVIDIA GPU: $GPU_INFO"
    HAS_NVIDIA=true
else
    info "No NVIDIA GPU detected (CPU-only mode)"
    HAS_NVIDIA=false
fi

# CUDA
if command -v nvcc &>/dev/null; then
    info "CUDA: $(nvcc --version 2>/dev/null | tail -1)"
else
    info "CUDA: not installed"
fi

# Python
info "Python 3.10: $($PYTHON --version 2>/dev/null || echo 'NOT FOUND')"
info "Default python3: $(python3 --version 2>/dev/null)"

echo ""

# ============================================================
#  Phase 2: Install System Dependencies
# ============================================================

info "Installing system dependencies..."

# Check if we need sudo
if [ "$EUID" -eq 0 ]; then
    SUDO=""
else
    SUDO="sudo"
fi

# Update package list
$SUDO apt-get update -qq 2>/dev/null || true

# Core dependencies
PACKAGES=(
    python3.10
    python3-gi
    python3-gi-cairo
    python3-dbus
    gir1.2-glib-2.0
    gir1.2-gstreamer-1.0
    gir1.2-gst-audio-1.0
    gjs
    libglib2.0-dev
    wl-clipboard
    ydotool
    libportaudio2
    python3-numpy
    python3-pil
    notify-osd
    gir1.2-notify-0.7
)

info "Installing: ${PACKAGES[*]}"
$SUDO apt-get install -y -qq "${PACKAGES[@]}" 2>&1 | tail -5

success "System dependencies installed"

# ============================================================
#  Phase 3: Install Python Dependencies
# ============================================================

info "Installing Python dependencies..."

# Install faster-whisper via pip for system Python 3.10
# We need to use pip3.10 or install via --target
$PYTHON -m pip install --user --upgrade pip 2>/dev/null || true

# Install required packages for Python 3.10
PACKAGES_PIP=(
    faster-whisper
    numpy
    sounddevice
)

info "Installing Python packages: ${PACKAGES_PIP[*]}"
$PYTHON -m pip install --user "${PACKAGES_PIP[@]}" 2>&1 | tail -10

success "Python dependencies installed"

# ============================================================
#  Phase 4: Download Default Model
# ============================================================

MODEL_DIR="$SERVICE_DIR/models"
mkdir -p "$MODEL_DIR"

info "Pre-downloading Faster-Whisper 'small' model..."
info "(This may take a few minutes on first install)"

# Create a small Python script to download the model
$PYTHON -c "
import sys
sys.path.insert(0, '$PROJECT_DIR/dbus-service')
try:
    from providers.faster_whisper_provider import FasterWhisperProvider
    p = FasterWhisperProvider()
    print('Downloading model...')
    if p.initialize(model_name='small'):
        print('Model downloaded successfully!')
    else:
        print('Model download will happen on first use')
except Exception as e:
    print(f'Model pre-download skipped: {e}')
" 2>&1 || warn "Model pre-download failed, will download on first use"

success "Default model ready"

# ============================================================
#  Phase 5: Install GNOME Shell Extension
# ============================================================

info "Installing GNOME Shell extension..."

# Remove old installation
if [ -d "$EXTENSION_DIR" ]; then
    rm -rf "$EXTENSION_DIR"
fi

# Copy extension files
mkdir -p "$EXTENSION_DIR"
cp "$PROJECT_DIR/gnome-extension/metadata.json" "$EXTENSION_DIR/"
cp "$PROJECT_DIR/gnome-extension/extension.js" "$EXTENSION_DIR/"
cp "$PROJECT_DIR/gnome-extension/stylesheet.css" "$EXTENSION_DIR/"
cp "$PROJECT_DIR/gnome-extension/prefs.js" "$EXTENSION_DIR/"

# Copy and compile GSettings schema
mkdir -p "$SCHEMA_DIR"
cp "$PROJECT_DIR/gnome-extension/schemas/org.gnome.shell.extensions.speech2text.gschema.xml" "$SCHEMA_DIR/"
glib-compile-schemas "$SCHEMA_DIR" 2>/dev/null || warn "Schema compilation failed"

# Copy icons directory if it exists
if [ -d "$PROJECT_DIR/gnome-extension/icons" ]; then
    cp -r "$PROJECT_DIR/gnome-extension/icons" "$EXTENSION_DIR/"
fi

success "Extension installed to $EXTENSION_DIR"

# ============================================================
#  Phase 6: Install D-Bus Service
# ============================================================

info "Installing D-Bus service..."

mkdir -p "$DBUS_SERVICE_DIR"
cp "$PROJECT_DIR/dbus-interfaces/org.speech2text.service" "$DBUS_SERVICE_DIR/"

# Update the Exec path in the service file
sed -i "s|Exec=.*|Exec=$PYTHON $PROJECT_DIR/dbus-service/service.py|" "$DBUS_SERVICE_DIR/org.speech2text.service"

success "D-Bus service installed"

# ============================================================
#  Phase 7: Install Systemd User Service
# ============================================================

info "Installing systemd user service..."

mkdir -p "$SYSTEMD_DIR"
cp "$PROJECT_DIR/systemd/speech2text.service" "$SYSTEMD_DIR/"

# Update paths in the service file
sed -i "s|ExecStart=.*|ExecStart=$PYTHON $PROJECT_DIR/dbus-service/service.py|" "$SYSTEMD_DIR/speech2text.service"
sed -i "s|Environment=PYTHONPATH=.*|Environment=PYTHONPATH=$PROJECT_DIR/dbus-service|" "$SYSTEMD_DIR/speech2text.service"
sed -i "s|Environment=HOME=.*|Environment=HOME=$HOME|" "$SYSTEMD_DIR/speech2text.service"
sed -i "s|MemoryMax=.*|MemoryMax=2G|" "$SYSTEMD_DIR/speech2text.service"
sed -i "s|Type=.*|Type=simple|" "$SYSTEMD_DIR/speech2text.service"

# Reload systemd
systemctl --user daemon-reload 2>/dev/null || true

# Enable and start
systemctl --user enable speech2text.service 2>/dev/null || warn "Could not enable service"
systemctl --user start speech2text.service 2>/dev/null || warn "Could not start service"

success "Systemd service installed"

# ============================================================
#  Phase 8: Configure ydotool
# ============================================================

info "Configuring ydotool for text injection..."

# Check if user is in input group
if groups | grep -q input; then
    success "User already in 'input' group"
else
    warn "Adding user to 'input' group for ydotool..."
    $SUDO usermod -aG input "$USER"
    warn "You need to LOG OUT and LOG BACK IN for this to take effect"
    warn "Text injection via ydotool will not work until then"
fi

if systemctl is-active --quiet ydotoold.service 2>/dev/null; then
    info "System ydotoold.service is already running; not creating a conflicting user service"
    systemctl --user disable --now ydotoold.service 2>/dev/null || true
else
    warn "No system ydotoold.service detected. Skipping user ydotoold to avoid socket conflicts."
    warn "Text injection still uses GNOME Clutter/clipboard paths."
fi

success "ydotool configured"

# ============================================================
#  Phase 9: Enable Extension
# ============================================================

info "Enabling GNOME Shell extension..."

# Add to enabled extensions
CURRENT_EXT=$(gsettings get org.gnome.shell enabled-extensions 2>/dev/null || echo "[]")
if echo "$CURRENT_EXT" | grep -q "$EXTENSION_UUID"; then
    success "Extension already enabled"
else
    # Add extension to the list
    NEW_EXT=$(echo "$CURRENT_EXT" | sed "s/\]/, '$EXTENSION_UUID']/")
    gsettings set org.gnome.shell enabled-extensions "$NEW_EXT" 2>/dev/null || \
        warn "Could not auto-enable extension. Enable it manually via GNOME Extensions app."
    success "Extension enabled"
fi

chmod +x "$PROJECT_DIR/scripts/toggle-recording.sh" "$PROJECT_DIR/scripts/openasr-hotkey.py" 2>/dev/null || true

info "Installing OpenASR F2 hotkey service..."
cp "$PROJECT_DIR/systemd/openasr-hotkey.service" "$SYSTEMD_DIR/"
systemctl --user daemon-reload 2>/dev/null || true
systemctl --user enable openasr-hotkey.service 2>/dev/null || warn "Could not enable hotkey service"
systemctl --user restart openasr-hotkey.service 2>/dev/null || warn "Could not start hotkey service"
success "OpenASR F2 hotkey service installed"

# ============================================================
#  Phase 10: Verify Installation
# ============================================================

echo ""
echo "============================================"
echo "  Installation Verification"
echo "============================================"
echo ""

# Check extension files
info "Checking extension files..."
for f in metadata.json extension.js stylesheet.css prefs.js; do
    if [ -f "$EXTENSION_DIR/$f" ]; then
        success "  $f"
    else
        error "  $f MISSING"
    fi
done

# Check schema
if [ -f "$SCHEMA_DIR/gschemas.compiled" ]; then
    success "GSettings schema compiled"
else
    warn "GSettings schema not compiled"
fi

# Check D-Bus service
if [ -f "$DBUS_SERVICE_DIR/org.speech2text.service" ]; then
    success "D-Bus service file installed"
else
    error "D-Bus service file missing"
fi

# Check systemd service
if systemctl --user is-enabled speech2text.service &>/dev/null; then
    success "Systemd service enabled"
else
    warn "Systemd service not enabled"
fi

# Check service status
info "Checking service status..."
if systemctl --user is-active speech2text.service &>/dev/null; then
    success "Speech2Text service is running"
else
    warn "Speech2Text service is not running"
    info "Starting service..."
    systemctl --user start speech2text.service 2>&1 || true
fi

# Check D-Bus
info "Checking D-Bus registration..."
sleep 2
if gdbus call --session --dest org.speech2text.Service \
    --object-path /org/speech2text/Service \
    --method org.speech2text.Service.Ping 2>/dev/null | grep -q "true"; then
    success "D-Bus service is responding"
else
    warn "D-Bus service not responding yet (may need GNOME Shell restart)"
fi

echo ""
echo "============================================"
echo "  Installation Complete!"
echo "============================================"
echo ""
echo "Next steps:"
echo "  1. If you were added to the 'input' group, LOG OUT and LOG BACK IN"
echo "  2. Press Alt+F2, type 'r', press Enter to restart GNOME Shell (X11)"
echo "     Or log out and log back in (Wayland)"
echo "  3. Press F2 to start voice input!"
echo ""
echo "Commands:"
echo "  Check service:  systemctl --user status speech2text.service"
echo "  View logs:      journalctl --user -u speech2text.service -f"
echo "  Service logs:   cat ~/.local/share/speech2text/logs/service.log"
echo "  Restart service: systemctl --user restart speech2text.service"
echo ""
echo "Configuration:"
echo "  Extension: $EXTENSION_DIR"
echo "  Service:   $PROJECT_DIR/dbus-service/"
echo "  Models:    $MODEL_DIR"
echo "  Logs:      $SERVICE_DIR/logs/"
echo ""
