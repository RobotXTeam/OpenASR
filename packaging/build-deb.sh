#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${OPENASR_VERSION:-0.1.0}"
ARCH="${OPENASR_ARCH:-amd64}"
PKG_NAME="openasr"
BUILD_ROOT="$PROJECT_ROOT/dist/deb-build"
PKG_ROOT="$BUILD_ROOT/${PKG_NAME}_${VERSION}_${ARCH}"
OUT_DEB="$PROJECT_ROOT/dist/${PKG_NAME}_${VERSION}_${ARCH}.deb"

rm -rf "$PKG_ROOT"
mkdir -p \
  "$PKG_ROOT/DEBIAN" \
  "$PKG_ROOT/opt/openasr" \
  "$PKG_ROOT/usr/bin" \
  "$PKG_ROOT/usr/lib/systemd/user"

rsync -a --delete \
  --exclude '.git/' \
  --exclude 'dist/' \
  --exclude 'build/' \
  --exclude '__pycache__/' \
  --exclude '*.pyc' \
  --exclude 'artifacts/debug-logs/' \
  --exclude 'artifacts/debug-screenshots/' \
  "$PROJECT_ROOT/" "$PKG_ROOT/opt/openasr/"

install -m 0755 "$PROJECT_ROOT/packaging/openasr-install-user" "$PKG_ROOT/usr/bin/openasr-install-user"
install -m 0755 "$PROJECT_ROOT/packaging/openasr-uninstall-user" "$PKG_ROOT/usr/bin/openasr-uninstall-user"

cat > "$PKG_ROOT/usr/lib/systemd/user/speech2text.service" <<'EOF'
[Unit]
Description=OpenASR Speech2Text D-Bus Service
After=graphical-session.target pipewire.service pulseaudio.service
PartOf=graphical-session.target

[Service]
Type=simple
BusName=org.speech2text.Service
ExecStart=/usr/bin/python3.10 /opt/openasr/dbus-service/service.py
Restart=on-failure
RestartSec=5
Environment=PYTHONPATH=/opt/openasr/dbus-service
Environment=HOME=%h
StandardOutput=journal
StandardError=journal
SyslogIdentifier=speech2text
MemoryMax=2G
CPUQuota=80%

[Install]
WantedBy=graphical-session.target
EOF

cat > "$PKG_ROOT/usr/lib/systemd/user/openasr-hotkey.service" <<'EOF'
[Unit]
Description=OpenASR F8 hotkey listener
After=graphical-session.target speech2text.service
PartOf=graphical-session.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 /opt/openasr/scripts/openasr-hotkey.py
Restart=on-failure
RestartSec=2
Environment=PYTHONUNBUFFERED=1
Environment=HOME=%h

[Install]
WantedBy=graphical-session.target
EOF

cat > "$PKG_ROOT/usr/lib/systemd/user/openasr-esc-cancel.service" <<'EOF'
[Unit]
Description=OpenASR Escape cancel listener
After=graphical-session.target speech2text.service
PartOf=graphical-session.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 /opt/openasr/scripts/openasr-esc-cancel.py
Restart=on-failure
RestartSec=2
Environment=PYTHONUNBUFFERED=1
Environment=HOME=%h

[Install]
WantedBy=graphical-session.target
EOF

cat > "$PKG_ROOT/usr/lib/systemd/user/openasr-osd.service" <<'EOF'
[Unit]
Description=OpenASR Qt black and white OSD
After=graphical-session.target speech2text.service
PartOf=graphical-session.target

[Service]
Type=simple
ExecStart=/usr/bin/python3 /opt/openasr/scripts/openasr-qt-osd.py
Restart=on-failure
RestartSec=2
Environment=PYTHONUNBUFFERED=1
Environment=HOME=%h
Environment=QT_QPA_PLATFORM=xcb
Environment=DISPLAY=:0

[Install]
WantedBy=graphical-session.target
EOF

cat > "$PKG_ROOT/DEBIAN/control" <<EOF
Package: $PKG_NAME
Version: $VERSION
Section: utils
Priority: optional
Architecture: $ARCH
Maintainer: Steven <steven@localhost>
Depends: python3, python3-dbus, python3-gi, python3-pyqt5, gir1.2-gstreamer-1.0, gstreamer1.0-plugins-base, gstreamer1.0-pulseaudio, ydotool, wl-clipboard
Description: System-level offline voice input service
 OpenASR provides an F8 desktop hotkey, D-Bus ASR service, Qt OSD,
 Esc cancellation, and text insertion for local Linux desktop voice input.
EOF

cat > "$PKG_ROOT/DEBIAN/postinst" <<'EOF'
#!/usr/bin/env bash
set -e
echo "OpenASR installed. Run 'openasr-install-user' as the desktop user to enable user services."
EOF

cat > "$PKG_ROOT/DEBIAN/prerm" <<'EOF'
#!/usr/bin/env bash
set -e
echo "If OpenASR user services are enabled, run 'openasr-uninstall-user' as the desktop user before removing the package."
EOF

chmod 0755 "$PKG_ROOT/DEBIAN/postinst" "$PKG_ROOT/DEBIAN/prerm"
find "$PKG_ROOT/opt/openasr/scripts" -type f -name '*.py' -exec chmod 0755 {} +
chmod 0755 "$PKG_ROOT/opt/openasr/scripts/"*.sh

mkdir -p "$PROJECT_ROOT/dist"
fakeroot dpkg-deb --build "$PKG_ROOT" "$OUT_DEB"
echo "$OUT_DEB"

