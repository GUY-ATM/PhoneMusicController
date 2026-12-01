# -*- coding: utf-8 -*-
"""系统托盘图标：常驻通知区域，提供右键菜单，并向外提供图标的屏幕位置。

Windows 的通知区域不会把滚轮消息转发给图标所属窗口（Qt 也仅在 X11 上提供
QSystemTrayIcon 的 wheel 事件），因此「在图标上滚动滚轮调音量」由全局低级
鼠标钩子配合本模块的 geometry_physical() 实现。
"""

import ctypes
import os
from ctypes import wintypes

from PyQt5.QtCore import QObject, QRectF, Qt
from PyQt5.QtGui import (QBrush, QColor, QGuiApplication, QIcon, QPainter,
                         QPen, QPixmap)
from PyQt5.QtWidgets import QMenu, QSystemTrayIcon

from .adb import volume_percent
from .config import resource_path

user32 = ctypes.windll.user32
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND,
                                 wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]

# 图标被折叠时 geometry() 返回的其实就是溢出按钮，判定时留几像素容差
OVERFLOW_TOLERANCE = 6

# 通道指示点配色：左点=手机(adb)，右点=屏幕(ESP32/BLE)
LINK_ON_PHONE = "#22c55e"
LINK_ON_ESP = "#3b82f6"
LINK_OFF = "#6b7280"


def _tray_notify_left():
    """通知区域（TrayNotifyWnd）左边界，物理像素；取不到返回 None。"""
    try:
        tray = user32.FindWindowW("Shell_TrayWnd", None)
        if not tray:
            return None
        notify = user32.FindWindowExW(tray, None, "TrayNotifyWnd", None)
        if not notify:
            return None
        r = wintypes.RECT()
        user32.GetWindowRect(notify, ctypes.byref(r))
        return r.left
    except Exception:
        return None


def is_overflow_button(rect):
    """判断 geometry() 给出的矩形是否是通知区域的「^」折叠按钮。

    图标被折叠进浮层时，系统返回的是「^」按钮的位置，而该按钮恰好贴在
    通知区域最左侧；据此可区分「图标已固定到任务栏」与「图标被折叠」。
    """
    left = _tray_notify_left()
    if left is None:
        return False
    return rect[0] <= left + OVERFLOW_TOLERANCE


class TrayIcon(QObject):
    def __init__(self, window, ctl):
        super().__init__(window)
        self.window = window
        self.ctl = ctl
        self.hidden_in_overflow = False  # 图标是否被折叠在「^」浮层里
        self._adb = False        # 手机（adb）通道是否连通
        self._esp = False        # 屏幕（ESP32 / BLE）通道是否连通
        self._pct = None
        self._base_icon = self._load_icon()
        self._icon_key = None    # 已生成的图标对应哪种状态组合
        self._icon_cache = None

        self.tray = QSystemTrayIcon(self._build_state_icon(False, False), self)
        self.tray.setToolTip("手机音乐控制 · 未连接")
        self.tray.setContextMenu(self._build_menu())
        self.tray.activated.connect(self._on_activated)
        self.tray.show()

    # ------------------------------------------------------------------
    # 初始化
    # ------------------------------------------------------------------
    def _load_icon(self):
        # 与窗口 / EXE 使用同一个图标：黑色圆角方块 + 纯白音符
        for name in ("music.ico", "music.png"):
            path = resource_path(name)
            if os.path.exists(path):
                return QIcon(path)
        from qfluentwidgets import FluentIcon
        return FluentIcon.MUSIC.icon()

    def _build_state_icon(self, adb_ok, esp_ok):
        """底图 + 右下角两个状态点：左=手机(adb)，右=屏幕(ESP32)。

        托盘图标只有 16~32 px，塞不下文字，只能用颜色说明"连的是谁"：
        绿点=手机、蓝点=屏幕、灰点=未连。点在黑色底图上，所以描**白边**
        （深色描边会糊成一团），浅色/深色任务栏下都认得出。
        四种组合各自缓存一份，状态没变就不重画。
        """
        key = (bool(adb_ok), bool(esp_ok))
        if key == self._icon_key and self._icon_cache is not None:
            return self._icon_cache
        self._icon_key = key

        icon = QIcon()
        for size in (16, 20, 24, 32, 48, 64, 128):
            pm = QPixmap(size, size)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing, True)

            src = self._base_icon.pixmap(size, size)
            if not src.isNull():
                p.drawPixmap(0, 0, src.scaled(size, size, Qt.KeepAspectRatio,
                                              Qt.SmoothTransformation))

            # 点要小、贴角、带浅色描边：底图是黑方块，深色描边的点会糊成一团。
            # 直径按尺寸缩放但**封顶**：托盘最大也就 32px，再大就把音符盖住了。
            d = min(max(4.5, size * 0.20), 7.5)
            gap = max(0.8, d * 0.14)
            y = size - d * 0.82
            x_right = size - d * 0.82
            x_left = x_right - d - gap
            p.setPen(QPen(QColor(255, 255, 255, 210), max(1.0, d * 0.14)))
            for cx, ok, color in ((x_left, adb_ok, LINK_ON_PHONE),
                                  (x_right, esp_ok, LINK_ON_ESP)):
                p.setBrush(QBrush(QColor(color if ok else LINK_OFF)))
                p.drawEllipse(QRectF(cx, y, d, d))
            p.end()
            icon.addPixmap(pm)

        self._icon_cache = icon
        return icon

    def _build_menu(self):
        self.menu = QMenu()
        # 只读状态行：一眼看出连的是手机、屏幕还是都没连
        self.statusAction = self.menu.addAction("状态：未连接")
        self.statusAction.setEnabled(False)
        self.menu.addSeparator()
        self.showAction = self.menu.addAction("显示主界面")
        self.showAction.triggered.connect(self.show_window)
        self.menu.addSeparator()
        self.syncAction = self.menu.addAction("重新读取音量")
        self.syncAction.triggered.connect(self.ctl.sync_volume)
        self.muteAction = self.menu.addAction("静音")
        self.muteAction.triggered.connect(self.ctl.toggle_mute)
        self.menu.addSeparator()
        self.quitAction = self.menu.addAction("退出")
        self.quitAction.triggered.connect(self.window.close)
        return self.menu

    # ------------------------------------------------------------------
    # 交互
    # ------------------------------------------------------------------
    def show_window(self):
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def _on_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_window()

    # ------------------------------------------------------------------
    # 状态同步
    # ------------------------------------------------------------------
    def set_links(self, adb_ok=None, esp_ok=None):
        """更新两条通道的连通状态；托盘提示与图标都由这里推导。

        以前只有 `set_connected()` 一个入口，而且**只有 adb 连接成功才调它**
        —— ESP32 连上了但手机没连时，托盘一直写着"未连接"，用户分不清
        是没连上还是连上了没生效。现在四态各有明确说法。
        """
        changed = False
        if adb_ok is not None and bool(adb_ok) != self._adb:
            self._adb = bool(adb_ok)
            changed = True
        if esp_ok is not None and bool(esp_ok) != self._esp:
            self._esp = bool(esp_ok)
            changed = True
        if changed:
            self.tray.setIcon(self._build_state_icon(self._adb, self._esp))
        # 两条链路都断了就把音量读数作废：留着一个几分钟前的 42% 比显示 "--%" 更误导
        if not self._adb and not self._esp:
            self._pct = None
        if hasattr(self, "statusAction"):
            self.statusAction.setText("状态：" + self._state_text())
        self._refresh_tip()

    def set_connected(self, ok):
        """兼容旧调用点：这里的 ok 只表示手机（adb）通道。"""
        self.set_links(adb_ok=ok)

    def set_volume(self, cur, mx):
        self._pct = volume_percent(cur, mx)
        self._refresh_tip()

    def _state_text(self):
        if self._adb and self._esp:
            return "手机 + ESP32 屏幕均已连接"
        if self._adb:
            return "手机已连接（ESP32 未连接）"
        if self._esp:
            return "ESP32 屏幕已连接（手机未连接）"
        return "未连接"

    def _refresh_tip(self):
        """第一行说清"连的是谁"，第二行是音量。

        2026-11-21 起 BLE 也有绝对音量：手机在状态帧里带 `vol`/`vmax`，
        ESP 转发给电脑，所以只连屏幕时同样能显示百分比。
        """
        tip = "手机音乐控制 · " + self._state_text()
        if self._adb or self._esp:
            if self._pct is None:
                # 有链路但还没收到读数（刚连上 / 手机还没上报）
                tip += "\n媒体音量：--%"
            else:
                tip += f"\n媒体音量：{self._pct}%"
        self.tray.setToolTip(tip)

    def set_muted(self, muted):
        self.muteAction.setText("取消静音" if muted else "静音")

    # ------------------------------------------------------------------
    # 位置
    # ------------------------------------------------------------------
    @staticmethod
    def is_available():
        return QSystemTrayIcon.isSystemTrayAvailable()

    def geometry_physical(self):
        """返回托盘图标的物理像素矩形 (x, y, 宽, 高)；无法滚轮调节时返回 None。

        Qt 的几何信息是逻辑坐标，需按图标所在屏幕的缩放比换算成物理像素，
        才能与低级鼠标钩子给出的屏幕坐标对齐。
        """
        self.hidden_in_overflow = False
        if not self.tray.isVisible():
            return None
        g = self.tray.geometry()
        if g.isNull() or g.width() <= 0 or g.height() <= 0:
            return None  # 图标被折叠进「隐藏的图标」浮层时拿不到位置
        scr = QGuiApplication.screenAt(g.center()) or QGuiApplication.primaryScreen()
        dpr = scr.devicePixelRatio() if scr else 1.0
        rect = (int(g.x() * dpr), int(g.y() * dpr),
                max(1, int(g.width() * dpr)), max(1, int(g.height() * dpr)))
        if is_overflow_button(rect):
            # 图标被折叠时系统返回的是「^」按钮，若照此拦截会在箭头上误调音量
            self.hidden_in_overflow = True
            return None
        return rect

    def hide(self):
        self.tray.hide()
