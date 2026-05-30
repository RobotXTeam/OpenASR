#!/usr/bin/env python3
import glob
import os
import sys

os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
os.environ.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={os.environ['XDG_RUNTIME_DIR']}/bus")
os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
os.environ.setdefault("DISPLAY", ":0")
if "XAUTHORITY" not in os.environ:
    auth_files = sorted(glob.glob(f"{os.environ['XDG_RUNTIME_DIR']}/.mutter-Xwaylandauth.*"))
    if auth_files:
        os.environ["XAUTHORITY"] = auth_files[-1]

import dbus
from PyQt5 import QtCore, QtGui, QtWidgets

BUS = "org.speech2text.Service"
PATH = "/org/speech2text/Service"
IFACE = "org.speech2text.Service"


class OpenASRQtOSD(QtWidgets.QWidget):
    def __init__(self):
        super().__init__(
            None,
            QtCore.Qt.FramelessWindowHint
            | QtCore.Qt.Tool
            | QtCore.Qt.WindowStaysOnTopHint
            | QtCore.Qt.BypassWindowManagerHint,
        )
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(190, 72)

        self.state = "idle"
        self.prev_state = "idle"
        self.level = 1.0
        self.title = "正在录音"
        self.subtitle = "F8 结束 / Esc 取消"

        self.bus = dbus.SessionBus()
        self.proxy = None
        self.service = None
        self.connect_service()

        self.poll_timer = QtCore.QTimer(self)
        self.poll_timer.timeout.connect(self.poll_service)
        self.poll_timer.start(80)

        self.hide_timer = QtCore.QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide)

    def poll_service(self):
        if not self.service and not self.connect_service():
            self.hide()
            return

        try:
            state = str(self.service.GetState())
        except Exception:
            self.service = None
            state = "idle"

        if state != self.state:
            self.prev_state = self.state
            self.state = state
            self.on_state_changed(state)

        if self.state == "recording":
            self.level = 1.0
            self.update()

    def connect_service(self):
        try:
            self.proxy = self.bus.get_object(BUS, PATH)
            self.service = dbus.Interface(self.proxy, IFACE)
            return True
        except Exception:
            self.proxy = None
            self.service = None
            return False

    def on_state_changed(self, state):
        if state == "recording":
            self.title = "正在录音"
            self.subtitle = "F8 结束 / Esc 取消"
            self.level = 1.0
            self.show_osd()
        elif state == "transcribing":
            self.title = "正在识别"
            self.subtitle = "请稍候"
            self.level = 1.0
            self.show_osd()
            self.hide_timer.start(2500)
        elif state == "idle":
            self.hide_timer.stop()
            self.hide()
        else:
            self.hide()

    def show_osd(self):
        screen = QtWidgets.QApplication.primaryScreen()
        geometry = screen.availableGeometry()
        self.move(
            geometry.x() + (geometry.width() - self.width()) // 2,
            geometry.y() + int(geometry.height() * 0.72),
        )
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)

        rect = QtCore.QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 95), 1))
        painter.setBrush(QtGui.QColor(0, 0, 0, 232))
        painter.drawRoundedRect(rect, 36, 36)

        if self.state == "transcribing":
            self.draw_search(painter, 36, 35)
        else:
            self.draw_mic(painter, 36, 35, 1.0)
        self.draw_text(painter)
        self.draw_level(painter)

    def draw_text(self, painter):
        painter.setPen(QtGui.QColor(255, 255, 255, 255))
        font = QtGui.QFont("Sans", 10)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QtCore.QRect(68, 13, 100, 18), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, self.title)

        painter.setPen(QtGui.QColor(255, 255, 255, 180))
        font = QtGui.QFont("Sans", 7)
        painter.setFont(font)
        painter.drawText(QtCore.QRect(68, 33, 110, 14), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, self.subtitle)

    def draw_level(self, painter):
        bar = QtCore.QRectF(68, 55, 94, 5)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(QtGui.QColor(255, 255, 255, 55))
        painter.drawRoundedRect(bar, 3, 3)
        fill = QtCore.QRectF(bar.x(), bar.y(), bar.width(), bar.height())
        painter.setBrush(QtGui.QColor(255, 255, 255, 255))
        painter.drawRoundedRect(fill, 3, 3)

    def mic_body_path(self, cx, cy):
        path = QtGui.QPainterPath()
        path.addRoundedRect(QtCore.QRectF(cx - 7, cy - 18, 14, 26), 7, 7)
        return path

    def mic_stand_path(self, cx, cy):
        path = QtGui.QPainterPath()
        path.moveTo(cx - 13, cy + 1)
        path.cubicTo(cx - 13, cy + 17, cx + 13, cy + 17, cx + 13, cy + 1)
        path.moveTo(cx, cy + 18)
        path.lineTo(cx, cy + 26)
        path.moveTo(cx - 9, cy + 26)
        path.lineTo(cx + 9, cy + 26)
        return path

    def draw_mic(self, painter, cx, cy, level):
        body = self.mic_body_path(cx, cy)
        stand = self.mic_stand_path(cx, cy)

        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(QtGui.QColor(255, 255, 255, 255))
        painter.save()
        fill_height = 26 * max(0.0, min(1.0, level))
        painter.setClipRect(QtCore.QRectF(cx - 8, cy + 8 - fill_height, 16, fill_height))
        painter.drawPath(body)
        painter.restore()

        outline_pen = QtGui.QPen(QtGui.QColor(255, 255, 255, 105), 2, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin)
        painter.setPen(outline_pen)
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.drawPath(body)
        painter.drawPath(stand)

    def draw_search(self, painter, cx, cy):
        pen = QtGui.QPen(QtGui.QColor(255, 255, 255, 230), 2, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.drawEllipse(QtCore.QPointF(cx - 2, cy - 3), 9, 9)
        painter.drawLine(QtCore.QPointF(cx + 5, cy + 4), QtCore.QPointF(cx + 14, cy + 13))

        painter.setBrush(QtGui.QColor(255, 255, 255, 230))
        painter.setPen(QtCore.Qt.NoPen)
        for offset in (-8, 0, 8):
            painter.drawEllipse(QtCore.QPointF(cx + offset, cy + 25), 2.0, 2.0)


def main():
    app = QtWidgets.QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    osd = OpenASRQtOSD()
    osd.poll_service()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
