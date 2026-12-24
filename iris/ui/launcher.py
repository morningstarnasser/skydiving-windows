"""The floating panel: pink cloud, glass composer, working pill and reply card."""
from PySide6.QtCore import (QEasingCurve, QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QFontMetrics, QGuiApplication, QLinearGradient, QPainter, QPainterPath,
                           QPalette, QPen, QRadialGradient, QRegion, QTextOption)
from PySide6.QtWidgets import QFrame, QTextEdit, QToolTip, QWidget
from ..i18n import t
from . import art, theme

W, H = 660, 380
CX, CLOUD_Y = W / 2, 54
COMPOSER_W, COMPACT_W, LINE_H, MAX_LINES = 560, 300, 28, 4
MODE_TEXT = {'listening': 'Ich höre zu', 'thinking': 'Verstehe …', 'working': 'Arbeite …'}


class Editor(QTextEdit):
    submitted = Signal(str)
    escaped = Signal()
    history_step = Signal(int)
    voice_toggle = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAcceptRichText(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setFont(theme.font(18))
        self.document().setDocumentMargin(0)
        self.setPlaceholderText('Iris')
        self.setAccessibleName(t('Anfrage an Iris'))
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
        pal.setColor(QPalette.ColorRole.Text, theme.TEXT)
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(236, 240, 255, 135))
        pal.setColor(QPalette.ColorRole.Highlight, QColor(theme.PINK))
        self.setPalette(pal)
        self.viewport().setAutoFillBackground(False)
        self.setStyleSheet('background: transparent;')

    def keyPressEvent(self, e):
        key, shift = e.key(), bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if key == Qt.Key.Key_D and e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.voice_toggle.emit()                      # switch between talking and typing
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not shift:
            self.submitted.emit(self.toPlainText().strip())
        elif key == Qt.Key.Key_Escape:
            self.escaped.emit()
        elif key == Qt.Key.Key_Up and self.textCursor().blockNumber() == 0:
            self.history_step.emit(1)
        elif key == Qt.Key.Key_Down and self.textCursor().blockNumber() == self.document().blockCount() - 1:
            self.history_step.emit(-1)
        else:
            super().keyPressEvent(e)


class LauncherPanel(QWidget):
    submitted = Signal(str)
    stop_requested = Signal()
    mic_toggled = Signal()
    escaped = Signal()
    moved = Signal(int, int)
    cloud_clicked = Signal()
    update_clicked = Signal()

    def __init__(self, history=lambda: [], keep_focus=True, show_cloud=True):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle('Iris')
        self.setFixedSize(W, H)
        self.setMouseTracking(True)
        self._history, self.keep_focus, self.show_cloud = history, keep_focus, show_cloud
        self.mode, self.status, self.notice, self.queued = 'idle', '', '', 0
        self.update_version = ''                         # a newer release that is waiting; shown as a badge on the cloud
        self.level = self._shown_level = 0.0
        self._t, self._phase, self._hover, self._hist_i, self._wide = 0.0, 0.0, None, -1, 0.0
        self._press = self._drag_from = None
        self.arrow_out, self._arrow_scale = False, 1.0
        self._dragged = False
        self.is_open = False
        self.calm = theme.reduced_motion()

        self.editor = Editor(self)
        self.editor.hide()
        self.editor.submitted.connect(self._submit)
        self.editor.escaped.connect(self.escaped)
        self.editor.history_step.connect(self._step_history)
        self.editor.voice_toggle.connect(self.mic_toggled)
        self.editor.textChanged.connect(self._layout)

        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(self._set_t)
        self._pop = QVariantAnimation(self)
        self._pop.valueChanged.connect(self._set_arrow_scale)
        self._grow = QVariantAnimation(self)
        self._grow.valueChanged.connect(self._set_wide)
        self.editor.textChanged.connect(self._fit_width)
        self._tick = QTimer(self, interval=33)
        self._tick.timeout.connect(self._advance)
        self._notice_timer = QTimer(self, singleShot=True)
        self._notice_timer.timeout.connect(lambda: self.show_notice(''))
        self._layout()

    # ---- geometry ---------------------------------------------------------
    def _extra(self):
        doc_h = self.editor.document().size().height()
        return max(0.0, min(doc_h, MAX_LINES * LINE_H) - LINE_H)

    def composer_rect(self):
        """Small while empty (talking needs no room), wide once the user types."""
        width = COMPACT_W + (COMPOSER_W - COMPACT_W) * self._wide
        height = 48 + 14 * self._wide + self._extra()
        return QRectF(CX - width / 2, 24, width, height)

    def capsule_rect(self):
        full, seed = self.composer_rect(), QRectF(CX - 31, CLOUD_Y - 31, 62, 62)
        t = self._t
        return QRectF(seed.x() + (full.x() - seed.x()) * t, seed.y() + (full.y() - seed.y()) * t,
                      seed.width() + (full.width() - seed.width()) * t,
                      seed.height() + (full.height() - seed.height()) * t)

    def cloud_rect(self):
        size = 70 if self.mode != 'idle' else 62
        return QRectF(CX - size / 2, CLOUD_Y - size * 0.40, size, size * 0.76)

    def badge_rect(self):
        """The round badge at the cloud's upper right that says an update is waiting."""
        if not self.update_version or self.is_open or not (self.show_cloud or self.mode != 'idle'):
            return QRectF()
        cloud = self.cloud_rect()
        return QRectF(cloud.right() - 12, cloud.top() - 6, 20, 20)

    def set_update(self, version):
        self.update_version = version or ''
        self._layout()
        self.setVisible(self.show_cloud or self.is_open or self.mode != 'idle' or bool(self.notice))

    def pill_text(self):
        text = t(self.status or MODE_TEXT.get(self.mode, ''))       # known texts are translated, the agent's own pass through
        return f'{text}  ·  +{self.queued}' if self.queued and text else text

    def pill_rect(self):
        if self.mode == 'idle':
            return QRectF()
        width = QFontMetrics(theme.font(15)).horizontalAdvance(self.pill_text()) + 44
        if not self.is_open:
            width += 30                                     # room for the stop button
        width = min(max(width, 120), 520)
        top = self.composer_rect().bottom() + 12 if self.is_open else CLOUD_Y + 24
        return QRectF(CX - width / 2, top, width, 40)

    def stop_rect(self):
        if self.mode == 'idle':
            return QRectF()
        if self.is_open:
            r = self.composer_rect()
            size = 30 + 8 * self._wide
            return QRectF(r.right() - size - 9, r.center().y() - size / 2, size, size)
        r = self.pill_rect()
        return QRectF(r.right() - 33, r.center().y() - 13, 26, 26)

    def mic_rect(self):
        if not self.is_open:
            return QRectF()
        r = self.composer_rect()
        size = 30 + 8 * self._wide
        right = r.right() - (size + 9) * (2 if self.mode != 'idle' else 1) - 4
        return QRectF(right, r.center().y() - size / 2, size, size)

    def notice_rect(self):
        if not self.notice:
            return QRectF()
        fm = QFontMetrics(theme.font(15))
        box = fm.boundingRect(QRect(0, 0, 472, 2000), int(Qt.TextFlag.TextWordWrap), self.notice)
        width, height = min(520, max(160, box.width() + 48)), min(box.height() + 28, 150)
        anchor = self.pill_rect().bottom() + 10 if self.mode != 'idle' else (
            self.composer_rect().bottom() + 12 if self.is_open else CLOUD_Y + 34)
        return QRectF(CX - width / 2, anchor, width, height)

    def _layout(self):
        r = self.composer_rect()
        right_pad = r.right() - self.mic_rect().left() + 8 if self.is_open else 60
        height = LINE_H + self._extra()
        left = 20 + 8 * self._wide
        self.editor.setGeometry(int(r.x() + left), int(r.center().y() - height / 2),
                                int(r.width() - left - right_pad), int(height) + 2)
        self._remask()
        self.update()

    def _remask(self):
        region = QRegion()
        if self._t > 0.02:
            region += QRegion(self.capsule_rect().adjusted(-22, -22, 22, 22).toAlignedRect())
        if self._t < 0.98 and (self.show_cloud or self.mode != 'idle'):
            region += QRegion(self.cloud_rect().adjusted(-26, -30, 26, 22).toAlignedRect())
        for rect in (self.pill_rect(), self.notice_rect()):
            if not rect.isEmpty():
                region += QRegion(rect.adjusted(-10, -10, 10, 10).toAlignedRect())
        self.setMask(region if not region.isEmpty() else QRegion(0, 0, 1, 1))

    # ---- state ------------------------------------------------------------
    def _set_t(self, value):
        self._t = float(value)
        self.editor.setVisible(self._t > 0.9 and self.is_open)
        self._remask()
        self.update()

    def _set_arrow_scale(self, value):
        self._arrow_scale = float(value)
        self.update()

    def set_arrow_out(self, out):
        """The pointer has left the cloud to work (True) or has come home (False, with a little bounce)."""
        if out == self.arrow_out:
            return
        self.arrow_out = out
        self._pop.stop()
        if not out and not self.calm:
            self._pop.setStartValue(0.35)
            self._pop.setEndValue(1.0)
            self._pop.setDuration(300)
            self._pop.setEasingCurve(QEasingCurve.Type.OutBack)
            self._pop.start()
        else:
            self._arrow_scale = 1.0
        self.update()

    def cloud_center(self):
        """Where the cloud sits on the screen (global position)."""
        return self.mapToGlobal(QPoint(int(CX), int(CLOUD_Y)))

    def _set_wide(self, value):
        self._wide = float(value)
        self._layout()

    def _fit_width(self):
        target = 1.0 if self.editor.toPlainText() else 0.0
        if (self._grow.state() == QVariantAnimation.State.Running and self._grow.endValue() == target) or self._wide == target:
            return
        self._grow.stop()
        if self.calm:
            self._set_wide(target)
            return
        self._grow.setStartValue(self._wide)
        self._grow.setEndValue(target)
        self._grow.setDuration(160)
        self._grow.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._grow.start()

    def _animate(self, target):
        self._anim.stop()
        if self.calm:
            self._set_t(target)
            return
        self._anim.setStartValue(self._t)
        self._anim.setEndValue(float(target))
        self._anim.setDuration(280 if target else 190)
        self._anim.setEasingCurve(QEasingCurve.Type.OutBack if target else QEasingCurve.Type.InOutCubic)
        self._anim.start()

    def open_composer(self):
        self.is_open, self._hist_i = True, -1
        self.show()
        self.raise_()
        self.activateWindow()
        self._animate(1.0)
        QTimer.singleShot(0 if self.calm else 240, self._focus_editor)
        self._sync_tick()

    def _focus_editor(self):
        if self.is_open:
            self.editor.show()
            self.activateWindow()
            self.editor.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def close_composer(self):
        self.is_open = False
        self.editor.hide()
        self._animate(0.0)
        self._layout()
        self._sync_tick()

    def toggle(self):
        self.close_composer() if self.is_open else self.open_composer()

    def set_mode(self, mode):
        self.mode = mode
        if mode == 'idle':
            self.status, self.level = '', 0.0
        self._layout()
        self._sync_tick()
        self.setVisible(self.show_cloud or self.is_open or mode != 'idle' or bool(self.notice))

    def set_status(self, text):
        self.status = text
        self._layout()

    def set_queued(self, count):
        self.queued = count
        self._layout()

    def set_level(self, level):
        self.level = level

    def show_notice(self, text, seconds=14):
        self.notice = t(text.strip())
        self._notice_timer.stop()
        if self.notice and seconds:
            self._notice_timer.start(int(seconds * 1000))
        self._layout()
        self.setVisible(self.show_cloud or self.is_open or self.mode != 'idle' or bool(self.notice))

    def _sync_tick(self):
        busy = self.isVisible() and not self.calm
        if busy and not self._tick.isActive():
            self._tick.start()
        elif not busy:
            self._tick.stop()

    def showEvent(self, e):
        super().showEvent(e)
        self._sync_tick()

    def hideEvent(self, e):
        super().hideEvent(e)
        self._tick.stop()

    def _advance(self):
        self._phase += 0.035 if self.mode == 'idle' else 0.11
        self._shown_level += (self.level - self._shown_level) * 0.35
        self.update()

    def _submit(self, text):
        if text:
            self.editor.clear()
            self._hist_i = -1
            self.submitted.emit(text)

    def _step_history(self, step):
        items = self._history()
        index = self._hist_i + step
        if index < -1 or index >= len(items):
            return
        self._hist_i = index
        self.editor.setPlainText(items[index] if index >= 0 else '')
        cursor = self.editor.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.editor.setTextCursor(cursor)

    def changeEvent(self, e):
        if (e.type() == QEvent.Type.ActivationChange and not self.isActiveWindow() and self.is_open
                and not self.keep_focus and self.mode == 'idle'):
            self.close_composer()
        super().changeEvent(e)

    def place(self, pos=None):
        """Move to a saved position if it is still on a screen, else top centre of the main screen."""
        if pos and any(s.availableGeometry().contains(QPoint(pos[0] + W // 2, pos[1] + 40))
                       for s in QGuiApplication.screens()):
            self.move(pos[0], pos[1])
            return
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.center().x() - W // 2, area.top() + 10)

    # ---- mouse ------------------------------------------------------------
    def _target(self, pos):
        point = QPointF(pos)
        if self.stop_rect().contains(point):
            return 'stop'
        if self.mic_rect().contains(point):
            return 'mic'
        if self.notice_rect().contains(point):
            return 'notice'
        if self.badge_rect().adjusted(-3, -3, 3, 3).contains(point):
            return 'update'
        if not self.is_open and self.cloud_rect().adjusted(-6, -8, 6, 6).contains(point):
            return 'cloud'
        return None

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = self._target(e.position().toPoint())
            self._drag_from = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._dragged = False

    def mouseMoveEvent(self, e):
        if self._drag_from is not None and e.buttons() & Qt.MouseButton.LeftButton:
            target = e.globalPosition().toPoint() - self._drag_from
            if self._dragged or (target - self.pos()).manhattanLength() > 5:
                self._dragged = True
                self.move(target)
            return
        hover = self._target(e.position().toPoint())
        if hover != self._hover:
            self._hover = hover
            self.setCursor(Qt.CursorShape.PointingHandCursor if hover else Qt.CursorShape.ArrowCursor)
            tip = {'stop': 'Stopp (Strg+Umschalt+.)', 'mic': 'Sprechen (Strg+D)', 'cloud': 'Iris öffnen',
                   'notice': 'Antwort schließen'}.get(hover)
            tip = t(tip) if tip else (t('Update auf ') + self.update_version + t(' installieren') if hover == 'update' else '')
            QToolTip.showText(e.globalPosition().toPoint(), tip, self) if tip else QToolTip.hideText()
            self.update()

    def mouseReleaseEvent(self, e):
        target, self._drag_from = self._press, None
        self._press = None
        if self._dragged:
            self.moved.emit(self.x(), self.y())
            return
        if target != self._target(e.position().toPoint()):
            return
        if target == 'stop':
            self.stop_requested.emit()
        elif target == 'mic':
            self.mic_toggled.emit()
        elif target == 'notice':
            self.show_notice('')
        elif target == 'update':
            self.update_clicked.emit()
        elif target == 'cloud':
            self.cloud_clicked.emit()

    def leaveEvent(self, e):
        self._hover = None
        self.update()

    # ---- painting ---------------------------------------------------------
    def _glass(self, p, rect, radius, focus):
        """Thick glass: soft outer glow, tinted body lit from within, bright rim with a fine inner line."""
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        if focus:
            for width, alpha in ((18, 12), (12, 26), (7, 52)):         # glow that spills onto the desktop
                p.strokePath(path, QPen(theme.accent(alpha), width))
        else:
            p.strokePath(path.translated(0, 3), QPen(QColor(40, 8, 40, 46), 7))
        fill = QLinearGradient(0, rect.top(), 0, rect.bottom())
        fill.setColorAt(0.0, theme.GLASS_TOP)
        fill.setColorAt(1.0, theme.GLASS_BOTTOM)
        p.fillPath(path, fill)
        p.save()
        p.setClipPath(path)
        core = QRadialGradient(rect.center().x(), rect.center().y() + rect.height() * 0.15, rect.width() * 0.55)
        core.setColorAt(0.0, QColor(*theme.CORE, 58))                   # the middle glows a little lighter
        core.setColorAt(1.0, QColor(*theme.CORE, 0))
        p.fillRect(rect, core)
        sheen = QLinearGradient(0, rect.top(), 0, rect.top() + rect.height() * 0.5)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 44))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(rect, sheen)
        p.restore()
        if focus:
            p.strokePath(path, QPen(QColor(theme.PINK), 3.2))
            inner = QPainterPath()
            inner.addRoundedRect(rect.adjusted(2.2, 2.2, -2.2, -2.2), max(radius - 2.2, 1), max(radius - 2.2, 1))
            p.strokePath(inner, QPen(QColor(*theme.RIM, 150), 1.0))
        else:
            p.strokePath(path, QPen(QColor(255, 255, 255, 60), 1.4))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        t = self._t

        notice = self.notice_rect()
        if not notice.isEmpty():
            self._glass(p, notice, 18, False)
            p.setPen(theme.TEXT)
            p.setFont(theme.font(15, theme.QFont.Weight.Normal))
            p.drawText(notice.adjusted(24, 12, -24, -12),
                       int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignVCenter), self.notice)

        pill = self.pill_rect()
        if not pill.isEmpty():
            path = QPainterPath()
            path.addRoundedRect(pill, 20, 20)
            p.strokePath(path.translated(0, 3), QPen(QColor(40, 8, 40, 40), 6))
            p.fillPath(path, theme.PILL)
            p.strokePath(path, QPen(QColor(255, 255, 255, 46), 1.2))
            p.setPen(theme.TEXT_DIM)
            p.setFont(theme.font(15))
            room = pill.adjusted(20, 0, -20 if self.is_open else -44, 0)
            text = QFontMetrics(p.font()).elidedText(self.pill_text(), Qt.TextElideMode.ElideRight, int(room.width()))
            p.drawText(room, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter), text)
            if not self.is_open:
                stop = self.stop_rect()
                art.paint_stop(p, stop.center().x(), stop.center().y(), 24, self._hover == 'stop')

        if t > 0.02:
            rect = self.capsule_rect()
            p.setOpacity(min(1.0, t * 1.7))
            self._glass(p, rect, min(rect.height() / 2, 31), self.editor.hasFocus() or t < 1)
            p.setOpacity(max(0.0, (t - 0.75) * 4))
            mic = self.mic_rect()
            if not mic.isEmpty():
                if self._hover == 'mic' or self.mode == 'listening':
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(255, 255, 255, 34))
                    p.drawEllipse(mic)
                listening = self.mode == 'listening'
                art.paint_mic(p, mic.center().x(), mic.center().y(), mic.width() * 0.62,
                              QColor(theme.PINK_SOFT) if listening else theme.TEXT,
                              self._shown_level if listening else None)
            if self.mode != 'idle':
                stop = self.stop_rect()
                art.paint_stop(p, stop.center().x(), stop.center().y(), stop.width() - 2, self._hover == 'stop')
            p.setOpacity(1.0)

        if t < 0.98 and (self.show_cloud or self.mode != 'idle'):
            size = self.cloud_rect().width() * (1 + 0.05 * (self._hover == 'cloud'))
            level = self._shown_level if self.mode == 'listening' else (0.06 if self.mode == 'working' else 0.0)
            art.paint_cloud(p, CX, CLOUD_Y, size * (1 - 0.35 * t), level, self._phase, opacity=1 - t, mode=self.mode,
                            arrow=not self.arrow_out, arrow_scale=self._arrow_scale)
        badge = self.badge_rect()
        if not badge.isEmpty():                              # a filled dot with a down arrow: something to fetch
            p.setOpacity(1 - t)
            p.setPen(QPen(QColor(255, 255, 255, 230), 1.6))
            p.setBrush(QColor('#FFB020') if self._hover != 'update' else QColor('#FFC65C'))
            p.drawEllipse(badge)
            c = badge.center()
            p.setPen(QPen(QColor('#3A2400'), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawLine(QPointF(c.x(), c.y() - 4.5), QPointF(c.x(), c.y() + 3.5))
            p.drawLine(QPointF(c.x() - 3.5, c.y() + 0.5), QPointF(c.x(), c.y() + 4))
            p.drawLine(QPointF(c.x() + 3.5, c.y() + 0.5), QPointF(c.x(), c.y() + 4))
            p.setOpacity(1.0)
        p.end()
