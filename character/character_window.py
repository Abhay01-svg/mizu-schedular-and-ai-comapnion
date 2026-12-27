from pathlib import Path
from PySide6.QtCore import Qt, QPropertyAnimation, QEasingCurve, QRect, QTimer, Signal, QPoint
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout, QApplication, QMenu


IDLE_PHRASES = [
    "Hi! I'm MIZU. I'll help you stay on track ✨",
    "Remember to take a gentle sip of water! 💧",
    "You're doing great today—one step at a time.",
    "Need anything? Double-click me to open the dashboard.",
]


class CharacterWindow(QWidget):
    """Floating 2D anime MIZU companion. Transparent background; motion handled by Qt."""

    position_changed = Signal(int, int)
    dashboard_requested = Signal()
    navigate_requested = Signal(str)

    def __init__(self, image_path: Path):
        self._always_on_top = True
        self._animate = True
        self._position_mode = "bottom_right"
        self._custom_pos = None
        self._drag_offset = None
        self._idle_index = 0
        self._reminder_mode = False

        super().__init__(None, self._build_flags())
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(290, 420)

        self.image_path = Path(image_path)
        self.reminder_id = None
        self._base_y = 0
        self._bob_up = False
        self._exiting = False

        self.message = QLabel(IDLE_PHRASES[0])
        self.message.setWordWrap(True)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setStyleSheet("""
            QLabel {
                background: rgba(255, 255, 255, 248);
                color: #1f3352;
                border: 2px solid #b6dcf8;
                border-radius: 18px;
                padding: 10px 13px;
                font-size: 13px;
                font-weight: 600;
            }
        """)

        self.image = QLabel()
        pixmap = QPixmap(str(image_path))
        if not pixmap.isNull():
            self.image.setPixmap(pixmap.scaled(
                245, 300,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setStyleSheet("background: transparent;")
        self.image.setCursor(Qt.CursorShape.OpenHandCursor)

        self.complete_btn = QPushButton("✓  Done")
        self.snooze_btn = QPushButton("◷  Snooze 10m")
        self.dismiss_btn = QPushButton("✕")
        self.hide_btn = QPushButton("Hide")

        btn_style = """
            QPushButton {
                background: #e6f4ff;
                color: #1f3a5f;
                border: 1px solid #b5d9f5;
                border-radius: 10px;
                padding: 7px 10px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover { background: #cfeaff; }
        """
        for button in (self.complete_btn, self.snooze_btn, self.dismiss_btn, self.hide_btn):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet(btn_style)
        self.dismiss_btn.setMaximumWidth(40)

        self.reminder_actions = QWidget()
        actions_layout = QHBoxLayout(self.reminder_actions)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(6)
        actions_layout.addWidget(self.complete_btn, 2)
        actions_layout.addWidget(self.snooze_btn, 3)
        actions_layout.addWidget(self.dismiss_btn, 1)

        self.idle_actions = QWidget()
        idle_layout = QHBoxLayout(self.idle_actions)
        idle_layout.setContentsMargins(36, 0, 36, 0)
        idle_layout.addWidget(self.hide_btn)
        self.idle_actions.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)
        layout.addWidget(self.message)
        layout.addWidget(self.image, 1)
        layout.addWidget(self.reminder_actions)
        layout.addWidget(self.idle_actions)

        self.animation = QPropertyAnimation(self, b"geometry", self)
        self.animation.setDuration(480)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.finished.connect(self._animation_finished)

        self.bob_timer = QTimer(self)
        self.bob_timer.setInterval(900)
        self.bob_timer.timeout.connect(self._bob)

        self.complete_btn.clicked.connect(self._complete)
        self.snooze_btn.clicked.connect(self._snooze)
        self.dismiss_btn.clicked.connect(self._dismiss)
        self.hide_btn.clicked.connect(self.hide_companion)

        self.on_complete = None
        self.on_snooze = None
        self.on_dismiss = None

    def _build_flags(self):
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self._always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        return flags

    def apply_preferences(self, position_mode="bottom_right", custom_x=None, custom_y=None, animate=True, always_on_top=True):
        self._position_mode = position_mode or "bottom_right"
        self._custom_pos = (int(custom_x), int(custom_y)) if custom_x is not None and custom_y is not None else None
        self._animate = bool(animate)
        if not self._animate:
            self.bob_timer.stop()
        elif self.isVisible() and not self._exiting:
            self._base_y = self.y()
            self.bob_timer.start()

        was_visible = self.isVisible()
        if bool(always_on_top) != self._always_on_top:
            self._always_on_top = bool(always_on_top)
            self.setWindowFlags(self._build_flags())
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            if was_visible:
                self.show()

        if was_visible:
            target = self._target_geometry()
            if target is not None:
                self.setGeometry(target)
                self._base_y = target.y()

    def _target_geometry(self):
        screen_obj = QApplication.primaryScreen()
        if screen_obj is None:
            return None
        screen = screen_obj.availableGeometry()
        right_x = screen.right() - self.width() + 1
        if self._position_mode == "top_right":
            y = screen.top() + 18
            return QRect(right_x, y, self.width(), self.height())
        if self._position_mode == "middle_right":
            y = screen.top() + max(0, (screen.height() - self.height()) // 2)
            return QRect(right_x, y, self.width(), self.height())
        if self._position_mode == "custom" and self._custom_pos is not None:
            cx = max(screen.left(), min(screen.right() - self.width() + 1, self._custom_pos[0]))
            cy = max(screen.top(), min(screen.bottom() - self.height() + 1, self._custom_pos[1]))
            return QRect(cx, cy, self.width(), self.height())
        # Default: bottom_right
        end_y = screen.bottom() - self.height() + 1
        return QRect(right_x, end_y, self.width(), self.height())

    def show_reminder(self, reminder):
        self.reminder_id = reminder["id"]
        self._reminder_mode = True
        self.reminder_actions.show()
        self.idle_actions.hide()
        title = reminder.get("title", "Reminder")
        self.message.setText(f"Hey! 💙\n{title}")
        self._enter()

    def show_message(self, text: str):
        """Show a friendly companion message in idle mode."""
        self.reminder_id = None
        self._reminder_mode = False
        self.reminder_actions.hide()
        self.idle_actions.show()
        self.message.setText(text)
        if not self.isVisible():
            self._enter()
        else:
            self.raise_()

    def show_companion(self, message: str = None):
        if message:
            self.show_message(message)
            return
        if not self._reminder_mode:
            self.reminder_actions.hide()
            self.idle_actions.show()
        self._enter()

    def hide_companion(self):
        self._exit()

    def dismiss_active_view(self):
        self.reminder_id = None
        self._reminder_mode = False
        self._exit()

    def _enter(self):
        target = self._target_geometry()
        if target is None:
            self.show()
            return
        screen = QApplication.primaryScreen().availableGeometry()
        self._base_y = target.y()
        self._exiting = False
        self.bob_timer.stop()
        self.animation.stop()

        if self._animate:
            start = QRect(screen.right() + 8, target.y(), self.width(), self.height())
            self.setGeometry(start)
            self.show()
            self.raise_()
            self.animation.setStartValue(start)
            self.animation.setEndValue(target)
            self.animation.start()
        else:
            self.setGeometry(target)
            self.show()
            self.raise_()

    def _animation_finished(self):
        if self._exiting:
            self.hide()
            return
        if self.isVisible() and self._animate:
            self._base_y = self.y()
            self.bob_timer.start()

    def _bob(self):
        if self._exiting or not self._animate or self._drag_offset is not None:
            return
        self._bob_up = not self._bob_up
        self.move(self.x(), self._base_y + (-3 if self._bob_up else 0))

    def _exit(self):
        self.bob_timer.stop()
        screen_obj = QApplication.primaryScreen()
        if screen_obj is None or not self._animate:
            self.hide()
            return
        screen = screen_obj.availableGeometry()
        start = self.geometry()
        end = QRect(screen.right() + 8, start.y(), self.width(), self.height())
        self._exiting = True
        self.animation.stop()
        self.animation.setStartValue(start)
        self.animation.setEndValue(end)
        self.animation.start()

    def _complete(self):
        if self.on_complete and self.reminder_id is not None:
            self.on_complete(self.reminder_id)
        self._reminder_mode = False
        self._exit()

    def _snooze(self):
        if self.on_snooze and self.reminder_id is not None:
            self.on_snooze(self.reminder_id)
        self._reminder_mode = False
        self._exit()

    def _dismiss(self):
        if self.on_dismiss and self.reminder_id is not None:
            self.on_dismiss(self.reminder_id)
        self._reminder_mode = False
        self._exit()

    # Friendly dragging & click interactions
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.image.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            pos = event.globalPosition().toPoint() - self._drag_offset
            self.move(pos)
            self._base_y = pos.y()
            event.accept()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag_offset is not None:
            self._drag_offset = None
            self.image.setCursor(Qt.CursorShape.OpenHandCursor)
            self._position_mode = "custom"
            self._custom_pos = (self.x(), self.y())
            self.position_changed.emit(self.x(), self.y())
            event.accept()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.dashboard_requested.emit()
            event.accept()
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        act_chat = menu.addAction("??  Chat with MIZU")
        act_rem = menu.addAction("?  Reminders")
        act_alarm = menu.addAction("?  Alarms")
        act_cd = menu.addAction("?  Countdowns")
        menu.addSeparator()
        act_dash = menu.addAction("?  Open Dashboard")
        act_hide = menu.addAction("Hide MIZU")
        chosen = menu.exec(event.globalPos())
        if chosen == act_chat:
            self.navigate_requested.emit("character")
        elif chosen == act_rem:
            self.navigate_requested.emit("reminders")
        elif chosen == act_alarm:
            self.navigate_requested.emit("alarms")
        elif chosen == act_cd:
            self.navigate_requested.emit("countdowns")
        elif chosen == act_dash:
            self.dashboard_requested.emit()
        elif chosen == act_hide:
            self.hide_companion()

    def _load_expression_map(self, base_image_path):
        from pathlib import Path
        from PySide6.QtGui import QPixmap
        from PySide6.QtCore import Qt

        folder = Path(base_image_path).parent
        mapping = {
            "neutral": Path(base_image_path),
            "happy": folder / "mizu_happy.png",
            "thinking": folder / "mizu_thinking.png",
            "listening": folder / "mizu_listening.png",
            "sad": folder / "mizu_sad.png",
            "sleepy": folder / "mizu_sleepy.png",
            "excited": folder / "mizu_excited.png",
            "angry": folder / "mizu_angry.png",
            "confused": folder / "mizu_confused.png",
        }
        cache = {}
        fallback = QPixmap(str(base_image_path))
        for mood, p in mapping.items():
            pix = QPixmap(str(p)) if p.exists() else fallback
            if pix.isNull():
                pix = fallback
            cache[mood] = pix.scaled(
                245, 300,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ) if not pix.isNull() else pix
        return cache

    def set_expression(self, mood: str = "neutral"):
        if not hasattr(self, "_expr_cache"):
            self._expr_cache = self._load_expression_map(self.image_path)
        pix = self._expr_cache.get(mood) or self._expr_cache.get("neutral")
        if pix is not None and not pix.isNull() and hasattr(self, "image"):
            self.image.setPixmap(pix)
            self.image.repaint()
