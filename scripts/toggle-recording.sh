#!/bin/bash
set -euo pipefail

SERVICE="speech2text.service"
DEST="org.speech2text.Service"
OBJECT="/org/speech2text/Service"
METHOD="org.speech2text.Service.ToggleRecording"

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"

systemctl --user start "$SERVICE" >/dev/null 2>&1 || true

for _ in 1 2 3 4 5; do
    if gdbus call --session --dest "$DEST" --object-path "$OBJECT" --method "$METHOD" >/dev/null 2>&1; then
        exit 0
    fi
    sleep 0.2
done

gdbus call --session --dest "$DEST" --object-path "$OBJECT" --method "$METHOD" >/dev/null
