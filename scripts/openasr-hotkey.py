#!/usr/bin/env python3
import glob
import os
import select
import struct
import subprocess
import time

EV_KEY = 0x01
KEY_F2 = 60
KEY_F3 = 61
KEY_F8 = 66
KEY_DOWN = 1
EVENT_STRUCT = struct.Struct("llHHI")
TOGGLE_SCRIPT = "/home/steven/work/cli/OpenASR/scripts/toggle-recording.sh"
HOTKEY_CODE = KEY_F8
HOTKEY_NAME = "KEY_F8"
INCLUDE_NAMES = ("keyboard", "translated set 2", "receiver")
EXCLUDE_NAMES = (
    "consumer control",
    "system control",
    "virtual",
    "ydotool",
    "openasr",
    "mouse",
    "touchpad",
    "video bus",
    "power button",
    "lid switch",
    "hd-audio",
    "headphone",
    "hdmi/dp",
)


def log(message):
    print(f"[openasr-hotkey] {message}", flush=True)


def notify(title, body=""):
    subprocess.run(
        ["notify-send", "-i", "audio-input-microphone-symbolic", title, body],
        env=os.environ.copy(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def get_state(env):
    result = subprocess.run(
        [
            "gdbus", "call", "--session",
            "--dest", "org.speech2text.Service",
            "--object-path", "/org/speech2text/Service",
            "--method", "org.speech2text.Service.GetState",
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=3,
    )
    if result.returncode != 0:
        return f"<state-error: {result.stderr.strip()}>"
    return result.stdout.strip()


def open_devices():
    devices = {}
    for path in sorted(glob.glob("/dev/input/event*")):
        name = device_name(path)
        lowered = name.lower()
        if any(item in lowered for item in EXCLUDE_NAMES):
            continue
        if not any(item in lowered for item in INCLUDE_NAMES):
            continue
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            continue
        devices[fd] = (path, name)
    return devices


def device_name(path):
    event = os.path.basename(path)
    sysfs = f"/sys/class/input/{event}/device/name"
    try:
        with open(sysfs, "r", encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return event


def toggle():
    env = os.environ.copy()
    uid = os.getuid()
    runtime_dir = env.get("XDG_RUNTIME_DIR") or f"/run/user/{uid}"
    env["XDG_RUNTIME_DIR"] = runtime_dir
    env["DBUS_SESSION_BUS_ADDRESS"] = env.get(
        "DBUS_SESSION_BUS_ADDRESS",
        f"unix:path={runtime_dir}/bus",
    )
    before_state = get_state(env)
    result = subprocess.run(
        [TOGGLE_SCRIPT],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=8,
    )
    if result.returncode == 0:
        state = get_state(env)
        log(f"toggle succeeded; state {before_state} -> {state}")
        if "recording" in state:
            notify("OpenASR 正在录音", "按 F8 结束，按 Esc 取消")
        elif "transcribing" in state:
            notify("OpenASR 正在识别", "")
        else:
            notify("OpenASR 已停止", "")
    else:
        log(f"toggle failed rc={result.returncode} stderr={result.stderr.strip()}")


def main():
    devices = open_devices()
    log(f"watching {len(devices)} keyboard devices for {HOTKEY_NAME}")
    for _, (path, name) in devices.items():
        log(f"device: {path} | {name}")
    poller = select.poll()
    for fd in devices:
        poller.register(fd, select.POLLIN | select.POLLERR | select.POLLHUP)

    last_toggle = 0.0
    last_rescan = time.monotonic()

    while True:
        now = time.monotonic()
        if now - last_rescan > 5:
            known_paths = {path for path, _ in devices.values()}
            for path in sorted(glob.glob("/dev/input/event*")):
                if path in known_paths:
                    continue
                name = device_name(path)
                lowered = name.lower()
                if any(item in lowered for item in EXCLUDE_NAMES):
                    continue
                if not any(item in lowered for item in INCLUDE_NAMES):
                    continue
                try:
                    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                    devices[fd] = (path, name)
                    poller.register(fd, select.POLLIN | select.POLLERR | select.POLLHUP)
                    log(f"added input device {path} | {name}")
                except OSError:
                    pass
            last_rescan = now

        for fd, event_mask in poller.poll(500):
            if event_mask & (select.POLLERR | select.POLLHUP):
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
                data = os.read(fd, EVENT_STRUCT.size * 32)
            except BlockingIOError:
                continue
            except OSError:
                continue

            for offset in range(0, len(data) - EVENT_STRUCT.size + 1, EVENT_STRUCT.size):
                _, _, event_type, code, value = EVENT_STRUCT.unpack_from(data, offset)
                if event_type == EV_KEY and code == HOTKEY_CODE and value == KEY_DOWN:
                    now = time.monotonic()
                    if now - last_toggle >= 0.35:
                        last_toggle = now
                        log(f"{HOTKEY_NAME} pressed")
                        toggle()


if __name__ == "__main__":
    main()
