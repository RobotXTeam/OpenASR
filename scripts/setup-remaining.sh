#!/bin/bash
# ============================================================
#  Speech2Text - Complete Remaining Setup Steps
#  Run this script after the initial install to finish setup
# ============================================================

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

info() { echo -e "${BLUE}[INFO]${NC} $1"; }
success() { echo -e "${GREEN}[OK]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
error() { echo -e "${RED}[ERROR]${NC} $1"; }

echo ""
echo "============================================"
echo "  Speech2Text - Complete Remaining Setup"
echo "============================================"
echo ""

# ============================================================
#  Step 1: Install system packages (requires sudo)
# ============================================================

info "Step 1: Installing system packages..."

if command -v ydotool &>/dev/null && command -v wl-copy &>/dev/null; then
    success "ydotool and wl-clipboard already installed"
else
    echo ""
    echo "The following packages need to be installed:"
    echo "  - ydotool (text injection via uinput)"
    echo "  - wl-clipboard (Wayland clipboard)"
    echo ""
    echo "Run: sudo apt install ydotool wl-clipboard"
    echo ""

    read -p "Install now? (requires sudo password) [y/N] " -n 1 -r
    echo ""
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        sudo apt update -qq
        sudo apt install -y ydotool wl-clipboard
        success "System packages installed"
    else
        warn "Skipping system packages"
        warn "Text injection will use Clutter VirtualInputDevice fallback"
    fi
fi

# ============================================================
#  Step 2: Add user to input group
# ============================================================

echo ""
info "Step 2: Checking input group..."

if groups | grep -q input; then
    success "User already in 'input' group"
else
    echo ""
    echo "ydotool requires user to be in the 'input' group."
    echo "This is needed for text injection to work."
    echo ""
    echo "Run: sudo usermod -aG input \$USER"
    echo "Then: Log out and log back in"
    echo ""

    read -p "Add user to input group now? (requires sudo) [y/N] " -n 1 -r
    echo ""
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        sudo usermod -aG input "$USER"
        success "User added to 'input' group"
        warn "You MUST log out and log back in for this to take effect"
    else
        warn "Skipping input group setup"
    fi
fi

# ============================================================
#  Step 3: Start ydotoold service
# ============================================================

echo ""
info "Step 3: Starting ydotoold service..."

if command -v ydotoold &>/dev/null; then
    if systemctl is-active --quiet ydotoold.service 2>/dev/null; then
        success "system ydotoold service running"
        systemctl --user disable --now ydotoold.service 2>/dev/null || true
    else
        warn "system ydotoold service not running; skipping user ydotoold to avoid socket conflicts"
    fi
else
    warn "ydotoold not found, skipping"
fi

# ============================================================
#  Step 4: Download ASR model
# ============================================================

echo ""
info "Step 4: Checking ASR model..."

MODEL_DIR="$HOME/.cache/huggingface/hub"
if ls "$MODEL_DIR"/models--Systran--faster-whisper-* &>/dev/null 2>&1; then
    success "Faster-Whisper model found"
else
    echo ""
    echo "The Faster-Whisper 'small' model needs to be downloaded."
    echo "This requires internet connection and ~500MB disk space."
    echo ""

    read -p "Download model now? [y/N] " -n 1 -r
    echo ""
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        info "Downloading Faster-Whisper 'small' model..."
        info "This may take several minutes..."

        /usr/bin/python3.10 -c "
from faster_whisper import WhisperModel
print('Downloading model...')
model = WhisperModel('small', device='cpu', compute_type='int8')
print('Model downloaded successfully!')
del model
" 2>&1

        if [ $? -eq 0 ]; then
            success "Model downloaded"
        else
            error "Model download failed"
            error "Check network and try again"
        fi
    else
        warn "Skipping model download"
        warn "Voice input will not work until model is downloaded"
    fi
fi

# ============================================================
#  Step 5: Restart services
# ============================================================

echo ""
info "Step 5: Restarting services..."

systemctl --user restart speech2text.service 2>/dev/null || true
sleep 2

if systemctl --user is-active speech2text.service &>/dev/null; then
    success "Speech2Text service running"
else
    warn "Speech2Text service not running"
    warn "Check: systemctl --user status speech2text.service"
fi

# ============================================================
#  Step 6: Verify D-Bus
# ============================================================

echo ""
info "Step 6: Verifying D-Bus service..."

if timeout 5 gdbus call --session --dest org.speech2text.Service \
    --object-path /org/speech2text/Service \
    --method org.speech2text.Service.Ping 2>/dev/null | grep -q "true"; then
    success "D-Bus service responding"
else
    warn "D-Bus service not responding"
    warn "Check: journalctl --user -u speech2text.service -n 20"
fi

# ============================================================
#  Step 7: Check extension
# ============================================================

echo ""
info "Step 7: Checking GNOME Shell extension..."

EXTENSION_DIR="$HOME/.local/share/gnome-shell/extensions/speech2text@local"
if [ -d "$EXTENSION_DIR" ]; then
    success "Extension installed"
else
    error "Extension not found at $EXTENSION_DIR"
fi

# ============================================================
#  Summary
# ============================================================

echo ""
echo "============================================"
echo "  Setup Summary"
echo "============================================"
echo ""

# Check all components
CHECKS=()

# D-Bus service
if systemctl --user is-active speech2text.service &>/dev/null; then
    CHECKS+=("✅ D-Bus service: Running")
else
    CHECKS+=("❌ D-Bus service: Not running")
fi

# Extension
if [ -d "$HOME/.local/share/gnome-shell/extensions/speech2text@local" ]; then
    CHECKS+=("✅ GNOME extension: Installed")
else
    CHECKS+=("❌ GNOME extension: Not installed")
fi

# ydotool
if command -v ydotool &>/dev/null; then
    CHECKS+=("✅ ydotool: Installed")
else
    CHECKS+=("⚠️  ydotool: Not installed (uses Clutter fallback)")
fi

# wl-clipboard
if command -v wl-copy &>/dev/null; then
    CHECKS+=("✅ wl-clipboard: Installed")
else
    CHECKS+=("⚠️  wl-clipboard: Not installed (uses Clutter fallback)")
fi

# Model
if ls "$HOME/.cache/huggingface/hub"/models--Systran--faster-whisper-* &>/dev/null 2>&1; then
    CHECKS+=("✅ ASR Model: Downloaded")
else
    CHECKS+=("❌ ASR Model: Not downloaded")
fi

# Input group
if groups | grep -q input; then
    CHECKS+=("✅ Input group: User in group")
else
    CHECKS+=("⚠️  Input group: User not in group")
fi

for check in "${CHECKS[@]}"; do
    echo "$check"
done

echo ""
echo "============================================"
echo "  Next Steps"
echo "============================================"
echo ""

NEEDS_RELOGIN=false

if ! groups | grep -q input; then
    echo "1. Add user to input group and re-login:"
    echo "   sudo usermod -aG input \$USER"
    echo "   # Then log out and log back in"
    echo ""
    NEEDS_RELOGIN=true
fi

if ! ls "$HOME/.cache/huggingface/hub"/models--Systran--faster-whisper-* &>/dev/null 2>&1; then
    echo "2. Download ASR model (when network available):"
    echo "   /usr/bin/python3.10 -c \"from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')\""
    echo ""
fi

if [ "$NEEDS_RELOGIN" = true ]; then
    echo "3. After re-login, restart GNOME Shell to load extension:"
    echo "   # On Wayland: Log out and log back in"
    echo "   # On X11: Press Alt+F2, type 'r', press Enter"
    echo ""
fi

echo "4. Test voice input:"
echo "   - Press F2 to start recording"
echo "   - Speak into microphone"
echo "   - Press F2 to stop recording"
echo "   - Wait for transcription"
echo "   - Text will be inserted into focused app"
echo ""

echo "============================================"
echo "  Useful Commands"
echo "============================================"
echo ""
echo "Check service:     systemctl --user status speech2text.service"
echo "View logs:         journalctl --user -u speech2text.service -f"
echo "Service logs:      cat ~/.local/share/speech2text/logs/service.log"
echo "Restart service:   systemctl --user restart speech2text.service"
echo "Test D-Bus:        gdbus call --session --dest org.speech2text.Service --object-path /org/speech2text/Service --method org.speech2text.Service.Ping"
echo ""
