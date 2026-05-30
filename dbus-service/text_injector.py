"""Text injection for Wayland/X11 focused applications."""

import fcntl
import logging
import os
import struct
import subprocess
import time

logger = logging.getLogger(__name__)

EV_SYN = 0x00
EV_KEY = 0x01
SYN_REPORT = 0
KEY_LEFTCTRL = 29
KEY_RIGHTCTRL = 97
KEY_LEFTSHIFT = 42
KEY_V = 47
BUS_USB = 0x03

UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502

INPUT_EVENT = struct.Struct("llHHi")
UINPUT_USER_DEV = struct.Struct("80sHHHHI" + "i" * 256)


class TextInjector:
    def __init__(self):
        self._fd = None

    def inject(self, text: str) -> bool:
        if not text:
            return False
        saved_clipboard = self._save_clipboard()
        if not self._copy_to_clipboard(text):
            return False
        time.sleep(0.12)
        ok = self._send_ctrl_v()
        time.sleep(1.2)
        self._restore_clipboard(saved_clipboard)
        return ok

    def _save_clipboard(self):
        env = self._clipboard_env()
        try:
            types = subprocess.run(
                ["wl-paste", "--list-types"],
                env=env,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            ).stdout.decode("utf-8", "replace").splitlines()
        except Exception:
            return None

        for mime in ("image/png", "text/html", "text/plain;charset=utf-8", "text/plain"):
            if mime not in types:
                continue
            try:
                data = subprocess.run(
                    ["wl-paste", "--type", mime],
                    env=env,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                ).stdout
                return mime, data
            except Exception:
                continue
        return None

    def _restore_clipboard(self, saved_clipboard):
        if not saved_clipboard:
            return
        mime, data = saved_clipboard
        try:
            subprocess.run(
                ["wl-copy", "--type", mime],
                input=data,
                env=self._clipboard_env(),
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            logger.info("Restored previous clipboard content")
        except Exception as exc:
            logger.warning("Failed to restore previous clipboard: %s", exc)

    def _clipboard_env(self):
        env = os.environ.copy()
        runtime_dir = env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
        env["XDG_RUNTIME_DIR"] = runtime_dir
        env["DBUS_SESSION_BUS_ADDRESS"] = env.get(
            "DBUS_SESSION_BUS_ADDRESS",
            f"unix:path={runtime_dir}/bus",
        )
        env["WAYLAND_DISPLAY"] = env.get("WAYLAND_DISPLAY", "wayland-0")
        return env

    def _copy_to_clipboard(self, text: str) -> bool:
        try:
            subprocess.run(
                ["wl-copy"],
                input=text.encode("utf-8"),
                env=self._clipboard_env(),
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            logger.info("Copied transcription to clipboard")
            return True
        except Exception as exc:
            logger.error("Failed to copy transcription to clipboard: %s", exc)
            return False

    def _ensure_device(self):
        if self._fd is not None:
            return

        fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        fcntl.ioctl(fd, UI_SET_EVBIT, EV_SYN)
        fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
        fcntl.ioctl(fd, UI_SET_KEYBIT, KEY_LEFTCTRL)
        fcntl.ioctl(fd, UI_SET_KEYBIT, KEY_RIGHTCTRL)
        fcntl.ioctl(fd, UI_SET_KEYBIT, KEY_LEFTSHIFT)
        fcntl.ioctl(fd, UI_SET_KEYBIT, KEY_V)

        dev = UINPUT_USER_DEV.pack(
            b"OpenASR virtual keyboard",
            BUS_USB,
            0x1209,
            0x0A5A,
            1,
            0,
            *([0] * 256),
        )
        os.write(fd, dev)
        fcntl.ioctl(fd, UI_DEV_CREATE)
        time.sleep(0.15)
        self._fd = fd

    def _emit(self, event_type: int, code: int, value: int):
        now = time.time()
        sec = int(now)
        usec = int((now - sec) * 1_000_000)
        os.write(self._fd, INPUT_EVENT.pack(sec, usec, event_type, code, value))

    def _sync(self):
        self._emit(EV_SYN, SYN_REPORT, 0)

    def _send_ctrl_v(self) -> bool:
        try:
            self._ensure_device()
            self._emit(EV_KEY, KEY_LEFTCTRL, 1)
            self._emit(EV_KEY, KEY_LEFTSHIFT, 1)
            self._sync()
            time.sleep(0.08)
            self._emit(EV_KEY, KEY_V, 1)
            self._sync()
            time.sleep(0.03)
            self._emit(EV_KEY, KEY_V, 0)
            self._sync()
            time.sleep(0.03)
            self._emit(EV_KEY, KEY_LEFTCTRL, 0)
            self._emit(EV_KEY, KEY_LEFTSHIFT, 0)
            self._sync()
            logger.info("Sent Ctrl+Shift+V via uinput")
            return True
        except Exception as exc:
            logger.error("Failed to send Ctrl+V via uinput: %s", exc)
            return False

    def cleanup(self):
        if self._fd is not None:
            try:
                fcntl.ioctl(self._fd, UI_DEV_DESTROY)
                os.close(self._fd)
            except Exception:
                pass
            self._fd = None
