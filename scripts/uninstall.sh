#!/bin/bash
# ============================================================
#  Speech2Text for GNOME - Uninstall Script
# ============================================================

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

info() { echo -e "${GREEN}[INFO]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }

EXTENSION_UUID="speech2text@local"
EXTENSION_DIR="$HOME/.local/share/gnome-shell/extensions/$EXTENSION_UUID"
DBUS_SERVICE_DIR="$HOME/.local/share/dbus-1/services"
SYSTEMD_DIR="$HOME/.config/systemd/user"

echo ""
echo "============================================"
echo "  Speech2Text for GNOME - Uninstaller"
echo "============================================"
echo ""

# Stop and disable services
info "Stopping services..."
systemctl --user stop speech2text.service 2>/dev/null || true
systemctl --user disable speech2text.service 2>/dev/null || true
systemctl --user stop ydotoold.service 2>/dev/null || true
systemctl --user disable ydotoold.service 2>/dev/null || true

# Remove systemd service files
info "Removing systemd services..."
rm -f "$SYSTEMD_DIR/speech2text.service"
rm -f "$SYSTEMD_DIR/ydotoold.service"
systemctl --user daemon-reload 2>/dev/null || true

# Remove D-Bus service
info "Removing D-Bus service..."
rm -f "$DBUS_SERVICE_DIR/org.speech2text.service"

# Remove extension
info "Removing GNOME Shell extension..."
rm -rf "$EXTENSION_DIR"

# Disable extension in gsettings
info "Disabling extension in GNOME settings..."
CURRENT_EXT=$(gsettings get org.gnome.shell enabled-extensions 2>/dev/null || echo "[]")
NEW_EXT=$(echo "$CURRENT_EXT" | sed "s/, '$EXTENSION_UUID'//g" | sed "s/'$EXTENSION_UUID', //g" | sed "s/'$EXTENSION_UUID'//g")
gsettings set org.gnome.shell enabled-extensions "$NEW_EXT" 2>/dev/null || true

# Ask about model data
echo ""
read -p "Remove downloaded models and logs? (~/.local/share/speech2text/) [y/N] " -n 1 -r
echo ""
if [[ $REPLY =~ ^[Yy]$ ]]; then
    info "Removing model data and logs..."
    rm -rf "$HOME/.local/share/speech2text"
    success "Model data removed"
else
    info "Keeping model data at ~/.local/share/speech2text/"
fi

echo ""
echo "============================================"
echo "  Uninstall Complete"
echo "============================================"
echo ""
echo "Note: You may want to remove yourself from the 'input' group:"
echo "  sudo gpasswd -d \$USER input"
echo ""
echo "Note: ydotool and wl-clipboard packages were not removed."
echo "  To remove: sudo apt remove ydotool wl-clipboard"
echo ""
