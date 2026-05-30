#!/bin/bash
# Quick test for Speech2Text service

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"

echo "Testing Speech2Text D-Bus service..."

# Test ping
echo -n "Ping: "
timeout 5 gdbus call --session --dest org.speech2text.Service \
  --object-path /org/speech2text/Service \
  --method org.speech2text.Service.Ping 2>&1

# Test state
echo -n "State: "
timeout 5 gdbus call --session --dest org.speech2text.Service \
  --object-path /org/speech2text/Service \
  --method org.speech2text.Service.GetState 2>&1

# Test providers
echo -n "Providers: "
timeout 5 gdbus call --session --dest org.speech2text.Service \
  --object-path /org/speech2text/Service \
  --method org.speech2text.Service.ListProviders 2>&1

# Test provider
echo -n "Current Provider: "
timeout 5 gdbus call --session --dest org.speech2text.Service \
  --object-path /org/speech2text/Service \
  --method org.speech2text.Service.GetProvider 2>&1

# Test version
echo -n "Version: "
timeout 5 gdbus call --session --dest org.speech2text.Service \
  --object-path /org/speech2text/Service \
  --method org.speech2text.Service.GetVersion 2>&1

echo ""
echo "Test complete!"
