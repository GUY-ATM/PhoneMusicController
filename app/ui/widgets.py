# -*- coding: utf-8 -*-
"""通用界面小部件与样式辅助。"""

import os

from PyQt5.QtCore import (QEasingCurve, QPropertyAnimation, QRectF,
                          QSequentialAnimationGroup, Qt, QTimer,
                          pyqtProperty, pyqtSignal)
from PyQt5.QtGui import (QColor, QImage, QPainter, QPainterPath, QPen,
                         QPixmap)
from PyQt5.QtWidgets import (QFrame, QGraphicsEffect, QHBoxLayout,
                             QSizePolicy, QVBoxLayout, QWidget)

from qfluentwidgets import (ComboBox, CaptionLabel, IconWidget,
                            PrimaryPushButton, SettingCard, SimpleCardWidget,
                            Slider, SubtitleLabel, isDarkTheme)


class SectionCard(SimpleCardWidget):
    """带标题的卡片容器：标题行(图标+标题) + 内容区。"""

    def __init__(self, title, icon=None, parent=None):
        super().__init__(parent)
        self.vBoxLayout = QVBoxLayout(self)
        self.vBoxLayout.setContentsMargins(18, 16, 18, 16)
        self.vBoxLayout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(8)
        if icon is not None:
            self.iconWidget = IconWidget(icon, self)
            self.iconWidget.setFixedSize(18, 18)
            header.addWidget(self.iconWidget)
        self.titleLabel = SubtitleLabel(title, self)
        header.addWidget(self.titleLabel)
        header.addStretch(1)
        self.headerLayout = header
        self.vBoxLayout.addLayout(header)


class Dot(QWidget):
    """状态圆点。"""

    def __init__(self, color="#8a8a8a", size=12, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(size, size)

    def setColor(self, color):
        self._color = QColor(color)
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(self._color)
        p.drawEllipse(1, 1, self.width() - 2, self.height() - 2)


class WheelSlider(Slider):
    """支持鼠标滚轮调节的滑杆（滚轮步进通过信号交给页面处理）。"""

    wheelStepped = pyqtSignal(int)

    def __init__(self, orientation=Qt.Horizontal, step=5, parent=None):
        super().__init__(orientation, parent)
        self._step = step
        self.setMinimumHeight(32)

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if d > 0:
            self.wheelStepped.emit(self._step)
        elif d < 0:
            self.wheelStepped.emit(-self._step)
        e.accept()


class OptionCard(SettingCard):
    """下拉选择设置卡（不依赖 qconfig，直接回调）。"""

    optionChanged = pyqtSignal(object)

    def __init__(self, icon, title, content, options, current, parent=None):
        super().__init__(icon, title, content, parent)
        self.comboBox = ComboBox(self)
        self.comboBox.setMinimumWidth(140)
        for label, value in options:
            self.comboBox.addItem(label, userData=value)
        self.comboBox.setCurrentIndex(max(0, [v for _, v in options].index(current))
                                      if current in [v for _, v in options] else 0)
        self.hBoxLayout.addWidget(self.comboBox, 0, Qt.AlignRight)
        self.hBoxLayout.addSpacing(16)
        self.comboBox.currentIndexChanged.connect(
            lambda _i: self.optionChanged.emit(self.comboBox.currentData()))

    def value(self):
        return self.comboBox.currentData()


class DevicePhoto(QWidget):
    """设备展示图：把用户提供的透明 PNG 等比居中绘制，不再做任何图像处理。

    原图画布比设备本身大得多（例如 3200×2000 里手机只占中间 25% 宽），
    直接按整张画布适配高度，设备会被透明边距挤成一条。所以这里用 alpha
    算一次"内容包围盒"，让设备在图框里尽量撑满 —— 改的只是取景，不动像素。
    """

    def __init__(self, image_path=None, radius=10, parent=None):
        super().__init__(parent)
        self._radius = radius
        self._pix = QPixmap()
        self._content = QRectF()
        self.setMinimumHeight(140)
        if image_path:
            self.set_image(image_path)

    # 设备内容与图框边缘的留白（占图框宽/高的比例）。两张设备图宽高比不同，
    # 只按"撑满"排会一张贴边、一张留大片空白；统一成同一比例后观感才一致。
    # PAD_X 只对摆件那种"宽体"图起作用（手机顶部受限，横向留白本来就大），
    # 所以把它调大只收摆件的左右，手机的位置不变。
    PAD_X = 0.107
    PAD_Y = 0.09

    def set_image(self, image_path):
        self._pix = QPixmap(image_path) if image_path and os.path.exists(image_path) else QPixmap()
        self._content = self._content_rect()
        self.update()

    def _content_rect(self):
        """按 alpha 通道估算设备本体的包围盒（在缩略图上算，只算一次）。"""
        if self._pix.isNull():
            return QRectF()
        img = self._pix.toImage()
        scale = 160.0 / max(1, img.width())
        sample = img.scaled(max(1, int(img.width() * scale)),
                            max(1, int(img.height() * scale)),
                            Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        sample = sample.convertToFormat(QImage.Format_ARGB32)
        w, h = sample.width(), sample.height()
        data = sample.bits().asstring(w * h * 4)  # BGRA，每像素第 4 字节是 alpha

        x0, y0, x1, y1 = w, h, -1, -1
        for y in range(h):
            row = y * w * 4
            for x in range(w):
                if data[row + x * 4 + 3] > 8:
                    if x < x0:
                        x0 = x
                    if x > x1:
                        x1 = x
                    if y < y0:
                        y0 = y
                    if y > y1:
                        y1 = y
        if x1 < x0 or y1 < y0:
            return QRectF()

        fx = self._pix.width() / float(w)
        fy = self._pix.height() / float(h)
        pad = 0.015
        cx, cy = x1 - x0 + 1, y1 - y0 + 1
        return QRectF(max(0.0, (x0 - cx * pad) * fx),
                      max(0.0, (y0 - cy * pad) * fy),
                      min(float(self._pix.width()), (cx + 2 * cx * pad) * fx),
                      min(float(self._pix.height()), (cy + 2 * cy * pad) * fy))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        dark = isDarkTheme()

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        # 浅色主题下面板稍深一点：白色机身（ESP32）才不会和背景糊在一起
        p.fillPath(path, QColor(255, 255, 255, 12) if dark else QColor(0, 0, 0, 12))
        p.setPen(QPen(QColor(255, 255, 255, 18) if dark else QColor(0, 0, 0, 20), 1))
        p.drawPath(path)

        if self._pix.isNull():
            return
        # 留白按图框自身尺寸取百分比，而不是写死像素：窗口拉大时两张图的
        # 内容边距一起放大，始终是同一个观感。两张图宽高比不同，左右余量
        # 天然会有差异（手机窄、摆件宽），但上下留白是齐的。
        pad_x = max(8.0, self.width() * self.PAD_X)
        pad_y = max(8.0, self.height() * self.PAD_Y)
        box = QRectF(self.rect()).adjusted(pad_x, pad_y, -pad_x, -pad_y)
        src = self._content if not self._content.isNull() else QRectF(self._pix.rect())
        k = min(box.width() / src.width(), box.height() / src.height())
        w, h = src.width() * k, src.height() * k
        target = QRectF(box.x() + (box.width() - w) / 2,
                        box.y() + (box.height() - h) / 2, w, h)
        p.drawPixmap(target, self._pix, src)


class DeviceShowcase(SimpleCardWidget):
    """设置面板左侧的设备主视觉：大图 + 名称 + 一行标签。

    选完设备进到面板后，用户仍然要能一眼确认"我现在调的是哪台设备"，
    所以这里保留设备图，而不是只留一堆输入框。图有上限（`MAX_PHOTO_H`），
    窗口拉高时不会把手机放大成一面墙。
    """

    WIDTH = 258          # 整块固定宽度：给右侧设置卡留足空间（最小窗口也够）
    HEIGHT = 440         # 固定高度：图区约 350，手机竖图能撑到 170 宽左右
    MAX_PHOTO_H = 440    # 图片区高度上限

    def __init__(self, title, tag, image_path,
                 accent_light="#2b7cd3", accent_dark="#6cb6ff", parent=None):
        super().__init__(parent)
        self.setFixedWidth(self.WIDTH)
        self.setFixedHeight(self.HEIGHT)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        self.photo = DevicePhoto(image_path, 10, self)
        self.photo.setMinimumHeight(170)
        self.photo.setMaximumHeight(self.MAX_PHOTO_H)
        self.photo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        lay.addWidget(self.photo, 1)

        self.titleLabel = SubtitleLabel(title, self)
        lay.addWidget(self.titleLabel)

        self.tagLabel = CaptionLabel(tag, self)
        self.tagLabel.setTextColor(accent_light, accent_dark)
        self.tagLabel.setWordWrap(True)
        lay.addWidget(self.tagLabel)


class PanelHost(QWidget):
    """设置面板主体：左边设备图卡 + 右边设置卡，多余宽度左右均分。

    和 `CardsHost` 同一思路 —— 全屏时整块内容居中，不会全堆在左上角；
    窗口窄时 margin 归零，设置卡按自己的最小宽度撑住，不会挤重叠。
    """

    GAP = 16
    MAX_CARD_W = 760

    def __init__(self, showcase, card, parent=None):
        super().__init__(parent)
        self._need_w = showcase.WIDTH + self.GAP + self.MAX_CARD_W
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(self.GAP)
        self._row.setAlignment(Qt.AlignTop)
        self._row.addWidget(showcase)
        self._row.addWidget(card, 1)

    def resizeEvent(self, e):
        mx = max(0, (self.width() - self._need_w) // 2)
        self._row.setContentsMargins(mx, 0, mx, 0)
        super().resizeEvent(e)


class DeviceCard(QFrame):
    """可选设备卡片：大图 + 名称 + 状态 + 操作按钮，整块都能点。

    刻意不放说明段落：未连接时用户只需要一眼认出"手机 / 那块小屏"并点下去，
    长文案交给选中后的设置面板。展示图随窗口高度伸展，把页面底部空间吃掉，
    上限由外层的 `CardsHost` 控制 —— 全屏时不会把设备放大成一面墙。
    """

    clicked = pyqtSignal()

    def __init__(self, title, tip, image_path,
                 accent_light="#2b7cd3", accent_dark="#6cb6ff", parent=None):
        super().__init__(parent)
        self._accent_light = QColor(accent_light)
        self._accent_dark = QColor(accent_dark)
        self._hover = False
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(300)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.setAttribute(Qt.WA_Hover, True)
        if tip:
            self.setToolTip(tip)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        # 伸展权重全给图片：窗口越高，设备越大，底部不会留白
        self.photo = DevicePhoto(image_path, 12, self)
        self.photo.setMinimumHeight(220)
        lay.addWidget(self.photo, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(SubtitleLabel(title, self))
        row.addStretch(1)
        self.stateDot = Dot("#8a8a8a", 8)
        self.stateLabel = CaptionLabel("未连接", self)
        self.stateLabel.setTextColor("#606060", "#a0a0a0")
        row.addWidget(self.stateDot)
        row.addWidget(self.stateLabel)
        lay.addLayout(row)

        self.actionBtn = PrimaryPushButton("选择此设备", self)
        self.actionBtn.setMinimumHeight(34)
        self.actionBtn.clicked.connect(self.clicked)
        lay.addWidget(self.actionBtn)

    # ---- 状态 ---------------------------------------------------------
    def set_state(self, text, color="#8a8a8a", ok=False):
        self.stateLabel.setText(text)
        self.stateDot.setColor(color)
        self.actionBtn.setText("查看设置" if ok else "选择此设备")

    # ---- 交互 ---------------------------------------------------------
    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.pos()):
            self.clicked.emit()
        super().mouseReleaseEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        dark = isDarkTheme()
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 12, 12)
        if self._hover:
            p.fillPath(path, QColor(255, 255, 255, 18) if dark else QColor(255, 255, 255, 230))
            p.setPen(QPen(self._accent_dark if dark else self._accent_light, 1.6))
        else:
            p.fillPath(path, QColor(255, 255, 255, 9) if dark else QColor(0, 0, 0, 5))
            p.setPen(QPen(QColor(255, 255, 255, 24) if dark else QColor(0, 0, 0, 16), 1))
        p.drawPath(path)


class CardsHost(QWidget):
    """并排两张设备卡片的外框：给卡片设上限，并把多余空间均匀分到四边。

    没有上限时，窗口最大化会把 400px 的手机放大到近千像素——设备本身是
    实物尺寸的图片，过大反而像贴图。这里限制卡片尺寸后，用 margin 吃掉
    多出来的空间，窗口无论多大，两张卡片都稳定居中。
    """

    MAX_CARD_W = 560
    MAX_CARD_H = 680
    SPACING = 16

    def __init__(self, cards, parent=None):
        super().__init__(parent)
        self._row = QHBoxLayout(self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(self.SPACING)
        for card in cards:
            card.setMaximumSize(self.MAX_CARD_W, self.MAX_CARD_H)
            self._row.addWidget(card, 1)

    def resizeEvent(self, e):
        need_w = self.MAX_CARD_W * 2 + self.SPACING
        mx = max(0, (self.width() - need_w) // 2)
        my = max(0, (self.height() - self.MAX_CARD_H) // 2)
        self._row.setContentsMargins(mx, my, mx, my)
        super().resizeEvent(e)


class HLine(QWidget):
    """细分隔线。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setAutoFillBackground(True)
        self.setStyleSheet("background: rgba(120,120,120,40);")


def hint(text, parent=None):
    lbl = CaptionLabel(text, parent)
    lbl.setTextColor("#606060", "#a0a0a0")
    lbl.setWordWrap(True)
    return lbl


# ---------------------------------------------------------------------------
# 入场动画
# ---------------------------------------------------------------------------
class SlideFadeEffect(QGraphicsEffect):
    """淡入 + 位移：progress=0 时完全透明并偏移 (dx, dy)，=1 时原样绘制。

    为什么用绘制特效而不是动 geometry：这里的卡片和页面都由布局管理，
    动 geometry 下一帧就会被 layout 打回原位；改绘制则完全不影响布局，
    也不会触发重排。偏移量随时间线性收回，配合 OutCubic 的透明度曲线，
    看上去就是"从下方/右侧浮上来"。
    """

    def __init__(self, dx=0.0, dy=0.0, parent=None):
        super().__init__(parent)
        self._progress = 0.0
        self._dx = float(dx)
        self._dy = float(dy)

    def _get_progress(self):
        return self._progress

    def _set_progress(self, value):
        self._progress = max(0.0, min(1.0, float(value)))
        self.update()

    progress = pyqtProperty(float, fget=_get_progress, fset=_set_progress)

    def draw(self, painter):
        p = self._progress
        if p <= 0.001:          # 起始帧：什么都不画，避免先闪一下完整内容
            return
        if p >= 0.999:
            self.drawSource(painter)
            return
        painter.setOpacity(p)
        # 位移用比透明度更慢的收束曲线（0.55 次幂）：透明度前段涨得快、很快就
        # 看清内容，位置却还留在起点附近，滑入的那一下才看得出来。
        remain = (1.0 - p) ** 0.55
        painter.translate(self._dx * remain, self._dy * remain)
        self.drawSource(painter)


_ANIM_ATTR = "_slide_fade_anim"


def cancel_slide_fade(widget):
    """中止该控件上尚未播完的入场动画，并撤掉特效（恢复常规绘制）。"""
    state = getattr(widget, _ANIM_ATTR, None)
    if not state:
        return
    setattr(widget, _ANIM_ATTR, None)
    effect, group = state
    group.stop()
    group.deleteLater()
    if widget.graphicsEffect() is effect:
        widget.setGraphicsEffect(None)


def slide_fade_in(widget, dx=0.0, dy=0.0, duration=240, delay=0,
                  from_opacity=0.0, curve=QEasingCurve.OutCubic):
    """给控件播一次「淡入 + 位移」。重复调用会先中止上一次，不会叠加。

    from_opacity 用于错峰入场：后出现的那张卡片一开始保留一点可见度，
    免得前一张已经浮现、另一侧却还是一片空白。

    动画结束后立即撤掉 QGraphicsEffect —— 常驻特效会让整棵子树走离屏
    渲染，文字容易发虚，只在过渡这两百毫秒里用它。
    """
    if widget is None:
        return
    cancel_slide_fade(widget)

    start = max(0.0, min(1.0, float(from_opacity)))
    effect = SlideFadeEffect(dx, dy, widget)
    effect.progress = start
    widget.setGraphicsEffect(effect)

    anim = QPropertyAnimation(effect, b"progress", widget)
    anim.setDuration(int(duration))
    anim.setStartValue(start)
    anim.setEndValue(1.0)
    anim.setEasingCurve(curve)

    group = QSequentialAnimationGroup(widget)
    if delay > 0:
        group.addPause(int(delay))
    group.addAnimation(anim)
    group_state = (effect, group)
    setattr(widget, _ANIM_ATTR, group_state)

    def _cleanup():
        if getattr(widget, _ANIM_ATTR, None) is group_state:
            setattr(widget, _ANIM_ATTR, None)
            if widget.graphicsEffect() is effect:
                widget.setGraphicsEffect(None)
        group.deleteLater()

    def _finish():
        # 不能在 finished 回调里立刻销毁 effect：此刻 Qt 仍在发信号，
        # 同步 delete 动画目标会让随后的收尾逻辑踩到已释放对象（进程直接挂）。
        # 推到下一轮事件循环再撤特效。
        QTimer.singleShot(0, _cleanup)

    group.finished.connect(_finish)
    group.start()
