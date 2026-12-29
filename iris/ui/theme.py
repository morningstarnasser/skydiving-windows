"""Colours, fonts and the stylesheet shared by Iris's windows."""
import ctypes
from PySide6.QtGui import QColor, QFont

# Light rose (default), blue and pink. apply() switches every colour below and rebuilds the stylesheet.
PALETTES = {
    'rose': {'accent': '#F697B9', 'soft': '#FFD6E5', 'deep': '#A43963', 'ink': '#752946',
             'cloud': ((255, 239, 246), (255, 193, 217), (245, 143, 183)), 'shadow': (113, 31, 67), 'halo': (249, 126, 172),
             'rim': (160, 65, 102), 'core': (246, 166, 200), 'glass_top': (255, 242, 248, 250), 'glass_bottom': (255, 212, 230, 249),
             'pill': (255, 220, 235, 248), 'text': (69, 24, 46), 'text_dim': (94, 34, 63), 'on_accent': '#2A0A1C'},
    'blue': {'accent': '#3D9BFF', 'soft': '#8CCBFF', 'deep': '#1F6FE5', 'ink': '#123E9C',
             'cloud': ((222, 240, 255), (98, 178, 255), (38, 112, 236)), 'shadow': (18, 58, 150), 'halo': (110, 180, 255),
             'rim': (214, 232, 255), 'core': (132, 150, 236), 'glass_top': (60, 68, 132, 236), 'glass_bottom': (34, 38, 96, 240),
             'pill': (88, 96, 168, 228), 'text': (244, 248, 255), 'text_dim': (232, 238, 255, 190), 'on_accent': '#061A3A'},
    'pink': {'accent': '#FF5FA2', 'soft': '#FF8FC0', 'deep': '#E8388A', 'ink': '#A0205F',
             'cloud': ((255, 200, 224), (255, 104, 170), (226, 52, 136)), 'shadow': (150, 20, 90), 'halo': (255, 120, 180),
             'rim': (255, 214, 232), 'core': (214, 132, 196), 'glass_top': (92, 44, 98, 236), 'glass_bottom': (58, 24, 70, 240),
             'pill': (112, 58, 116, 228), 'text': (255, 244, 250), 'text_dim': (255, 236, 246, 190), 'on_accent': '#2A0A1C'},
}
# The stylesheet is written in the pink plum tones; for blue every tone is swapped for its navy counterpart.
_TO_BLUE = {'#241028': '#131A33', '#321838': '#1B2444', '#4B2A52': '#2D3A66', '#1C0C20': '#0E142B', '#46244D': '#27335F',
            '#5E3566': '#3B4A80', '#55305D': '#324173', '#3A1D40': '#1E2850', '#33193A': '#1A2346', '#2A1230': '#162040',
            '#2E1634': '#1A2548', '#D9B8CC': '#B8C6E6', '#E8CFE0': '#D2DCF2', '#F4C6DD': '#C6DBFF', '#8E7389': '#7482A8',
            '#7A5683': '#5669A0', '#63406B': '#43528A', '#FFC2DC': '#C2E0FF', '#FFF4FA': '#F4F8FF', '#2A0A1C': '#061A3A'}
NAME = 'rose'
PINK = PINK_SOFT = PINK_DEEP = MAGENTA = ''           # accent colours of the active look (names kept from the first design)
CLOUD = SHADOW = HALO = RIM = CORE = ()
GLASS_TOP = GLASS_BOTTOM = PILL = TEXT = TEXT_DIM = None
BG, CARD, LINE, QSS = '', '', '', ''


def accent(alpha=255):
    c = QColor(PINK)
    c.setAlpha(alpha)
    return c


def overlay_plate(alpha):
    """Keep the plate behind light annotations dark on every theme."""
    color = QColor(TEXT if GLASS_BOTTOM.lightness() > 128 else GLASS_BOTTOM)
    color.setAlpha(alpha)
    return color


def _solid_surfaces():
    """Respect the Windows transparency preference without polling it during painting."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as key:
            return not winreg.QueryValueEx(key, 'EnableTransparency')[0]
    except OSError:
        return False


def apply(name='rose'):
    """Switch the look. Windows opened afterwards use it; the panel repaints with it at once."""
    global SOLID, NAME, PINK, PINK_SOFT, PINK_DEEP, MAGENTA, CLOUD, SHADOW, HALO, RIM, CORE
    global GLASS_TOP, GLASS_BOTTOM, PILL, TEXT, TEXT_DIM, BG, CARD, LINE, QSS
    NAME = name if name in PALETTES else 'rose'
    SOLID = _solid_surfaces()
    look = PALETTES[NAME]
    PINK, PINK_SOFT, PINK_DEEP, MAGENTA = look['accent'], look['soft'], look['deep'], look['ink']
    CLOUD, SHADOW, HALO, RIM, CORE = look['cloud'], look['shadow'], look['halo'], look['rim'], look['core']
    GLASS_TOP, GLASS_BOTTOM, PILL = QColor(*look['glass_top']), QColor(*look['glass_bottom']), QColor(*look['pill'])
    TEXT, TEXT_DIM = QColor(*look['text']), QColor(*look['text_dim'])
    BG, CARD, LINE = '#241028', '#321838', '#4B2A52'
    sheet = _QSS.replace('{PINK_SOFT}', '#FF8FC0').replace('{PINK}', '#FF5FA2').replace('{BG}', BG).replace('{CARD}', CARD).replace('{LINE}', LINE)
    if NAME == 'blue':
        for plum, navy in _TO_BLUE.items():
            sheet = sheet.replace(plum, navy)
    QSS = sheet.replace('#FF8FC0', look['soft']).replace('#FF5FA2', look['accent'])

    if NAME == 'rose' and not SOLID:
        QSS += _ROSE_GLASS


def font(px, weight=QFont.Weight.Medium):
    f = QFont()
    f.setFamilies(['Segoe UI Variable Display', 'Segoe UI Variable Text', 'Segoe UI'])
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def reduced_motion():
    """True when Windows has 'Animation effects' switched off."""
    on = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)
    return not on.value


_ROSE_GLASS = '''
QWidget#settingsPage {
    background: qradialgradient(cx:0.92, cy:0.06, radius:1.08, fx:0.92, fy:0.06,
        stop:0 #663050, stop:0.56 #351C40, stop:1 #20142C);
}
QFrame#card {
    background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(255,235,249,32),stop:0.48 rgba(255,220,249,14),stop:1 rgba(45,18,53,68));
    border: 1px solid rgba(255,218,242,44); border-top-color: rgba(255,241,249,83); border-radius: 16px;
}
QFrame#card QLabel#dim { color: #ECD3E3; }
QListWidget#nav { background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #301A35,stop:1 #1B1021);
    border-right: 1px solid rgba(255,230,250,26); }
QListWidget#nav::item:selected, QPushButton#primary {
    background: qlineargradient(x1:0,y1:0,x2:0.2,y2:1,stop:0 #FFD9EA,stop:1 #F697B9); color: #351126;
}
QFrame#card QComboBox, QFrame#card QLineEdit, QFrame#card QSpinBox, QFrame#card QPlainTextEdit {
    background: rgba(30,9,33,128); border-color: rgba(255,221,243,60);
}
QFrame#card QComboBox:focus, QFrame#card QLineEdit:focus, QFrame#card QSpinBox:focus,
QFrame#card QPlainTextEdit:focus { border-color: #F697B9; }
QFrame#card QRadioButton::indicator:checked { width: 12px; height: 12px; border-radius: 10px; background: #F697B9; border: 4px solid #512040; }
'''

_QSS = '''
QWidget { background: {BG}; color: #FFF4FA; font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 14px; }
QLabel { background: transparent; }
QLabel#h1 { font-size: 26px; font-weight: 600; }
QLabel#h2 { font-size: 17px; font-weight: 600; }
QLabel#dim { color: #D9B8CC; }
QLabel#ok { color: #7CE0A3; }
QLabel#bad { color: #FFB0B8; }
QFrame#card { background: {CARD}; border: 1px solid {LINE}; border-radius: 14px; }
QFrame#card QWidget { background: transparent; }
QListWidget#nav { background: #1C0C20; border: none; outline: none; padding: 10px 8px; font-size: 14px; }
QListWidget#nav::item { padding: 9px 12px; border-radius: 9px; margin: 1px 0; color: #E8CFE0; }
QListWidget#nav::item:hover { background: #2E1634; }
QListWidget#nav::item:selected { background: {PINK}; color: #2A0A1C; font-weight: 600; }
QPushButton { background: #46244D; border: 1px solid #5E3566; border-radius: 10px; padding: 8px 16px; }
QPushButton:hover { background: #55305D; }
QPushButton:pressed { background: #3A1D40; }
QPushButton:focus { border: 2px solid {PINK_SOFT}; padding: 7px 15px; }
QPushButton:disabled { color: #8E7389; background: #33193A; }
QPushButton#primary { background: {PINK}; border: none; color: #2A0A1C; font-weight: 600; }
QPushButton#primary:hover { background: {PINK_SOFT}; }
QPushButton#primary:focus { border: 2px solid #FFFFFF; }
QPushButton#ghost { background: transparent; border: none; color: #F4C6DD; text-align: left; padding: 6px 2px; }
QPushButton#ghost:hover { color: #FFFFFF; }
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox { background: #1C0C20; border: 1px solid {LINE};
    border-radius: 9px; padding: 7px 10px; selection-background-color: {PINK}; selection-color: #2A0A1C; }
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus { border: 2px solid {PINK}; padding: 6px 9px; }
QFrame#card QMenu#routeMenu { background: #2A1230; border: 1px solid #63406B; padding: 5px; }
QMenu#routeMenu::item { padding: 5px 26px; border-radius: 5px; }
QMenu#routeMenu::item:selected { background: {PINK}; color: #2A0A1C; }
QMenu#routeMenu::separator { height: 1px; background: #63406B; margin: 4px 8px; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox QAbstractItemView { background: #2A1230; border: 1px solid {LINE}; selection-background-color: {PINK}; selection-color: #2A0A1C; }
QCheckBox, QRadioButton { background: transparent; spacing: 10px; padding: 4px 0; }
QCheckBox::indicator { width: 38px; height: 22px; border-radius: 11px; background: #4B2A52; border: 1px solid #63406B; }
QCheckBox::indicator:checked { background: {PINK}; border: 1px solid {PINK}; }
QCheckBox:focus, QRadioButton:focus { color: #FFFFFF; text-decoration: underline; }
QRadioButton::indicator { width: 18px; height: 18px; border-radius: 10px; background: #1C0C20; border: 2px solid #7A5683; }
QRadioButton::indicator:checked { background: {PINK}; border: 2px solid #FFC2DC; }
QRadioButton:disabled { color: #8E7389; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: transparent; padding: 8px 16px; color: #D9B8CC; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: #FFFFFF; border-bottom: 2px solid {PINK}; }
QTableWidget { background: #1C0C20; border: 1px solid {LINE}; border-radius: 9px; gridline-color: #33193A; }
QHeaderView::section { background: #2A1230; border: none; padding: 6px 8px; color: #D9B8CC; }
QScrollBar:vertical { background: {BG}; width: 10px; border: none; }
QScrollBar::handle:vertical { background: #5E3566; border-radius: 5px; min-height: 28px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollArea { border: none; }
'''

apply('rose')
