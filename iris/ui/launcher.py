"""The floating panel: cloud, glass composer, working pill and reply card."""
from PySide6.QtCore import (QEasingCurve, QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QFontMetrics, QGuiApplication, QLinearGradient, QPainter, QPainterPath,
                           QPalette, QPen, QRegion, QTextOption)
from PySide6.QtWidgets import QAbstractButton, QFrame, QTextEdit, QToolTip, QWidget
from ..i18n import t
from . import art, theme

W, H = 660, 380
CX, CLOUD_Y = W / 2, 54
COMPOSER_W, COMPOSER_H, LINE_H = 238, 36, 19
CARD_W = 388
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
        # Keep a viewport width for the placeholder while long requests scroll horizontally.
        self.setWordWrapMode(QTextOption.WrapMode.NoWrap)
        self.setFont(theme.font(15, theme.QFont.Weight.Normal))
        self.document().setDocumentMargin(0)
        self.setPlaceholderText('Iris')
        self.setAccessibleName(t('Anfrage an Iris'))
        self.setTabChangesFocus(True)
        self.viewport().setAutoFillBackground(False)
        self.setStyleSheet('background: transparent;')
        self.apply_palette()

    def apply_palette(self):
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Base, QColor(0, 0, 0, 0))
        pal.setColor(QPalette.ColorRole.Text, theme.TEXT)
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor('#61223F') if theme.NAME == 'rose' else QColor(232, 244, 242, 185))
        pal.setColor(QPalette.ColorRole.Highlight, QColor(theme.PINK))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor(theme.PALETTES[theme.NAME]['on_accent']))
        self.setPalette(pal)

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


class CloseButton(QAbstractButton):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(24, 24)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.translate()

    def translate(self):
        label = t('Iris stoppen und Eingabe ausblenden')
        self.setAccessibleName(label)
        self.setToolTip(label)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rim = QColor(theme.PINK_DEEP) if self.hasFocus() else QColor(255, 255, 255, 215)
        p.setPen(QPen(rim, 1.5 if self.hasFocus() else 1))
        p.setBrush(QColor(theme.PINK_SOFT) if self.isDown() else
                   QColor('white') if self.underMouse() else QColor(*theme.CLOUD[0]))
        p.drawEllipse(QPointF(12, 12), 9.5, 9.5)
        p.setPen(QPen(QColor(theme.MAGENTA), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(8.5, 8.5), QPointF(15.5, 15.5))
        p.drawLine(QPointF(8.5, 15.5), QPointF(15.5, 8.5))
        p.end()


class LauncherPanel(QWidget):
    submitted = Signal(str)
    stop_requested = Signal()
    close_requested = Signal()
    mic_toggled = Signal()
    escaped = Signal()
    moved = Signal(int, int)
    cloud_clicked = Signal()
    composer_opened = Signal()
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
        self._t, self._phase, self._hover, self._hist_i = 0.0, 0.0, None, -1
        self._press = self._drag_from = None
        self.arrow_out, self._arrow_scale = False, 1.0
        self._dragged = False
        self._anchor = None
        self.is_open = False
        self._dismissed = False
        self.calm = theme.reduced_motion()

        self.editor = Editor(self)
        self.editor.hide()
        self.editor.submitted.connect(self._submit)
        self.editor.escaped.connect(self.escaped)
        self.editor.history_step.connect(self._step_history)
        self.editor.voice_toggle.connect(self.mic_toggled)
        self.close_button = CloseButton(self)
        self.close_button.hide()
        self.close_button.clicked.connect(self.close_requested)

        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(self._set_t)
        self._pop = QVariantAnimation(self)
        self._pop.valueChanged.connect(self._set_arrow_scale)
        self._tick = QTimer(self, interval=33)
        self._tick.timeout.connect(self._advance)
        self._notice_timer = QTimer(self, singleShot=True)
        self._notice_timer.timeout.connect(lambda: self.show_notice(''))
        self._layout()

    # ---- geometry ---------------------------------------------------------
    def composer_rect(self):
        return QRectF(CX - COMPOSER_W / 2, CLOUD_Y - COMPOSER_H / 2, COMPOSER_W, COMPOSER_H)

    def capsule_rect(self):
        full, seed = self.composer_rect(), QRectF(CX - 21, CLOUD_Y - 16, 42, 32)
        t = self._t
        return QRectF(seed.x() + (full.x() - seed.x()) * t, seed.y() + (full.y() - seed.y()) * t,
                      seed.width() + (full.width() - seed.width()) * t,
                      seed.height() + (full.height() - seed.height()) * t)

    def cloud_rect(self):
        size = 50 if self.mode != 'idle' else 42
        return QRectF(CX - size / 2, CLOUD_Y - size * 0.40, size, size * 0.76)

    def badge_rect(self):
        """The round badge at the cloud's upper right that says an update is waiting."""
        if not self.update_version or self.is_open or not (self.show_cloud or self.mode != 'idle'):
            return QRectF()
        cloud = self.cloud_rect()
        return QRectF(cloud.right() - 8, cloud.top() - 6, 16, 16)

    def set_update(self, version):
        self.update_version = version or ''
        self._layout()
        self._sync_visibility()

    def pill_text(self):
        text = t(self.status or MODE_TEXT.get(self.mode, ''))       # known texts are translated, the agent's own pass through
        return f'{text}  ·  +{self.queued}' if self.queued and text else text

    def pill_rect(self):
        if self.mode == 'idle':
            return QRectF()
        width = QFontMetrics(theme.font(12)).horizontalAdvance(self.pill_text()) + 24
        if not self.is_open:
            width += 20                                     # room for the stop button
        width = min(max(width, 78), CARD_W)
        top = self.composer_rect().bottom() + 6 if self.is_open else CLOUD_Y + 21
        return QRectF(CX - width / 2, top, width, 28)

    def stop_rect(self):
        if self.mode == 'idle':
            return QRectF()
        if self.is_open:
            r = self.composer_rect()
            size = 28
            return QRectF(r.right() - size - 6, r.center().y() - size / 2, size, size)
        r = self.pill_rect()
        return QRectF(r.right() - 26, r.center().y() - 12, 24, 24)

    def mic_rect(self):
        if not self.is_open:
            return QRectF()
        r = self.composer_rect()
        size = 28
        right = r.right() - 6 - size
        if self.mode != 'idle':
            right -= size + 2
        return QRectF(right, r.center().y() - size / 2, size, size)

    def notice_rect(self):
        if not self.notice:
            return QRectF()
        fm = QFontMetrics(theme.font(14, theme.QFont.Weight.Normal))
        box = fm.boundingRect(QRect(0, 0, CARD_W - 32, 2000), int(Qt.TextFlag.TextWordWrap), self.notice)
        width, height = min(CARD_W, max(116, box.width() + 32)), min(box.height() + 20, 166)
        anchor = self.pill_rect().bottom() + 6 if self.mode != 'idle' else (
            self.composer_rect().bottom() + 6 if self.is_open else CLOUD_Y + 21)
        return QRectF(CX - width / 2, anchor, width, height)

    def _layout(self):
        r = self.composer_rect()
        right_pad = r.right() - self.mic_rect().left() + 8 if self.is_open else 60
        height = LINE_H
        self.close_button.move(round(r.left()) - 7, round(r.top()) - 7)
        left = 18
        self.editor.setGeometry(int(r.x() + left), round(r.center().y() - height / 2),
                                int(r.width() - left - right_pad), int(height) + 2)
        self._fit_on_screen()
        self._remask()
        self.update()

    def _fit_on_screen(self):
        """Keep the visible panel in bounds without changing the saved cloud position."""
        if self._anchor is None or self._drag_from is not None:
            return
        screen = QGuiApplication.screenAt(self._anchor + QPoint(int(CX), CLOUD_Y))
        if not screen:
            return
        area = screen.availableGeometry().adjusted(9, 9, -9, -9)
        rect = self.composer_rect() if self.is_open else self.cloud_rect().united(self.badge_rect())
        rect = rect.united(self.pill_rect()).united(self.notice_rect()).toAlignedRect()
        x = max(area.left() - rect.left(), min(self._anchor.x(), area.right() - rect.right()))
        y = max(area.top() - rect.top(), min(self._anchor.y(), area.bottom() - rect.bottom()))
        if self.pos() != QPoint(x, y):
            self.move(x, y)

    def _remask(self):
        region = QRegion()
        if self._t > 0.02:
            region += QRegion(self.capsule_rect().adjusted(-9, -9, 9, 9).toAlignedRect())
        if self._t < 0.98 and (self.show_cloud or self.mode != 'idle'):
            region += QRegion(self.cloud_rect().adjusted(-15, -13, 15, 13).toAlignedRect())
        for rect in (self.pill_rect(), self.notice_rect()):
            if not rect.isEmpty():
                region += QRegion(rect.adjusted(-10, -10, 10, 10).toAlignedRect())
        self.setMask(region if not region.isEmpty() else QRegion(0, 0, 1, 1))

    # ---- state ------------------------------------------------------------
    def _set_t(self, value):
        self._t = float(value)
        visible = self._t > 0.9 and self.is_open
        first_frame = visible and self.editor.isHidden()
        self.editor.setVisible(visible)
        if first_frame:
            self.activateWindow()
            self.editor.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.close_button.setVisible(visible)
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

    def _animate(self, target):
        self._anim.stop()
        # Reopening before the first closing frame emits no valueChanged at t=1.
        if self.calm or self._t == target:
            self._set_t(target)
            return
        self._anim.setStartValue(self._t)
        self._anim.setEndValue(float(target))
        self._anim.setDuration(110 if target else 100)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic if target else QEasingCurve.Type.InOutCubic)
        self._anim.start()

    def _sync_visibility(self):
        visible = self.show_cloud or self.is_open or self.mode != 'idle' or bool(self.notice)
        self.setVisible(visible and not self._dismissed)

    def dismiss(self):
        """Hide all floating UI until explicitly reopened, even if a worker finishes late."""
        self._dismissed = True
        self.close_composer()
        self.show_notice('')

    def restore(self):
        self._dismissed = False
        self._sync_visibility()

    def open_composer(self):
        self._dismissed = False
        self.is_open, self._hist_i = True, -1
        self._layout()
        self.show()
        self.raise_()
        self.activateWindow()
        self._animate(1.0)
        if self.editor.isVisible():
            self.editor.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self._sync_tick()
        self.composer_opened.emit()

    def close_composer(self):
        self.is_open = False
        self.editor.hide()
        self.close_button.hide()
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
        self._sync_visibility()

    def set_status(self, text):
        self.status = text
        self._layout()

    def set_queued(self, count):
        self.queued = count
        self._layout()

    def set_level(self, level):
        self.level = level

    def show_notice(self, text, seconds=14):
        self.notice = '' if self._dismissed else t(text.strip())
        self._notice_timer.stop()
        if self.notice and seconds:
            self._notice_timer.start(int(seconds * 1000))
        self._layout()
        self._sync_visibility()

    def _sync_tick(self):
        busy = self.isVisible() and not self.calm and self.mode != 'idle'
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
        self._phase += 0.11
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
        if pos and any(s.availableGeometry().contains(QPoint(pos[0] + W // 2, pos[1] + CLOUD_Y))
                       for s in QGuiApplication.screens()):
            self._anchor = QPoint(*pos)
        else:
            area = QGuiApplication.primaryScreen().availableGeometry()
            self._anchor = QPoint(area.center().x() - W // 2, area.top() + 10)
        self._fit_on_screen()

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
            self.update()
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
        self.update()
        if self._dragged:
            self._anchor = self.pos()
            self._fit_on_screen()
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
        """Tinted glass. Keep the reading area denser than the edges, without sampling the desktop."""
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        light = theme.GLASS_BOTTOM.lightness() > 128
        # Pale glass on a white page (a browser's toolbar) all but vanished: its shadow has to carry it there.
        for width, alpha in ((12, 13), (7, 22), (3, 34)) if light else ((12, 6), (7, 10), (3, 16)):
            p.strokePath(path.translated(0, 2), QPen(QColor(28, 8, 32, alpha), width))

        tint = QColor(theme.GLASS_BOTTOM)
        frost = QColor(theme.GLASS_TOP)
        dense = rect.height() > COMPOSER_H
        if theme.SOLID:
            tint.setAlpha(255)
            frost.setAlpha(255)
        else:
            tint.setAlpha(225 if dense else 202 if light else 218)
            frost.setAlpha(238 if dense else 220)
        body = QLinearGradient(0, rect.top(), 0, rect.bottom())
        body.setColorAt(0, frost.lighter(105))
        body.setColorAt(.44, frost)
        body.setColorAt(.86, tint)
        body.setColorAt(1, frost)
        p.fillPath(path, body)

        # A diagonal reflection follows the capsule as it opens. Keep the centre clear for type.
        if not theme.SOLID:
            sheen = QLinearGradient(rect.topLeft(), rect.bottomRight())
            for at, alpha in ((0, 95), (.18, 12), (.60, 0), (.82, 60), (1, 5)):
                sheen.setColorAt(at, QColor(255, 255, 255, alpha if light else alpha // 3))
            p.fillPath(path, sheen)
        edge = QLinearGradient(0, rect.top(), 0, rect.bottom())
        if light:
            # A white top edge is invisible on white. The light look gets its rim colour all the way round.
            edge.setColorAt(0, QColor(*theme.RIM, 150))
            edge.setColorAt(.45, QColor(*theme.RIM, 125))
            edge.setColorAt(1, theme.accent(245) if focus else QColor(*theme.RIM, 175))
        else:
            edge.setColorAt(0, QColor(255, 255, 255, 244))
            edge.setColorAt(.45, QColor(255, 255, 255, 120))
            edge.setColorAt(1, theme.accent(235) if focus else QColor(*theme.RIM, 130))
        p.strokePath(path, QPen(edge, 1.5 if light else 1.25 if focus else 1))
        inset = QPainterPath()
        inset.addRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), radius - 1.5, radius - 1.5)
        p.strokePath(inset, QPen(QColor(255, 255, 255, 108 if light else 42), .85))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        t = self._t

        notice = self.notice_rect()
        if not notice.isEmpty():
            self._glass(p, notice, 14, False)
            p.setPen(theme.TEXT)
            p.setFont(theme.font(14, theme.QFont.Weight.Normal))
            p.drawText(notice.adjusted(16, 10, -16, -10),
                       int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignVCenter), self.notice)

        pill = self.pill_rect()
        if not pill.isEmpty():
            self._glass(p, pill, 14, False)
            p.setPen(theme.TEXT_DIM)
            p.setFont(theme.font(12))
            room = pill.adjusted(12, 0, -12 if self.is_open else -30, 0)
            text = QFontMetrics(p.font()).elidedText(self.pill_text(), Qt.TextElideMode.ElideRight, int(room.width()))
            p.drawText(room, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter), text)
            if not self.is_open:
                stop = self.stop_rect()
                art.paint_stop(p, stop.center().x(), stop.center().y(), 17, self._hover == 'stop')

        if t > 0.02:
            rect = self.capsule_rect()
            p.setOpacity(min(1.0, t * 1.7))
            self._glass(p, rect, min(rect.height() / 2, 21), self.editor.hasFocus() or t < 1)
            p.setOpacity(max(0.0, (t - 0.75) * 4))
            mic = self.mic_rect()
            if not mic.isEmpty():
                if self._hover == 'mic' or self.mode == 'listening':
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(160, 42, 93, 26) if theme.NAME == 'rose' else QColor(255, 255, 255, 34))
                    p.drawEllipse(mic)
                listening = self.mode == 'listening'
                art.paint_mic(p, mic.center().x(), mic.center().y(), mic.width() * 0.55,
                              QColor(theme.PINK_DEEP if theme.NAME == 'rose' else theme.PINK_SOFT) if listening else theme.TEXT,
                              self._shown_level if listening else None)
            if self.mode != 'idle':
                stop = self.stop_rect()
                art.paint_stop(p, stop.center().x(), stop.center().y(), stop.width() - 7, self._hover == 'stop')
            p.setOpacity(1.0)

        if t < 0.98 and (self.show_cloud or self.mode != 'idle'):
            size = self.cloud_rect().width() * (0.95 if self._press == 'cloud' else 1.04 if self._hover == 'cloud' else 1)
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
