#!/usr/bin/env python3
import glob
import os
import select
import struct
import subprocess
import time

EV_KEY = 0x01
KEY_ESC = 1
KEY_DOWN = 1
EVENT_STRUCT = struct.Struct("llHHI")

ENV = os.environ.copy()
ENV.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
ENV.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={ENV['XDG_RUNTIME_DIR']}/bus")


def log(message):
    print(f"[openasr-esc-cancel] {message}", flush=True)


def device_name(path):
    event = os.path.basename(path)
    sysfs = f"/sys/class/input/{event}/device/name"
    try:
        with open(sysfs, "r", encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return event


def open_devices():
    devices = {}
    for path in sorted(glob.glob("/dev/input/event*")):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            devices[fd] = (path, device_name(path))
        except OSError:
            pass
    return devices


def gdbus(method):
    return subprocess.run(
        [
            "gdbus", "call", "--session",
            "--dest", "org.speech2text.Service",
            "--object-path", "/org/speech2text/Service",
            "--method", f"org.speech2text.Service.{method}",
        ],
        env=ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def cancel_if_active():
    state = gdbus("GetState").stdout.strip()
    if "recording" in state or "transcribing" in state:
        gdbus("CancelRecording")
        log(f"Escape pressed; cancelled {state}")


def main():
    devices = open_devices()
    poller = select.poll()
    for fd in devices:
        poller.register(fd, select.POLLIN | select.POLLERR | select.POLLHUP)
    log(f"watching {len(devices)} input devices for Escape")

    last = 0.0
    last_rescan = time.monotonic()
    while True:
        now = time.monotonic()
        if now - last_rescan > 5:
            known_paths = {path for path, _ in devices.values()}
            for path in sorted(glob.glob("/dev/input/event*")):
                if path in known_paths:
                    continue
                try:
                    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                    name = device_name(path)
                    devices[fd] = (path, name)
                    poller.register(fd, select.POLLIN | select.POLLERR | select.POLLHUP)
                    log(f"added input device {path} | {name}")
                except OSError:
                    pass
            last_rescan = now

        for fd, mask in poller.poll(500):
            if mask & (select.POLLERR | select.POLLHUP):
                item = devices.pop(fd, None)
                try:
                    poller.unregister(fd)
                    os.close(fd)
                except OSError:
                    pass
                if item:
                    path, name = item
                    log(f"removed input device {path} | {name}")
                continue
            try:
                data = os.read(fd, EVENT_STRUCT.size * 16)
            except OSError:
                continue
            for offset in range(0, len(data) - EVENT_STRUCT.size + 1, EVENT_STRUCT.size):
                _, _, event_type, code, value = EVENT_STRUCT.unpack_from(data, offset)
                if event_type == EV_KEY and code == KEY_ESC and value == KEY_DOWN:
                    now = time.monotonic()
                    if now - last > 0.35:
                        last = now
                        cancel_if_active()


if __name__ == "__main__":
    main()
