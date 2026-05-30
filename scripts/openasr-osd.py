#!/usr/bin/env python3
import math
import glob
import os

os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
os.environ.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={os.environ['XDG_RUNTIME_DIR']}/bus")
os.environ.setdefault("GDK_BACKEND", "x11")
os.environ.setdefault("DISPLAY", ":0")
if "XAUTHORITY" not in os.environ:
    auth_files = sorted(glob.glob(f"{os.environ['XDG_RUNTIME_DIR']}/.mutter-Xwaylandauth.*"))
    if auth_files:
        os.environ["XAUTHORITY"] = auth_files[-1]

import dbus
import dbus.mainloop.glib
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk

BUS = "org.speech2text.Service"
PATH = "/org/speech2text/Service"
IFACE = "org.speech2text.Service"


class OpenASROSD(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_app_paintable(True)
        self.set_accept_focus(False)
        self.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
        self.set_default_size(190, 72)
        self.set_size_request(190, 72)

        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)

        self.level = 0.0
        self.title = "正在录音"
        self.subtitle = "F8 结束 / Esc 取消"
        self.state = "idle"
        self.hide_timer = None
        self.level_timer = None

        self.area = Gtk.DrawingArea()
        self.area.connect("draw", self.on_draw)
        self.add(self.area)

        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        self.bus = dbus.SessionBus()
        self.proxy = self.bus.get_object(BUS, PATH)
        self.service = dbus.Interface(self.proxy, IFACE)
        self.bus.add_signal_receiver(self.on_state, signal_name="StateChanged", dbus_interface=IFACE)
        self.bus.add_signal_receiver(self.on_result, signal_name="TranscriptionResult", dbus_interface=IFACE)
        self.bus.add_signal_receiver(self.on_error, signal_name="Error", dbus_interface=IFACE)

    def place(self):
        screen = Gdk.Screen.get_default()
        monitor = screen.get_primary_monitor()
        geometry = screen.get_monitor_geometry(monitor)
        w, h = self.get_size()
        self.move(geometry.x + (geometry.width - w) // 2, geometry.y + int(geometry.height * 0.72))

    def show_osd(self):
        self.place()
        self.show_all()
        self.queue_draw()

    def schedule_hide(self, ms=2200):
        if self.hide_timer:
            GLib.source_remove(self.hide_timer)
        self.hide_timer = GLib.timeout_add(ms, self.hide_now)

    def hide_now(self):
        self.hide()
        self.hide_timer = None
        return GLib.SOURCE_REMOVE

    def on_state(self, old, new):
        self.state = str(new)
        if self.state == "recording":
            self.title = "正在录音"
            self.subtitle = "F8 结束 / Esc 取消"
            self.start_level_poll()
            self.show_osd()
        elif self.state == "transcribing":
            self.stop_level_poll()
            self.level = 1.0
            self.title = "正在识别"
            self.subtitle = "请稍候"
            self.show_osd()
        elif self.state == "idle":
            self.stop_level_poll()

    def on_result(self, text, language, duration, processing_time):
        self.level = 1.0
        self.title = "识别完成"
        self.subtitle = str(text)[:32]
        self.show_osd()
        self.schedule_hide()

    def on_error(self, code, message):
        self.level = 0.0
        self.title = "识别错误"
        self.subtitle = str(message)[:32]
        self.show_osd()
        self.schedule_hide(3000)

    def start_level_poll(self):
        self.stop_level_poll()
        self.level_timer = GLib.timeout_add(80, self.poll_level)

    def stop_level_poll(self):
        if self.level_timer:
            GLib.source_remove(self.level_timer)
            self.level_timer = None

    def poll_level(self):
        try:
            self.level = max(0.0, min(1.0, float(self.service.GetAudioLevel())))
        except Exception:
            self.level = 0.0
        self.queue_draw()
        return GLib.SOURCE_CONTINUE

    def on_draw(self, widget, cr):
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()
        self.round_rect(cr, 0.5, 0.5, width - 1, height - 1, min(height / 2, 36))
        cr.set_source_rgba(0, 0, 0, 0.9)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.45)
        cr.set_line_width(1)
        cr.stroke()

        self.draw_mic(cr, 36, 35, self.level)
        self.draw_text(cr, 68, 29, self.title, 13, 1.0)
        self.draw_text(cr, 68, 47, self.subtitle, 9, 0.72)
        self.draw_level(cr, 68, 55, 94, self.level)
        return False

    def draw_text(self, cr, x, y, text, size, alpha):
        cr.select_font_face("Sans", 0, 0)
        cr.set_font_size(size)
        cr.set_source_rgba(1, 1, 1, alpha)
        cr.move_to(x, y)
        cr.show_text(text)

    def draw_level(self, cr, x, y, width, level):
        cr.set_source_rgba(1, 1, 1, 0.22)
        self.round_rect(cr, x, y, width, 5, 3)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 1)
        self.round_rect(cr, x, y, max(3, width * level), 5, 3)
        cr.fill()

    def draw_mic(self, cr, cx, cy, level):
        icon_w, icon_h = 22, 34
        x = cx - icon_w / 2
        y = cy - icon_h / 2
        cr.set_line_width(2)
        cr.set_source_rgba(1, 1, 1, 0.18)
        self.mic_path(cr, cx, cy)
        cr.stroke_preserve()
        cr.set_source_rgba(1, 1, 1, 0.08)
        cr.fill()

        cr.save()
        fill_h = icon_h * level
        cr.rectangle(x - 4, y + icon_h - fill_h, icon_w + 8, fill_h)
        cr.clip()
        self.mic_path(cr, cx, cy)
        cr.set_source_rgba(1, 1, 1, 1)
        cr.fill_preserve()
        cr.set_line_width(2)
        cr.stroke()
        cr.restore()

    def mic_path(self, cr, cx, cy):
        cr.new_path()
        cr.arc(cx, cy - 7, 7, math.pi, 0)
        cr.line_to(cx + 7, cy + 6)
        cr.arc(cx, cy + 6, 7, 0, math.pi)
        cr.close_path()
        cr.move_to(cx - 13, cy + 1)
        cr.curve_to(cx - 13, cy + 17, cx + 13, cy + 17, cx + 13, cy + 1)
        cr.move_to(cx, cy + 18)
        cr.line_to(cx, cy + 26)
        cr.move_to(cx - 9, cy + 26)
        cr.line_to(cx + 9, cy + 26)

    def round_rect(self, cr, x, y, w, h, r):
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()


if __name__ == "__main__":
    win = OpenASROSD()
    Gtk.main()
