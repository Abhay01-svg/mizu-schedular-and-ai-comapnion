"""Pastel blue + white QSS theme tokens and stylesheet generator for MIZU."""

PALETTES = {
    "sky": {
        "bg": "#f3f8ff",
        "surface": "#ffffff",
        "sidebar": "#eaf3ff",
        "sidebar_active": "#cfe7ff",
        "primary": "#5aa9e6",
        "primary_hover": "#4294d6",
        "primary_pressed": "#317ec0",
        "primary_soft": "#e1f1ff",
        "primary_soft_hover": "#cce7ff",
        "primary_soft_pressed": "#b6dcff",
        "border": "#d4e5f7",
        "text": "#1f3352",
        "muted": "#667d9c",
        "success": "#2e856e",
        "success_bg": "#e6f6f0",
        "danger": "#c04d5c",
        "danger_bg": "#fdecef",
        "warn": "#a5691a",
        "warn_bg": "#fff6e5",
    },
    "ice": {
        "bg": "#f4fafd",
        "surface": "#ffffff",
        "sidebar": "#e6f4f9",
        "sidebar_active": "#c9e8f2",
        "primary": "#4ea8c5",
        "primary_hover": "#3891ad",
        "primary_pressed": "#2a7994",
        "primary_soft": "#dff2f7",
        "primary_soft_hover": "#c8e7f0",
        "primary_soft_pressed": "#b1dbe8",
        "border": "#cce4ec",
        "text": "#1d3847",
        "muted": "#5d7e8f",
        "success": "#2e856e",
        "success_bg": "#e6f6f0",
        "danger": "#c04d5c",
        "danger_bg": "#fdecef",
        "warn": "#a5691a",
        "warn_bg": "#fff6e5",
    },
    "periwinkle": {
        "bg": "#f5f6ff",
        "surface": "#ffffff",
        "sidebar": "#ecefff",
        "sidebar_active": "#d6ddff",
        "primary": "#6e86e8",
        "primary_hover": "#5870d4",
        "primary_pressed": "#445bbd",
        "primary_soft": "#e5e9ff",
        "primary_soft_hover": "#d3dbff",
        "primary_soft_pressed": "#bec9ff",
        "border": "#d6dcf5",
        "text": "#242c54",
        "muted": "#687199",
        "success": "#2e856e",
        "success_bg": "#e6f6f0",
        "danger": "#c04d5c",
        "danger_bg": "#fdecef",
        "warn": "#a5691a",
        "warn_bg": "#fff6e5",
    },
}


def build_stylesheet(accent: str = "sky", compact: bool = False) -> str:
    p = PALETTES.get(accent, PALETTES["sky"])
    pad_btn = "6px 12px" if compact else "8px 14px"
    min_h_btn = "24px" if compact else "28px"
    pad_input = "6px 9px" if compact else "8px 11px"
    nav_pad = "8px 12px" if compact else "10px 14px"

    return f"""
        QMainWindow, QWidget#ContentArea {{
            background: {p["bg"]};
            color: {p["text"]};
            font-family: "Segoe UI", "Inter", sans-serif;
            font-size: 13px;
        }}
        QWidget {{
            color: {p["text"]};
            font-family: "Segoe UI", "Inter", sans-serif;
        }}
        QFrame#Sidebar {{
            background: {p["sidebar"]};
            border-right: 1px solid {p["border"]};
        }}
        QPushButton#NavButton {{
            background: transparent;
            color: {p["text"]};
            border: 1px solid transparent;
            border-radius: 10px;
            padding: {nav_pad};
            min-height: 22px;
            text-align: left;
            font-size: 13px;
            font-weight: 600;
        }}
        QPushButton#NavButton:hover {{
            background: {p["primary_soft"]};
        }}
        QPushButton#NavButton:pressed {{
            background: {p["primary_soft_pressed"]};
        }}
        QPushButton#NavButton:checked {{
            background: {p["sidebar_active"]};
            border: 1px solid {p["border"]};
            color: {p["text"]};
            font-weight: 700;
        }}
        QFrame#Card, QFrame#StatCard {{
            background: {p["surface"]};
            border: 1px solid {p["border"]};
            border-radius: 14px;
        }}
        QLabel#PageTitle {{
            font-size: 22px;
            font-weight: 800;
            color: {p["text"]};
        }}
        QLabel#SectionTitle {{
            font-size: 14px;
            font-weight: 700;
            color: {p["text"]};
        }}
        QLabel#Muted {{
            color: {p["muted"]};
            font-size: 12px;
        }}
        QLabel#BadgeLocal {{
            background: {p["success_bg"]};
            color: {p["success"]};
            border-radius: 9px;
            padding: 4px 10px;
            font-size: 11px;
            font-weight: 700;
        }}
        QLabel#StatValue {{
            font-size: 26px;
            font-weight: 800;
            color: {p["primary_hover"]};
        }}
        QLabel#StatLabel {{
            font-size: 12px;
            font-weight: 600;
            color: {p["muted"]};
        }}
        QLineEdit, QDateTimeEdit, QTimeEdit, QDateEdit, QSpinBox, QComboBox, QTextEdit {{
            background: {p["surface"]};
            color: {p["text"]};
            border: 1px solid {p["border"]};
            border-radius: 9px;
            padding: {pad_input};
            selection-background-color: {p["sidebar_active"]};
        }}
        QLineEdit:focus, QDateTimeEdit:focus, QTimeEdit:focus, QDateEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus {{
            border: 1px solid {p["primary"]};
        }}
        QPushButton {{
            background: {p["primary_soft"]};
            color: {p["text"]};
            border: 1px solid {p["border"]};
            border-radius: 10px;
            padding: {pad_btn};
            min-height: {min_h_btn};
            font-size: 13px;
            font-weight: 600;
        }}
        QPushButton:hover {{
            background: {p["primary_soft_hover"]};
        }}
        QPushButton:pressed {{
            background: {p["primary_soft_pressed"]};
        }}
        QPushButton:disabled {{
            background: #eef3f8;
            color: #93a4ba;
            border: 1px solid #dde6f0;
        }}
        QPushButton#PrimaryButton {{
            background: {p["primary"]};
            color: #ffffff;
            border: 1px solid {p["primary"]};
        }}
        QPushButton#PrimaryButton:hover {{
            background: {p["primary_hover"]};
        }}
        QPushButton#PrimaryButton:pressed {{
            background: {p["primary_pressed"]};
        }}
        QPushButton#PrimaryButton:disabled {{
            background: #b9d7ef;
            border: 1px solid #b9d7ef;
            color: #f4f8fc;
        }}
        QPushButton#DangerButton {{
            background: {p["danger_bg"]};
            color: {p["danger"]};
            border: 1px solid #f4cfd5;
        }}
        QPushButton#DangerButton:hover {{
            background: #fbdce2;
        }}
        QPushButton#DangerButton:pressed {{
            background: #f5c6cf;
        }}
        QTableWidget {{
            background: {p["surface"]};
            border: 1px solid {p["border"]};
            border-radius: 10px;
            gridline-color: #edf3fa;
            alternate-background-color: #f8fbff;
            selection-background-color: {p["sidebar_active"]};
            selection-color: {p["text"]};
        }}
        QHeaderView::section {{
            background: {p["sidebar"]};
            color: {p["text"]};
            border: 0;
            border-bottom: 1px solid {p["border"]};
            padding: 8px 10px;
            font-weight: 700;
            font-size: 12px;
        }}
        QGroupBox {{
            background: {p["surface"]};
            border: 1px solid {p["border"]};
            border-radius: 12px;
            margin-top: 10px;
            padding: 12px;
            font-weight: 700;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            left: 12px;
            padding: 0 6px;
            color: {p["text"]};
        }}
        QSlider::groove:horizontal {{
            height: 6px;
            background: {p["border"]};
            border-radius: 3px;
        }}
        QSlider::sub-page:horizontal {{
            background: {p["primary"]};
            border-radius: 3px;
        }}
        QSlider::handle:horizontal {{
            background: {p["primary_hover"]};
            width: 16px;
            height: 16px;
            margin: -5px 0;
            border-radius: 8px;
        }}
        QTabWidget::pane {{
            border: 1px solid {p["border"]};
            border-radius: 10px;
            background: {p["surface"]};
        }}
        QTabBar::tab {{
            background: {p["sidebar"]};
            color: {p["text"]};
            border: 1px solid {p["border"]};
            border-bottom: none;
            border-top-left-radius: 8px;
            border-top-right-radius: 8px;
            padding: 7px 14px;
            margin-right: 4px;
            font-weight: 600;
        }}
        QTabBar::tab:selected {{
            background: {p["surface"]};
            font-weight: 700;
        }}
        QCalendarWidget QWidget {{
            background: {p["surface"]};
            alternate-background-color: {p["bg"]};
        }}
        QCalendarWidget QWidget#qt_calendar_navigationbar {{
            background: {p["sidebar"]};
            border-bottom: 1px solid {p["border"]};
            padding: 4px;
        }}
        QCalendarWidget QToolButton {{
            color: {p["text"]};
            font-weight: 700;
            background: transparent;
            border-radius: 6px;
            padding: 4px 8px;
        }}
        QCalendarWidget QToolButton:hover {{
            background: {p["primary_soft"]};
        }}
        QScrollArea {{
            border: none;
            background: transparent;
        }}
        QStatusBar {{
            background: {p["sidebar"]};
            border-top: 1px solid {p["border"]};
            color: {p["muted"]};
            font-size: 11px;
        }}
    

""" + _SPINBOX_QSS

_SPINBOX_QSS = r"""
QSpinBox, QDoubleSpinBox, QTimeEdit, QDateEdit, QDateTimeEdit {
    padding-right: 28px;
    padding-left: 10px;
    min-height: 32px;
    border: 1px solid #C9D8F5;
    border-radius: 10px;
    background: #FFFFFF;
}
QSpinBox:hover, QDoubleSpinBox:hover, QTimeEdit:hover, QDateEdit:hover, QDateTimeEdit:hover {
    border: 1px solid #8FB2F2;
}
QSpinBox:focus, QDoubleSpinBox:focus, QTimeEdit:focus, QDateEdit:focus, QDateTimeEdit:focus {
    border: 1.5px solid #4F7DF3;
}
QSpinBox::up-button, QDoubleSpinBox::up-button, QTimeEdit::up-button, QDateEdit::up-button, QDateTimeEdit::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 24px;
    border: none;
    border-left: 1px solid #E1EBFA;
    border-bottom: 1px solid #E1EBFA;
    border-top-right-radius: 9px;
    background: #F2F6FF;
}
QSpinBox::down-button, QDoubleSpinBox::down-button, QTimeEdit::down-button, QDateEdit::down-button, QDateTimeEdit::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 24px;
    border: none;
    border-left: 1px solid #E1EBFA;
    border-bottom-right-radius: 9px;
    background: #F2F6FF;
}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QTimeEdit::up-button:hover, QDateEdit::up-button:hover, QDateTimeEdit::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover, QTimeEdit::down-button:hover, QDateEdit::down-button:hover, QDateTimeEdit::down-button:hover {
    background: #DCE8FF;
}
QSpinBox::up-button:pressed, QDoubleSpinBox::up-button:pressed, QTimeEdit::up-button:pressed, QDateEdit::up-button:pressed, QDateTimeEdit::up-button:pressed,
QSpinBox::down-button:pressed, QDoubleSpinBox::down-button:pressed, QTimeEdit::down-button:pressed, QDateEdit::down-button:pressed, QDateTimeEdit::down-button:pressed {
    background: #C4D9FF;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QTimeEdit::up-arrow, QDateEdit::up-arrow, QDateTimeEdit::up-arrow {
    image: url("C:/Users/abhay/Downloads/MIZU_Phase1_Build05_Updated/MIZU_Phase1_Build05/assets/icons/chevron_up.svg");
    width: 10px;
    height: 10px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QTimeEdit::down-arrow, QDateEdit::down-arrow, QDateTimeEdit::down-arrow {
    image: url("C:/Users/abhay/Downloads/MIZU_Phase1_Build05_Updated/MIZU_Phase1_Build05/assets/icons/chevron_down.svg");
    width: 10px;
    height: 10px;
}
"""
