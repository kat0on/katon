"""Katon - auto clicker and macro tool with a liquid-glass interface (Windows)."""
import sys, os, json, time, threading, ctypes, shutil
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QPoint, QPointF, QRectF, Signal, QObject
from PySide6.QtGui import (QColor, QPainter, QPainterPath, QPixmap, QLinearGradient,
                           QRadialGradient, QPen, QFont, QIcon, QBrush)
from PySide6.QtWidgets import (QApplication, QWidget, QFrame, QLabel, QPushButton, QVBoxLayout,
                               QHBoxLayout, QStackedWidget, QSlider, QSpinBox, QComboBox,
                               QLineEdit, QScrollArea, QDialog, QFileDialog, QMessageBox,
                               QButtonGroup, QSizeGrip)

APP = "Katon"
VERSION = "3.1.0"
IS_WIN = os.name == "nt"
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ASSETS = BASE / "assets"
ROOT = Path(os.getenv("APPDATA", str(Path.home()))) / "Katon"
ROOT.mkdir(parents=True, exist_ok=True)
CONFIG = ROOT / "settings.json"
MACROS = ROOT / "macros.json"

ACCENTS = {"Violet": "#8b4dff", "Rose": "#ff5fa2", "Aqua": "#2ec8ff", "Mint": "#2fe3a1", "Amber": "#ffb340"}
DEFAULTS = {
    "background": "", "accent": "Violet", "glass": 55, "dim": 47,
    "clicker": {"cps": 100, "button": "left", "mode": "Toggle", "fixed": False, "x": 0, "y": 0, "limit": 0},
}
ST = {"accent": QColor(ACCENTS["Violet"]), "glass": 55}

# --------------------------------------------------------------------------- input (Windows)
VK = {"enter": 0x0D, "return": 0x0D, "space": 0x20, "tab": 0x09, "esc": 0x1B, "escape": 0x1B,
      "shift": 0x10, "ctrl": 0x11, "control": 0x11, "alt": 0x12, "backspace": 0x08, "delete": 0x2E,
      "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
      "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27}
for _i in range(1, 13):
    VK["f%d" % _i] = 0x6F + _i
EXTENDED = {0x26, 0x28, 0x25, 0x27, 0x24, 0x23, 0x21, 0x22, 0x2D, 0x2E}
BUTTON_NAMES = [("left", "Left"), ("right", "Right"), ("middle", "Middle"),
                ("back", "Mouse 4"), ("forward", "Mouse 5")]
VK_LABELS = {}
for _n, _v in VK.items():
    VK_LABELS.setdefault(_v, _n.title() if len(_n) > 3 else _n.upper() if _n[0] == "f" else _n.title())
VK_LABELS.update({0x04: "Mouse 3", 0x05: "Mouse 4", 0x06: "Mouse 5"})
RESERVED_VK = {0x01, 0x02, 0x03, 0x75, 0x77}      # left/right click, cancel, F6, F8


def vk_label(vk):
    if vk in VK_LABELS:
        return VK_LABELS[vk]
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    return "Key 0x%02X" % vk


if IS_WIN:
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    user32.VkKeyScanW.restype = ctypes.c_short
    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]

    INPUT_SIZE = ctypes.sizeof(INPUT)
    user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    user32.SendInput.restype = wintypes.UINT
    kernel32.CreateWaitableTimerExW.restype = ctypes.c_void_p
    kernel32.CreateWaitableTimerExW.argtypes = (ctypes.c_void_p, ctypes.c_wchar_p, wintypes.DWORD, wintypes.DWORD)
    kernel32.SetWaitableTimer.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_longlong), wintypes.LONG,
                                          ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL)
    kernel32.WaitForSingleObject.argtypes = (ctypes.c_void_p, wintypes.DWORD)
    kernel32.GetCurrentThread.restype = ctypes.c_void_p
    kernel32.SetThreadPriority.argtypes = (ctypes.c_void_p, ctypes.c_int)
    try:
        ctypes.windll.winmm.timeBeginPeriod(1)
    except Exception:
        pass

    _MOUSE_FLAGS = {"left": (0x0002, 0x0004, 0), "right": (0x0008, 0x0010, 0), "middle": (0x0020, 0x0040, 0),
                    "back": (0x0080, 0x0100, 1), "forward": (0x0080, 0x0100, 2)}

    def _mouse_pair(btn):
        down, up, data = _MOUSE_FLAGS[btn]
        arr = (INPUT * 2)()
        for i, f in enumerate((down, up)):
            arr[i].type = 0
            arr[i].mi.dwFlags = f
            arr[i].mi.mouseData = data
        return arr

    CLICKS = {k: _mouse_pair(k) for k in _MOUSE_FLAGS}

    def mouse_click(button="left"):
        # press and release in a single system call: fastest and never splits
        user32.SendInput(2, CLICKS.get(button, CLICKS["left"]), INPUT_SIZE)

    def send_key(vk, up):
        e = INPUT()
        e.type = 1
        e.ki.wVk = vk
        e.ki.wScan = user32.MapVirtualKeyW(vk, 0)
        e.ki.dwFlags = (1 if vk in EXTENDED else 0) | (2 if up else 0)
        user32.SendInput(1, ctypes.byref(e), INPUT_SIZE)

    def boost_thread():
        try:
            kernel32.SetThreadPriority(kernel32.GetCurrentThread(), 2)
        except Exception:
            pass

    def cursor_pos():
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return (pt.x, pt.y)
else:
    def mouse_click(button="left"):
        pass

    def send_key(vk, up):
        pass

    def boost_thread():
        pass

    def cursor_pos():
        return (0, 0)

_NEVER = threading.Event()
_tls = threading.local()


def vk_of(name):
    n = str(name).strip().lower()
    if n in VK:
        return VK[n]
    if len(n) == 1 and IS_WIN:
        r = user32.VkKeyScanW(ord(n))
        if r != -1:
            return r & 0xFF
    return None


def key_tap(name, hold=0.03, ev=None):
    vk = vk_of(name)
    if vk is None:
        return
    send_key(vk, False)
    if hold > 0:
        precise_wait(ev or _NEVER, hold)
    send_key(vk, True)


def _timer():
    h = getattr(_tls, "h", None)
    if h is None:
        h = 0
        if IS_WIN:
            try:
                h = kernel32.CreateWaitableTimerExW(None, None, 0x2, 0x1F0003) or 0   # high-resolution timer
            except Exception:
                h = 0
        _tls.h = h
    return h


def precise_wait(ev, secs):
    """Wait that ends early if ev is set. Uses a high-resolution timer, then spins the last millisecond."""
    end = time.perf_counter() + secs
    while True:
        if ev.is_set():
            return
        rem = end - time.perf_counter()
        if rem <= 0:
            return
        if rem > 0.0012:
            chunk = min(rem - 0.0008, 0.02)
            h = _timer()
            if h:
                due = ctypes.c_longlong(-int(chunk * 1e7))
                kernel32.SetWaitableTimer(h, ctypes.byref(due), 0, None, None, False)
                kernel32.WaitForSingleObject(h, 50)
            else:
                ev.wait(chunk)
        else:
            time.sleep(0)


# --------------------------------------------------------------------------- engine
class Bus(QObject):
    f6_down = Signal()
    f6_up = Signal()
    f8 = Signal()
    clicker_state = Signal(bool)
    macro_state = Signal(bool)
    macro_key = Signal(int, bool)


class Clicker:
    def __init__(self, bus):
        self.bus = bus
        self.stop = threading.Event()
        self.active = False
        self.count = 0
        self.total = 0

    def start(self, cfg):
        if self.active:
            return
        self.stop.clear()
        self.count = 0
        self.active = True
        threading.Thread(target=self._loop, args=(dict(cfg),), daemon=True).start()
        self.bus.clicker_state.emit(True)

    def halt(self):
        self.stop.set()

    def _loop(self, cfg):
        interval = 1.0 / max(1, min(1000, int(cfg["cps"])))
        limit = int(cfg.get("limit", 0))
        fixed = bool(cfg.get("fixed")) and IS_WIN
        fx, fy = int(cfg.get("x", 0)), int(cfg.get("y", 0))
        boost_thread()
        nxt = time.perf_counter()
        while not self.stop.is_set():
            if fixed:
                user32.SetCursorPos(fx, fy)
            mouse_click(cfg["button"])
            self.count += 1
            self.total += 1
            if limit and self.count >= limit:
                break
            nxt += interval
            wait = nxt - time.perf_counter()
            if wait > 0:
                precise_wait(self.stop, wait)
            else:
                nxt = time.perf_counter()
        self.active = False
        self.bus.clicker_state.emit(False)


class MacroRunner:
    def __init__(self, bus):
        self.bus = bus
        self.stop = threading.Event()
        self.active = False
        self.current = None

    def start(self, index, macro, loop=False):
        if self.active:
            return
        self.stop.clear()
        self.active = True
        self.current = index
        threading.Thread(target=self._run, args=(macro, loop), daemon=True).start()
        self.bus.macro_state.emit(True)

    def halt(self):
        self.stop.set()

    def _run(self, macro, loop=False):
        boost_thread()
        reps = 0 if loop else int(macro.get("repeat", 1))
        steps = macro.get("steps", [])
        n = 0
        try:
            while not self.stop.is_set() and steps:
                for s in steps:
                    if self.stop.is_set():
                        break
                    t = s.get("type")
                    if t == "wait":
                        precise_wait(self.stop, float(s.get("seconds", 0.2)))
                    elif t == "click":
                        for _ in range(max(1, int(s.get("count", 1)))):
                            if self.stop.is_set():
                                break
                            mouse_click(s.get("button", "left"))
                            precise_wait(self.stop, float(s.get("delay", 0.1)))
                    elif t == "key":
                        key_tap(s.get("key", "e"), float(s.get("hold", 0.03)), self.stop)
                        precise_wait(self.stop, float(s.get("delay", 0.05)))
                n += 1
                if reps and n >= reps:
                    break
                precise_wait(self.stop, 0.001)
        finally:
            self.active = False
            self.current = None
            self.bus.macro_state.emit(False)


class Triggers:
    def __init__(self):
        self.items = []          # list of (macro index, virtual key, mode); replaced as a whole
        self.paused = False


def hotkey_loop(bus, stop, trig):
    if not IS_WIN:
        return
    p6 = p8 = False
    prev = {}
    while not stop.is_set():
        d6 = bool(user32.GetAsyncKeyState(0x75) & 0x8000)   # F6
        d8 = bool(user32.GetAsyncKeyState(0x77) & 0x8000)   # F8
        if d6 and not p6:
            bus.f6_down.emit()
        if p6 and not d6:
            bus.f6_up.emit()
        if d8 and not p8:
            bus.f8.emit()
        p6, p8 = d6, d8
        if not trig.paused:
            for idx, vk, _mode in trig.items:
                d = bool(user32.GetAsyncKeyState(vk) & 0x8000)
                was = prev.get((idx, vk), False)
                if d and not was:
                    bus.macro_key.emit(idx, True)
                elif was and not d:
                    bus.macro_key.emit(idx, False)
                prev[(idx, vk)] = d
        time.sleep(0.006)


# --------------------------------------------------------------------------- look & feel
def build_qss(accent):
    a = QColor(accent)
    hi = a.lighter(128).name()
    rgb = "%d,%d,%d" % (a.red(), a.green(), a.blue())
    qss = """
* { font-family: "Segoe UI Variable Text", "Segoe UI", sans-serif; font-size: 13px; }
QWidget#page { background: transparent; }
QScrollArea { background: transparent; border: none; }
QLabel { background: transparent; color: rgba(255,255,255,235); }
QLabel#muted { color: rgba(255,255,255,140); }
QLabel#title { font-size: 28px; font-weight: 600; }
QLabel#h2 { font-size: 16px; font-weight: 600; }
QLabel#h3 { font-size: 14px; font-weight: 600; }
QLabel#big { font-size: 72px; font-weight: 300; }
QLabel#stat { font-size: 34px; font-weight: 300; }
QLabel#logo { font-size: 22px; font-weight: 600; }
QPushButton { background: rgba(255,255,255,26); border: 1px solid rgba(255,255,255,46);
  border-radius: 12px; padding: 9px 16px; color: white; font-weight: 500; }
QPushButton:hover { background: rgba(255,255,255,46); }
QPushButton:pressed { background: rgba(255,255,255,16); }
QPushButton#primary { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 HI, stop:1 ACC);
  border: 1px solid rgba(255,255,255,120); }
QPushButton#primary:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 HI, stop:1 HI); }
QPushButton#danger { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #ff7a93, stop:1 #e2335f);
  border: 1px solid rgba(255,255,255,120); }
QPushButton#nav { background: transparent; border: 1px solid transparent; text-align: left;
  padding: 11px 16px; border-radius: 14px; color: rgba(255,255,255,170); }
QPushButton#nav:hover { background: rgba(255,255,255,24); color: white; }
QPushButton#nav:checked { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 rgba(RGB,190), stop:1 rgba(RGB,90));
  border: 1px solid rgba(255,255,255,80); color: white; }
QPushButton#chip { padding: 4px 14px; border-radius: 10px; }
QPushButton#win { background: rgba(255,255,255,18); border: none; border-radius: 9px; padding: 0; color: white; }
QPushButton#win:hover { background: rgba(255,255,255,50); }
QPushButton#seg { background: transparent; border: none; border-radius: 9px; padding: 7px 16px;
  color: rgba(255,255,255,160); }
QPushButton#seg:hover { color: white; }
QPushButton#seg:checked { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 HI, stop:1 ACC); color: white; }
QWidget#segTrack { background: rgba(255,255,255,22); border: 1px solid rgba(255,255,255,34); border-radius: 12px; }
QLineEdit, QSpinBox, QComboBox { background: rgba(255,255,255,22); border: 1px solid rgba(255,255,255,46);
  border-radius: 10px; padding: 7px 10px; color: white; selection-background-color: ACC; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border: 1px solid HI; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox QAbstractItemView { background: #1a1730; color: white; border: 1px solid rgba(255,255,255,50);
  selection-background-color: ACC; outline: 0; padding: 4px; }
QSlider::groove:horizontal { height: 6px; background: rgba(255,255,255,44); border-radius: 3px; }
QSlider::sub-page:horizontal { background: ACC; border-radius: 3px; }
QSlider::handle:horizontal { background: white; width: 18px; height: 18px; margin: -6px 0; border-radius: 9px; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: rgba(255,255,255,64); border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QDialog, QMessageBox { background: #17142a; }
QToolTip { background: #1a1730; color: white; border: 1px solid rgba(255,255,255,50); padding: 5px; }
"""
    return qss.replace("RGB", rgb).replace("HI", hi).replace("ACC", a.name())


def make_background(w, h, dpr, accent, path, dim=47):
    W, H = max(2, int(w * dpr)), max(2, int(h * dpr))
    pm = QPixmap(W, H)
    pm.fill(QColor("#0a0818"))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    loaded = False
    if path and os.path.exists(path):
        src = QPixmap(path)
        if not src.isNull():
            sc = src.scaled(W, H, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                            Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap((W - sc.width()) // 2, (H - sc.height()) // 2, sc)
            p.fillRect(0, 0, W, H, QColor(6, 5, 16, int(max(0, min(90, dim)) * 2.55)))
            loaded = True
    if not loaded:
        g = QLinearGradient(0, 0, W, H)
        g.setColorAt(0, QColor("#0d0a22"))
        g.setColorAt(1, QColor("#160b2b"))
        p.fillRect(0, 0, W, H, QBrush(g))

        def blob(cx, cy, r, col, alpha):
            c = QColor(col)
            c.setAlpha(alpha)
            c0 = QColor(col)
            c0.setAlpha(0)
            rg = QRadialGradient(QPointF(cx * W, cy * H), r * max(W, H))
            rg.setColorAt(0, c)
            rg.setColorAt(1, c0)
            p.fillRect(0, 0, W, H, QBrush(rg))

        blob(0.12, 0.18, 0.55, accent, 190)
        blob(0.88, 0.22, 0.42, QColor("#ff6fb5"), 120)
        blob(0.62, 0.98, 0.60, QColor("#35c8ff"), 105)
        blob(0.35, 0.62, 0.30, accent.lighter(140), 70)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def blur_pixmap(pm, dpr):
    img = pm.toImage()
    W, H = img.width(), img.height()
    ign = Qt.AspectRatioMode.IgnoreAspectRatio
    smooth = Qt.TransformationMode.SmoothTransformation
    s = img.scaled(max(2, W // 28), max(2, H // 28), ign, smooth)
    m = s.scaled(max(2, W // 9), max(2, H // 9), ign, smooth)
    b = m.scaled(W, H, ign, smooth)
    out = QPixmap.fromImage(b)
    out.setDevicePixelRatio(dpr)
    return out


def logo_path_for_ui():
    return ASSETS / "katon.png"


def rounded_pixmap(path, w, h, radius, logo):
    pm = QPixmap(w, h)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, w, h), radius, radius)
    p.setClipPath(clip)
    src = QPixmap(path) if path and os.path.exists(path) else QPixmap()
    if not src.isNull():
        sc = src.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.SmoothTransformation)
        p.drawPixmap((w - sc.width()) // 2, (h - sc.height()) // 2, sc)
    else:
        g = QLinearGradient(0, 0, w, h)
        c = QColor(ST["accent"])
        c.setAlpha(150)
        g.setColorAt(0, c)
        g.setColorAt(1, QColor(255, 255, 255, 30))
        p.fillRect(0, 0, w, h, QBrush(g))
        if not logo.isNull():
            s = int(min(w, h) * 0.7)
            lg = logo.scaled(s, s, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            circ = QPainterPath()
            circ.addEllipse(QRectF((w - s) / 2, (h - s) / 2, s, s))
            p.setClipPath(circ)
            p.drawPixmap((w - lg.width()) // 2, (h - lg.height()) // 2, lg)
    p.end()
    return pm


class Glass(QFrame):
    """A frosted-glass panel: blurred backdrop, soft tint and a light-catching edge."""

    def __init__(self, radius=20, parent=None):
        super().__init__(parent)
        self.radius = radius

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, self.radius, self.radius)
        win = self.window()
        blur = getattr(win, "blur_pm", None)
        p.save()
        p.setClipPath(path)
        if blur is not None and not blur.isNull():
            off = self.mapTo(win, QPoint(0, 0))
            p.drawPixmap(-off.x(), -off.y(), blur)
        s = ST["glass"]
        top = QColor(255, 255, 255, int(20 + s * 0.55))
        bot = QColor(255, 255, 255, int(8 + s * 0.22))
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0, top)
        g.setColorAt(1, bot)
        p.fillRect(r, QBrush(g))
        glow = QRadialGradient(QPointF(r.width() * 0.15, 0), r.width() * 0.8)
        gc = QColor(ST["accent"])
        gc.setAlpha(int(10 + s * 0.35))
        gc0 = QColor(ST["accent"])
        gc0.setAlpha(0)
        glow.setColorAt(0, gc)
        glow.setColorAt(1, gc0)
        p.fillRect(r, QBrush(glow))
        p.restore()
        edge = QLinearGradient(r.topLeft(), r.bottomRight())
        edge.setColorAt(0, QColor(255, 255, 255, 150))
        edge.setColorAt(0.45, QColor(255, 255, 255, 28))
        edge.setColorAt(0.8, QColor(255, 255, 255, 22))
        edge.setColorAt(1, QColor(255, 255, 255, 80))
        pen = QPen(QBrush(edge), 1.2)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        hl = QLinearGradient(r.left() + self.radius, 0, r.right() - self.radius, 0)
        hl.setColorAt(0, QColor(255, 255, 255, 0))
        hl.setColorAt(0.5, QColor(255, 255, 255, 90))
        hl.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(QPen(QBrush(hl), 1.0))
        p.drawLine(QPointF(r.left() + self.radius, r.top() + 1.5), QPointF(r.right() - self.radius, r.top() + 1.5))


class GlassDialog(QDialog):
    def __init__(self, parent, title, width=560):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedWidth(width)
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(24, 20, 24, 22)
        self.outer.setSpacing(12)
        head = QHBoxLayout()
        t = QLabel(title)
        t.setObjectName("h2")
        head.addWidget(t)
        head.addStretch()
        x = QPushButton("✕")
        x.setObjectName("win")
        x.setFixedSize(32, 28)
        x.clicked.connect(self.reject)
        head.addWidget(x)
        self.outer.addLayout(head)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 22, 22)
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0, QColor(34, 29, 62, 245))
        g.setColorAt(1, QColor(20, 17, 40, 248))
        p.fillPath(path, QBrush(g))
        edge = QLinearGradient(r.topLeft(), r.bottomRight())
        edge.setColorAt(0, QColor(255, 255, 255, 120))
        edge.setColorAt(1, QColor(255, 255, 255, 30))
        p.setPen(QPen(QBrush(edge), 1.2))
        p.drawPath(path)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and e.position().y() < 56:
            wh = self.windowHandle()
            if wh:
                wh.startSystemMove()


class Segmented(QWidget):
    changed = Signal(str)

    def __init__(self, options, current):
        super().__init__()
        self.setObjectName("segTrack")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.btns = {}
        for key, label in options:
            b = QPushButton(label)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._pick(k))
            self.group.addButton(b)
            lay.addWidget(b)
            self.btns[key] = b
        self.value = current
        self.set(current)

    def _pick(self, k):
        self.value = k
        self.changed.emit(k)

    def set(self, k):
        self.value = k
        if k in self.btns:
            self.btns[k].setChecked(True)


def set_variant(btn, name):
    btn.setObjectName(name)
    btn.style().unpolish(btn)
    btn.style().polish(btn)


def lbl(text, name=None, wrap=False):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    return l


def setting_row(title, widget, hint=None):
    row = QHBoxLayout()
    col = QVBoxLayout()
    col.setSpacing(1)
    col.addWidget(lbl(title, "h3"))
    if hint:
        col.addWidget(lbl(hint, "muted"))
    row.addLayout(col)
    row.addStretch()
    row.addWidget(widget)
    return row


def macro_summary(m):
    parts = []
    for s in m.get("steps", []):
        t = s.get("type")
        if t == "click":
            c = int(s.get("count", 1))
            parts.append("Click" + (" x%d" % c if c > 1 else ""))
        elif t == "key":
            parts.append("Key " + str(s.get("key", "?")).upper())
        elif t == "wait":
            parts.append("Wait %d ms" % round(float(s.get("seconds", 0)) * 1000))
    text = "  →  ".join(parts) if parts else "No actions yet"
    rep = int(m.get("repeat", 1))
    if parts and rep != 1:
        text += "   •   " + ("loops until F8" if rep == 0 else "x%d" % rep)
    if m.get("trigger_vk"):
        text += "   •   %s (%s)" % (m.get("trigger") or vk_label(int(m["trigger_vk"])),
                                   {"once": "once", "toggle": "toggle", "hold": "hold"}.get(m.get("trigger_mode"), "once"))
    return text


# --------------------------------------------------------------------------- macro editor
class StepRow(QFrame):
    removed = Signal(object)

    def __init__(self, step=None):
        super().__init__()
        step = step or {"type": "click", "button": "left", "count": 1, "delay": 0.1}
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(8)
        self.kind = QComboBox()
        self.kind.addItem("Click", "click")
        self.kind.addItem("Key", "key")
        self.kind.addItem("Wait", "wait")
        self.kind.setFixedWidth(92)
        lay.addWidget(self.kind)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)

        w1 = QWidget()
        l1 = QHBoxLayout(w1)
        l1.setContentsMargins(0, 0, 0, 0)
        l1.setSpacing(6)
        self.btn = QComboBox()
        for k, n in BUTTON_NAMES:
            self.btn.addItem(n, k)
        self.count = QSpinBox()
        self.count.setRange(1, 100000)
        self.count.setPrefix("x ")
        self.count.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.cdelay = QSpinBox()
        self.cdelay.setRange(0, 60000)
        self.cdelay.setSuffix(" ms gap")
        self.cdelay.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        for w in (self.btn, self.count, self.cdelay):
            l1.addWidget(w)
        self.stack.addWidget(w1)

        w2 = QWidget()
        l2 = QHBoxLayout(w2)
        l2.setContentsMargins(0, 0, 0, 0)
        l2.setSpacing(6)
        self.key = QLineEdit()
        self.key.setPlaceholderText("e, space, f5, shift …")
        self.hold = QSpinBox()
        self.hold.setRange(0, 10000)
        self.hold.setSuffix(" ms hold")
        self.hold.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.kdelay = QSpinBox()
        self.kdelay.setRange(0, 60000)
        self.kdelay.setSuffix(" ms gap")
        self.kdelay.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        l2.addWidget(self.key, 1)
        l2.addWidget(self.hold)
        l2.addWidget(self.kdelay)
        self.stack.addWidget(w2)

        w3 = QWidget()
        l3 = QHBoxLayout(w3)
        l3.setContentsMargins(0, 0, 0, 0)
        self.wait = QSpinBox()
        self.wait.setRange(0, 600000)
        self.wait.setSuffix(" ms")
        self.wait.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        l3.addWidget(self.wait)
        l3.addStretch()
        self.stack.addWidget(w3)

        rm = QPushButton("✕")
        rm.setObjectName("win")
        rm.setFixedSize(32, 32)
        rm.clicked.connect(lambda: self.removed.emit(self))
        lay.addWidget(rm)

        self.kind.currentIndexChanged.connect(self.stack.setCurrentIndex)
        t = step.get("type", "click")
        self.kind.setCurrentIndex({"click": 0, "key": 1, "wait": 2}.get(t, 0))
        self.btn.setCurrentIndex(max(0, self.btn.findData(step.get("button", "left"))))
        self.count.setValue(int(step.get("count", 1)))
        self.cdelay.setValue(int(round(float(step.get("delay", 0.1)) * 1000)))
        self.key.setText(str(step.get("key", "e")))
        self.hold.setValue(int(round(float(step.get("hold", 0.03)) * 1000)))
        self.kdelay.setValue(int(round(float(step.get("delay", 0.05)) * 1000)))
        self.wait.setValue(int(round(float(step.get("seconds", 0.2)) * 1000)))

    def get(self):
        t = self.kind.currentData()
        if t == "click":
            return {"type": "click", "button": self.btn.currentData(), "count": self.count.value(),
                    "delay": self.cdelay.value() / 1000.0}
        if t == "key":
            return {"type": "key", "key": (self.key.text().strip() or "e"), "hold": self.hold.value() / 1000.0,
                    "delay": self.kdelay.value() / 1000.0}
        return {"type": "wait", "seconds": self.wait.value() / 1000.0}


class MacroEditor(GlassDialog):
    def __init__(self, parent, macro, logo):
        super().__init__(parent, "Macro", 620)
        self.logo = logo
        self.image = macro.get("image", "")
        self.trigger_vk = int(macro.get("trigger_vk", 0) or 0)
        self.capturing = False
        self.cap_timer = QTimer(self)
        self.cap_timer.timeout.connect(self.poll_capture)
        self.result_macro = None
        self.name = QLineEdit(macro.get("name", "New macro"))
        self.name.setPlaceholderText("Macro name")
        self.outer.addWidget(self.name)

        img_row = QHBoxLayout()
        self.thumb = QLabel()
        self.thumb.setFixedSize(72, 52)
        img_row.addWidget(self.thumb)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(lbl("Cover image", "h3"))
        col.addWidget(lbl("Optional. Shown next to the macro.", "muted"))
        img_row.addLayout(col)
        img_row.addStretch()
        pick = QPushButton("Choose…")
        pick.clicked.connect(self.pick_image)
        clear = QPushButton("Clear")
        clear.clicked.connect(self.clear_image)
        img_row.addWidget(pick)
        img_row.addWidget(clear)
        self.outer.addLayout(img_row)
        self.refresh_thumb()

        self.outer.addWidget(lbl("Steps", "h3"))
        self.steps_holder = QWidget()
        self.steps_holder.setObjectName("page")
        self.steps_lay = QVBoxLayout(self.steps_holder)
        self.steps_lay.setContentsMargins(0, 0, 6, 0)
        self.steps_lay.setSpacing(4)
        self.steps_lay.addStretch()
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sa.setWidget(self.steps_holder)
        self.steps_holder.setAutoFillBackground(False)
        sa.viewport().setAutoFillBackground(False)
        sa.setFixedHeight(170)
        self.outer.addWidget(sa)
        self.rows = []
        for s in (macro.get("steps") or [None]):
            self.add_step(s)

        add = QPushButton("+ Add step")
        add.clicked.connect(lambda: self.add_step(None))
        self.repeat = QSpinBox()
        self.repeat.setRange(0, 100000)
        self.repeat.setSpecialValueText("Until F8")
        self.repeat.setPrefix("Repeat  ")
        self.repeat.setValue(int(macro.get("repeat", 1)))
        self.repeat.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        bar = QHBoxLayout()
        bar.addWidget(add)
        bar.addStretch()
        bar.addWidget(self.repeat)
        self.outer.addLayout(bar)

        self.trig_btn = QPushButton()
        self.trig_btn.setMinimumWidth(130)
        self.trig_btn.clicked.connect(self.begin_capture)
        self.trig_clear = QPushButton("Clear")
        self.trig_clear.clicked.connect(self.clear_trigger)
        self.trig_mode = Segmented([("once", "Once"), ("toggle", "Toggle"), ("hold", "Hold")],
                                   macro.get("trigger_mode", "once"))
        trow = QHBoxLayout()
        tcol = QVBoxLayout()
        tcol.setSpacing(1)
        tcol.addWidget(lbl("Trigger key", "h3"))
        tcol.addWidget(lbl("Start the macro from any app. Keyboard or mouse button.", "muted"))
        trow.addLayout(tcol)
        trow.addStretch()
        trow.addWidget(self.trig_btn)
        trow.addWidget(self.trig_clear)
        self.outer.addLayout(trow)
        mrow = QHBoxLayout()
        mrow.addStretch()
        mrow.addWidget(self.trig_mode)
        self.outer.addLayout(mrow)
        self.refresh_trigger()

        done = QHBoxLayout()
        done.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save macro")
        save.setObjectName("primary")
        save.clicked.connect(self.save)
        done.addWidget(cancel)
        done.addWidget(save)
        self.outer.addLayout(done)

    def refresh_trigger(self):
        if self.capturing:
            self.trig_btn.setText("Press a key…")
        elif self.trigger_vk:
            self.trig_btn.setText(vk_label(self.trigger_vk))
        else:
            self.trig_btn.setText("Set key")
        self.trig_mode.setEnabled(bool(self.trigger_vk))

    def begin_capture(self):
        if not IS_WIN:
            return
        self.capturing = True
        self.cap_left = 240
        self.cap_down = {v for v in range(4, 255) if user32.GetAsyncKeyState(v) & 0x8000}
        self.cap_timer.start(25)
        self.refresh_trigger()

    def poll_capture(self):
        self.cap_left -= 1
        found = None
        for v in range(4, 255):
            if v in RESERVED_VK:
                continue
            down = bool(user32.GetAsyncKeyState(v) & 0x8000)
            if down and v not in self.cap_down:
                found = v
                break
            if not down:
                self.cap_down.discard(v)
        if found == 0x1B:                      # Esc cancels
            found = -1
        if found is not None or self.cap_left <= 0:
            self.cap_timer.stop()
            self.capturing = False
            if found and found > 0:
                self.trigger_vk = found
            self.refresh_trigger()

    def clear_trigger(self):
        self.cap_timer.stop()
        self.capturing = False
        self.trigger_vk = 0
        self.refresh_trigger()

    def refresh_thumb(self):
        self.thumb.setPixmap(rounded_pixmap(self.image, 72, 52, 12, self.logo))

    def pick_image(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose image", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if f:
            self.image = f
            self.refresh_thumb()

    def clear_image(self):
        self.image = ""
        self.refresh_thumb()

    def add_step(self, step):
        row = StepRow(step)
        row.removed.connect(self.remove_step)
        self.steps_lay.insertWidget(self.steps_lay.count() - 1, row)
        self.rows.append(row)

    def remove_step(self, row):
        if len(self.rows) <= 1:
            return
        self.rows.remove(row)
        row.setParent(None)
        row.deleteLater()

    def save(self):
        m = {"name": self.name.text().strip() or "Untitled macro", "image": self.image,
             "steps": [r.get() for r in self.rows], "repeat": self.repeat.value()}
        if self.trigger_vk:
            m.update(trigger_vk=self.trigger_vk, trigger=vk_label(self.trigger_vk),
                     trigger_mode=self.trig_mode.value)
        m["summary"] = macro_summary(m)
        self.result_macro = m
        self.accept()


# --------------------------------------------------------------------------- main window
class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(APP)
        self.setMinimumSize(1000, 660)
        self.resize(1180, 740)

        self.settings = self.load(CONFIG, DEFAULTS)
        self.macros = self.load(MACROS, [])
        if not isinstance(self.macros, list):
            self.macros = []
        ST["glass"] = int(self.settings.get("glass", 55))
        ST["accent"] = QColor(ACCENTS.get(self.settings.get("accent"), ACCENTS["Violet"]))
        logo_path = ASSETS / "katon.png"
        self.logo = QPixmap(str(logo_path)) if logo_path.exists() else QPixmap()

        self.bg_pm = None
        self.blur_pm = None
        self.setAcceptDrops(True)
        self.bus = Bus()
        self.triggers = Triggers()
        self.clicker = Clicker(self.bus)
        self.macro_runner = MacroRunner(self.bus)
        self.hot_stop = threading.Event()
        self.countdown = 0
        self.cd_timer = QTimer(self)
        self.cd_timer.timeout.connect(self.tick_countdown)
        self.pick_left = 0
        self.pick_timer = QTimer(self)
        self.pick_timer.timeout.connect(self.tick_pick)
        self.readouts = []
        self.start_btns = []
        self.macro_lists = []
        self.last_total = 0
        self.last_time = time.perf_counter()
        self.live_cps = 0

        self.build()
        self.bus.f6_down.connect(self.on_f6_down)
        self.bus.f6_up.connect(self.on_f6_up)
        self.bus.f8.connect(self.emergency_stop)
        self.bus.clicker_state.connect(self.on_clicker_state)
        self.bus.macro_state.connect(self.on_macro_state)
        self.bus.macro_key.connect(self.on_macro_key)
        threading.Thread(target=hotkey_loop, args=(self.bus, self.hot_stop, self.triggers), daemon=True).start()

        self.bg_timer = QTimer(self)
        self.bg_timer.setSingleShot(True)
        self.bg_timer.timeout.connect(self.rebuild_bg)
        self.rate_timer = QTimer(self)
        self.rate_timer.timeout.connect(self.update_rate)
        self.rate_timer.start(400)
        self.rebuild_bg()

    # ---- persistence
    def load(self, path, default):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            data = None
        if isinstance(default, dict):
            merged = json.loads(json.dumps(default))
            if isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(v, dict) and isinstance(merged.get(k), dict):
                        merged[k].update(v)
                    else:
                        merged[k] = v
            return merged
        return data if data is not None else default

    def save(self):
        try:
            CONFIG.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
            MACROS.write_text(json.dumps(self.macros, indent=2), encoding="utf-8")
        except Exception:
            pass

    # ---- layout
    def build(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(14)

        side = Glass(22)
        side.setFixedWidth(218)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 18, 14, 16)
        sl.setSpacing(4)
        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        mark = QLabel()
        if not self.logo.isNull():
            mark.setPixmap(rounded_pixmap(str(logo_path_for_ui()), 40, 40, 12, self.logo))
        brand.addWidget(mark)
        brand.addWidget(lbl("Katon", "logo"))
        brand.addStretch()
        sl.addLayout(brand)
        sl.addSpacing(18)
        self.stack = QStackedWidget()
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        pages = [("Home", self.page_home), ("Auto Clicker", self.page_clicker),
                 ("KatonMacro", self.page_macros), ("Profiles", self.page_profiles),
                 ("Themes", self.page_themes), ("About", self.page_about)]
        for i, (name, factory) in enumerate(pages):
            b = QPushButton(name)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, idx=i: self.stack.setCurrentIndex(idx))
            self.nav_group.addButton(b)
            sl.addWidget(b)
            self.stack.addWidget(self.wrap(factory()))
            if i == 0:
                b.setChecked(True)
        self.nav_buttons = self.nav_group.buttons()
        sl.addStretch()
        self.status = QLabel()
        self.status.setObjectName("muted")
        sl.addWidget(self.status)
        sl.addWidget(lbl("F6 start / stop   •   F8 stop all", "muted"))
        root.addWidget(side)

        right = QVBoxLayout()
        right.setSpacing(6)
        bar = QHBoxLayout()
        bar.addStretch()
        bgb = QPushButton("Change background")
        bgb.setObjectName("chip")
        bgb.setFixedHeight(28)
        bgb.setCursor(Qt.CursorShape.PointingHandCursor)
        bgb.setToolTip("Pick an image, or drop one anywhere on the window")
        bgb.clicked.connect(self.choose_bg)
        bar.addWidget(bgb)
        bar.addSpacing(6)
        mn = QPushButton("–")
        mn.setObjectName("win")
        mn.setFixedSize(38, 28)
        mn.clicked.connect(self.showMinimized)
        cl = QPushButton("✕")
        cl.setObjectName("win")
        cl.setFixedSize(38, 28)
        cl.clicked.connect(self.close)
        for b in (mn, cl):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        cl.setStyleSheet("QPushButton:hover { background: #e2335f; }")
        bar.addWidget(mn)
        bar.addWidget(cl)
        right.addLayout(bar)
        right.addWidget(self.stack, 1)
        root.addLayout(right, 1)

        self.grip = QSizeGrip(self)
        self.set_status("Ready", "#3ee08f")
        self.refresh_macros()
        self.apply_cfg_to_ui()

    def wrap(self, inner):
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner.setObjectName("page")
        sa.setWidget(inner)
        inner.setAutoFillBackground(False)
        sa.viewport().setAutoFillBackground(False)
        return sa

    def page_header(self, lay, title, sub):
        lay.addWidget(lbl(title, "title"))
        s = lbl(sub, "muted")
        lay.addWidget(s)
        lay.addSpacing(8)

    def new_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 4, 10, 10)
        lay.setSpacing(14)
        return w, lay

    # ---- pages
    def page_home(self):
        w, lay = self.new_page()
        self.page_header(lay, "Welcome back", "Your clicker and your macros, one tap away.")
        top = QHBoxLayout()
        top.setSpacing(14)
        hero = Glass(22)
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(26, 22, 26, 22)
        hl.setSpacing(4)
        hl.addWidget(lbl("Auto Clicker", "h2"))
        self.home_sub = lbl("", "muted")
        hl.addWidget(self.home_sub)
        r = lbl("0", "big")
        self.readouts.append(r)
        hl.addWidget(r)
        hl.addWidget(lbl("clicks per second", "muted"))
        hl.addSpacing(10)
        row = QHBoxLayout()
        b = QPushButton("Start clicking")
        b.setObjectName("primary")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(self.ui_toggle_clicker)
        self.start_btns.append(b)
        row.addWidget(b)
        o = QPushButton("Click settings")
        o.clicked.connect(lambda: self.goto(1))
        row.addWidget(o)
        row.addStretch()
        hl.addLayout(row)
        top.addWidget(hero, 3)

        stats = Glass(22)
        stl = QVBoxLayout(stats)
        stl.setContentsMargins(24, 22, 24, 22)
        stl.addWidget(lbl("This session", "h2"))
        stl.addSpacing(6)
        self.stat_clicks = lbl("0", "stat")
        stl.addWidget(self.stat_clicks)
        stl.addWidget(lbl("clicks sent", "muted"))
        stl.addSpacing(10)
        self.stat_macros = lbl("0", "stat")
        stl.addWidget(self.stat_macros)
        stl.addWidget(lbl("macros saved", "muted"))
        stl.addStretch()
        top.addWidget(stats, 2)
        lay.addLayout(top)

        head = QHBoxLayout()
        head.addWidget(lbl("Your macros", "h2"))
        head.addStretch()
        nb = QPushButton("+ New macro")
        nb.setObjectName("primary")
        nb.clicked.connect(self.new_macro)
        head.addWidget(nb)
        lay.addLayout(head)
        holder = QVBoxLayout()
        holder.setSpacing(10)
        lay.addLayout(holder)
        self.macro_lists.append((holder, 3))
        lay.addStretch()
        return w

    def page_clicker(self):
        w, lay = self.new_page()
        self.page_header(lay, "Auto Clicker", "Pick how fast, which button and where it clicks.")
        cols = QHBoxLayout()
        cols.setSpacing(14)
        card = Glass(22)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(26, 22, 26, 22)
        cl.setSpacing(16)

        self.btn_combo = QComboBox()
        for k, n in BUTTON_NAMES:
            self.btn_combo.addItem(n, k)
        self.btn_combo.setFixedWidth(170)
        self.btn_combo.currentIndexChanged.connect(
            lambda: self.set_cfg("button", self.btn_combo.currentData()))
        cl.addLayout(setting_row("Mouse button", self.btn_combo))

        self.mode_seg = Segmented([("Toggle", "Toggle"), ("Hold", "Hold")], "Toggle")
        self.mode_seg.changed.connect(lambda v: self.set_cfg("mode", v))
        cl.addLayout(setting_row("Hotkey mode", self.mode_seg, "Toggle: press F6 to start and stop. Hold: click while F6 is held."))

        self.loc_seg = Segmented([("follow", "Follow mouse"), ("fixed", "Fixed spot")], "follow")
        self.loc_seg.changed.connect(self.on_loc_changed)
        cl.addLayout(setting_row("Click location", self.loc_seg))
        spot = QHBoxLayout()
        self.spot_label = lbl("", "muted")
        self.spot_btn = QPushButton("Pick spot")
        self.spot_btn.clicked.connect(self.begin_pick)
        spot.addStretch()
        spot.addWidget(self.spot_label)
        spot.addWidget(self.spot_btn)
        self.spot_wrap = QWidget()
        self.spot_wrap.setLayout(spot)
        spot.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(self.spot_wrap)

        sp = QHBoxLayout()
        sp.addWidget(lbl("Speed", "h3"))
        sp.addStretch()
        self.cps_spin = QSpinBox()
        self.cps_spin.setRange(1, 1000)
        self.cps_spin.setSuffix(" CPS")
        self.cps_spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.cps_spin.setFixedWidth(110)
        sp.addWidget(self.cps_spin)
        cl.addLayout(sp)
        self.cps_slider = QSlider(Qt.Orientation.Horizontal)
        self.cps_slider.setRange(1, 1000)
        cl.addWidget(self.cps_slider)
        self.cps_slider.valueChanged.connect(self.cps_spin.setValue)
        self.cps_spin.valueChanged.connect(self.cps_slider.setValue)
        self.cps_spin.valueChanged.connect(self.on_cps_changed)

        self.limit_spin = QSpinBox()
        self.limit_spin.setRange(0, 10000000)
        self.limit_spin.setSpecialValueText("Never")
        self.limit_spin.setFixedWidth(130)
        self.limit_spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.limit_spin.valueChanged.connect(lambda v: self.set_cfg("limit", v))
        cl.addLayout(setting_row("Stop after", self.limit_spin, "Number of clicks"))
        cols.addWidget(card, 3)

        ctl = Glass(22)
        ll = QVBoxLayout(ctl)
        ll.setContentsMargins(26, 22, 26, 22)
        ll.addWidget(lbl("Live speed", "h2"))
        r = lbl("0", "big")
        self.readouts.append(r)
        ll.addWidget(r)
        ll.addWidget(lbl("clicks per second", "muted"))
        ll.addSpacing(14)
        b = QPushButton("Start clicking")
        b.setObjectName("primary")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(self.ui_toggle_clicker)
        self.start_btns.append(b)
        ll.addWidget(b)
        ll.addSpacing(6)
        ll.addWidget(lbl("Starting from the button waits 3 seconds so you can move the mouse. F6 starts instantly.", "muted", True))
        ll.addStretch()
        cols.addWidget(ctl, 2)
        lay.addLayout(cols)
        lay.addStretch()
        return w

    def page_macros(self):
        w, lay = self.new_page()
        self.page_header(lay, "KatonMacro", "Chain clicks, key presses and waits into one sequence.")
        head = QHBoxLayout()
        head.addStretch()
        nb = QPushButton("+ New macro")
        nb.setObjectName("primary")
        nb.clicked.connect(self.new_macro)
        head.addWidget(nb)
        lay.addLayout(head)
        holder = QVBoxLayout()
        holder.setSpacing(10)
        lay.addLayout(holder)
        self.macro_lists.append((holder, 0))
        lay.addStretch()
        return w

    def page_profiles(self):
        w, lay = self.new_page()
        self.page_header(lay, "Profiles", "Back up your macros or move them to another PC.")
        card = Glass(22)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(26, 22, 26, 22)
        cl.setSpacing(10)
        cl.addWidget(lbl("Saved on this PC", "h2"))
        cl.addWidget(lbl("Your macros and preferences are stored in:", "muted"))
        path = QLabel(str(ROOT))
        path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cl.addWidget(path)
        cl.addSpacing(8)
        row = QHBoxLayout()
        ex = QPushButton("Export macros…")
        ex.clicked.connect(self.export_macros)
        im = QPushButton("Import macros…")
        im.clicked.connect(self.import_macros)
        row.addWidget(ex)
        row.addWidget(im)
        row.addStretch()
        cl.addLayout(row)
        lay.addWidget(card)
        lay.addStretch()
        return w

    def page_themes(self):
        w, lay = self.new_page()
        self.page_header(lay, "Themes", "Make Katon look like yours.")
        card = Glass(22)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(26, 22, 26, 22)
        cl.setSpacing(16)

        sw = QHBoxLayout()
        sw.setSpacing(10)
        self.swatches = QButtonGroup(self)
        self.swatches.setExclusive(True)
        for name, col in ACCENTS.items():
            b = QPushButton()
            b.setCheckable(True)
            b.setFixedSize(36, 36)
            b.setToolTip(name)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton{background:%s;border-radius:18px;border:2px solid rgba(255,255,255,70);padding:0;}"
                "QPushButton:checked{border:3px solid white;}" % col)
            b.setChecked(name == self.settings.get("accent"))
            b.clicked.connect(lambda _=False, n=name: self.set_accent(n))
            self.swatches.addButton(b)
            sw.addWidget(b)
        sw.addStretch()
        wrap = QWidget()
        wrap.setLayout(sw)
        sw.setContentsMargins(0, 0, 0, 0)
        cl.addLayout(setting_row("Accent color", wrap))

        self.glass_slider = QSlider(Qt.Orientation.Horizontal)
        self.glass_slider.setRange(0, 100)
        self.glass_slider.setValue(ST["glass"])
        self.glass_slider.setFixedWidth(220)
        self.glass_slider.valueChanged.connect(self.set_glass)
        cl.addLayout(setting_row("Glass strength", self.glass_slider, "How frosted the panels look."))

        self.bg_thumb = QLabel()
        bgrow = QHBoxLayout()
        bgrow.addWidget(self.bg_thumb)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(lbl("Background image", "h3"))
        col.addWidget(lbl("Any image. You can also drop one anywhere on the window.", "muted"))
        bgrow.addLayout(col)
        bgrow.addStretch()
        ch = QPushButton("Choose…")
        ch.clicked.connect(self.choose_bg)
        rm = QPushButton("Remove")
        rm.clicked.connect(self.remove_bg)
        bgrow.addWidget(ch)
        bgrow.addWidget(rm)
        cl.addLayout(bgrow)
        self.refresh_bg_thumb()
        self.dim_slider = QSlider(Qt.Orientation.Horizontal)
        self.dim_slider.setRange(0, 90)
        self.dim_slider.setValue(int(self.settings.get("dim", 47)))
        self.dim_slider.setFixedWidth(220)
        self.dim_slider.valueChanged.connect(self.set_dim)
        cl.addLayout(setting_row("Background dimming", self.dim_slider, "Darker makes text easier to read."))
        lay.addWidget(card)
        lay.addStretch()
        return w

    def page_about(self):
        w, lay = self.new_page()
        self.page_header(lay, "About Katon", "Version " + VERSION)
        card = Glass(22)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(26, 22, 26, 22)
        cl.setSpacing(8)
        cl.addWidget(lbl("A small, fast auto clicker and macro tool for Windows.", "h3"))
        cl.addWidget(lbl("F6 starts and stops the auto clicker, from any app.", "muted"))
        cl.addWidget(lbl("F8 stops the clicker and any running macro immediately.", "muted"))
        cl.addWidget(lbl("Give a macro a trigger key (Once, Toggle or Hold) to run it from inside any game or app.", "muted", True))
        cl.addWidget(lbl("Some games do not allow macros. Check the rules of the game before you use Katon in it.", "muted", True))
        lay.addWidget(card)
        lay.addStretch()
        return w

    def goto(self, idx):
        self.stack.setCurrentIndex(idx)
        self.nav_buttons[idx].setChecked(True)

    # ---- clicker settings
    @property
    def cfg(self):
        return self.settings["clicker"]

    def set_cfg(self, k, v):
        self.cfg[k] = v
        self.save()
        self.refresh_text()

    def on_cps_changed(self, v):
        self.set_cfg("cps", v)

    def on_loc_changed(self, v):
        self.cfg["fixed"] = (v == "fixed")
        self.spot_wrap.setVisible(self.cfg["fixed"])
        self.save()
        self.refresh_text()

    def apply_cfg_to_ui(self):
        c = self.cfg
        self.btn_combo.setCurrentIndex(max(0, self.btn_combo.findData(c.get("button", "left"))))
        self.mode_seg.set(c.get("mode", "Toggle"))
        self.loc_seg.set("fixed" if c.get("fixed") else "follow")
        self.spot_wrap.setVisible(bool(c.get("fixed")))
        self.cps_spin.setValue(int(c.get("cps", 100)))
        self.limit_spin.setValue(int(c.get("limit", 0)))
        self.refresh_text()

    def refresh_text(self):
        c = self.cfg
        names = dict(BUTTON_NAMES)
        self.spot_label.setText("X %d  ·  Y %d" % (c.get("x", 0), c.get("y", 0)))
        text = "%s click  ·  %d CPS  ·  %s" % (names.get(c.get("button"), "Left"), c.get("cps", 100),
                                              "fixed spot" if c.get("fixed") else "follows the mouse")
        self.home_sub.setText(text)
        if not self.clicker.active and not self.countdown:
            for r in self.readouts:
                r.setText(str(c.get("cps", 100)))
                r.setStyleSheet("color: rgba(255,255,255,110);")

    def begin_pick(self):
        self.pick_left = 3
        self.spot_btn.setText("Move the mouse… 3")
        self.pick_timer.start(1000)

    def tick_pick(self):
        self.pick_left -= 1
        if self.pick_left > 0:
            self.spot_btn.setText("Move the mouse… %d" % self.pick_left)
            return
        self.pick_timer.stop()
        x, y = cursor_pos()
        self.cfg["x"], self.cfg["y"] = x, y
        self.save()
        self.spot_btn.setText("Pick spot")
        self.refresh_text()

    # ---- clicker control
    def ui_toggle_clicker(self):
        if self.clicker.active or self.countdown:
            self.stop_clicker()
        else:
            self.countdown = 3
            self.cd_timer.start(1000)
            self.show_countdown()

    def show_countdown(self):
        for b in self.start_btns:
            b.setText("Cancel  (%d)" % self.countdown)
            set_variant(b, "danger")
        for r in self.readouts:
            r.setText(str(self.countdown))
            r.setStyleSheet("")

    def tick_countdown(self):
        self.countdown -= 1
        if self.countdown <= 0:
            self.cd_timer.stop()
            self.countdown = 0
            self.clicker.start(self.cfg)
        else:
            self.show_countdown()

    def stop_clicker(self):
        self.cd_timer.stop()
        was_counting = bool(self.countdown)
        self.countdown = 0
        self.clicker.halt()
        if was_counting and not self.clicker.active:
            self.on_clicker_state(False)

    def on_f6_down(self):
        c = self.cfg
        if c.get("mode") == "Hold":
            if not self.clicker.active:
                self.countdown = 0
                self.cd_timer.stop()
                self.clicker.start(c)
        elif self.clicker.active or self.countdown:
            self.stop_clicker()
        else:
            self.clicker.start(c)

    def on_f6_up(self):
        if self.cfg.get("mode") == "Hold":
            self.stop_clicker()

    def emergency_stop(self):
        self.stop_clicker()
        self.macro_runner.halt()

    def on_clicker_state(self, running):
        for b in self.start_btns:
            if running:
                b.setText("Stop clicking")
                set_variant(b, "danger")
            else:
                b.setText("Start clicking")
                set_variant(b, "primary")
        if running:
            self.set_status("Clicking  ·  %d CPS" % self.cfg.get("cps", 100), "#ffb340")
            for r in self.readouts:
                r.setStyleSheet("")
        else:
            self.set_status("Ready", "#3ee08f")
            self.refresh_text()

    def on_macro_state(self, running):
        if running:
            self.set_status("Running macro", "#ffb340")
        elif not self.clicker.active:
            self.set_status("Ready", "#3ee08f")
        self.refresh_macros()

    def update_rate(self):
        now = time.perf_counter()
        dt = now - self.last_time
        total = self.clicker.total
        if self.clicker.active and dt > 0:
            self.live_cps = int((total - self.last_total) / dt)
            for r in self.readouts:
                r.setText("{:,}".format(self.live_cps))
        self.last_total, self.last_time = total, now
        self.stat_clicks.setText("{:,}".format(total))
        self.stat_macros.setText(str(len(self.macros)))

    def set_status(self, text, color):
        self.status.setText("<span style='color:%s'>●</span>&nbsp;&nbsp;%s" % (color, text))
        self.status.setStyleSheet("color: rgba(255,255,255,200);")

    # ---- macros
    def thumb_for(self, m):
        return rounded_pixmap(m.get("image", ""), 76, 56, 12, self.logo)

    def update_triggers(self):
        self.triggers.items = [(i, int(m["trigger_vk"]), m.get("trigger_mode", "once"))
                               for i, m in enumerate(self.macros) if m.get("trigger_vk")]

    def on_macro_key(self, idx, down):
        if idx >= len(self.macros):
            return
        m = self.macros[idx]
        mode = m.get("trigger_mode", "once")
        r = self.macro_runner
        if mode == "hold":
            if down:
                r.start(idx, m, loop=True)
            elif r.current == idx:
                r.halt()
        elif down:
            if r.active:
                if r.current == idx and mode == "toggle":
                    r.halt()
            else:
                r.start(idx, m, loop=(mode == "toggle"))

    def refresh_macros(self):
        self.update_triggers()
        for holder, limit in self.macro_lists:
            while holder.count():
                item = holder.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            items = list(enumerate(self.macros))
            if limit:
                items = items[:limit]
            if not items:
                card = Glass(18)
                cl = QHBoxLayout(card)
                cl.setContentsMargins(22, 18, 22, 18)
                cl.addWidget(lbl("No macros yet. Create one to chain clicks and key presses.", "muted"))
                cl.addStretch()
                b = QPushButton("Create macro")
                b.clicked.connect(self.new_macro)
                cl.addWidget(b)
                holder.addWidget(card)
                continue
            for i, m in items:
                holder.addWidget(self.macro_card(i, m))
        if hasattr(self, "stat_macros"):
            self.stat_macros.setText(str(len(self.macros)))

    def macro_card(self, i, m):
        card = Glass(18)
        lay = QHBoxLayout(card)
        lay.setContentsMargins(12, 10, 16, 10)
        lay.setSpacing(14)
        th = QLabel()
        th.setPixmap(self.thumb_for(m))
        th.setFixedSize(76, 56)
        lay.addWidget(th)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(lbl(m.get("name", "Untitled macro"), "h3"))
        col.addWidget(lbl(macro_summary(m), "muted"))
        lay.addLayout(col, 1)
        running = self.macro_runner.active and self.macro_runner.current == i
        run = QPushButton("Stop" if running else "Run")
        run.setObjectName("danger" if running else "primary")
        run.setCursor(Qt.CursorShape.PointingHandCursor)
        run.clicked.connect(lambda _=False, idx=i: self.toggle_macro(idx))
        ed = QPushButton("Edit")
        ed.clicked.connect(lambda _=False, idx=i: self.edit_macro(idx))
        dl = QPushButton("Delete")
        dl.clicked.connect(lambda _=False, idx=i: self.delete_macro(idx))
        for b in (run, ed, dl):
            lay.addWidget(b)
        return card

    def toggle_macro(self, i):
        if self.macro_runner.active:
            self.macro_runner.halt()
        else:
            self.macro_runner.start(i, self.macros[i])

    def new_macro(self):
        self.open_editor(None)

    def edit_macro(self, i):
        self.open_editor(i)

    def open_editor(self, i):
        base = self.macros[i] if i is not None else {
            "name": "New macro", "image": "", "repeat": 1,
            "steps": [{"type": "click", "button": "left", "count": 1, "delay": 0.1}]}
        dlg = MacroEditor(self, base, self.logo)
        self.triggers.paused = True
        try:
            accepted = dlg.exec() == QDialog.DialogCode.Accepted
        finally:
            self.triggers.paused = False
        if accepted and dlg.result_macro:
            if i is None:
                self.macros.append(dlg.result_macro)
            else:
                self.macros[i] = dlg.result_macro
            self.save()
            self.refresh_macros()

    def delete_macro(self, i):
        name = self.macros[i].get("name", "this macro")
        ans = QMessageBox.question(self, "Delete macro", "Delete \"%s\"?" % name)
        if ans == QMessageBox.StandardButton.Yes:
            self.macros.pop(i)
            self.save()
            self.refresh_macros()

    def export_macros(self):
        f, _ = QFileDialog.getSaveFileName(self, "Export macros", "katon-macros.json", "JSON (*.json)")
        if f:
            Path(f).write_text(json.dumps(self.macros, indent=2), encoding="utf-8")

    def import_macros(self):
        f, _ = QFileDialog.getOpenFileName(self, "Import macros", "", "JSON (*.json)")
        if not f:
            return
        try:
            data = json.loads(Path(f).read_text(encoding="utf-8"))
            ok = [m for m in data if isinstance(m, dict) and isinstance(m.get("steps"), list)]
        except Exception:
            QMessageBox.warning(self, "Import failed", "That file is not a Katon macro file.")
            return
        self.macros.extend(ok)
        self.save()
        self.refresh_macros()

    # ---- theme
    def set_accent(self, name):
        self.settings["accent"] = name
        ST["accent"] = QColor(ACCENTS[name])
        self.save()
        self.apply_theme()

    def set_glass(self, v):
        ST["glass"] = v
        self.settings["glass"] = v
        self.save()
        for w in self.findChildren(Glass):
            w.update()

    def choose_bg(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose background", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        if f:
            self.set_background_image(f)

    def set_background_image(self, path):
        if QPixmap(path).isNull():
            QMessageBox.warning(self, "Background", "That image could not be opened.")
            return
        dest = path
        try:
            suffix = Path(path).suffix.lower() or ".png"
            target = ROOT / ("background" + suffix)
            if Path(path).resolve() != target.resolve():
                for old in ROOT.glob("background.*"):
                    try:
                        old.unlink()
                    except Exception:
                        pass
                shutil.copy2(path, target)
            dest = str(target)
        except Exception:
            dest = path
        self.settings["background"] = dest
        self.save()
        self.rebuild_bg()
        self.refresh_bg_thumb()

    def remove_bg(self):
        self.settings["background"] = ""
        self.save()
        for old in ROOT.glob("background.*"):
            try:
                old.unlink()
            except Exception:
                pass
        self.rebuild_bg()
        self.refresh_bg_thumb()

    def set_dim(self, v):
        self.settings["dim"] = v
        self.save()
        self.bg_timer.start(60)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            p = u.toLocalFile()
            if p and Path(p).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
                self.set_background_image(p)
                break

    def refresh_bg_thumb(self):
        self.bg_thumb.setPixmap(rounded_pixmap(self.settings.get("background", ""), 96, 56, 12, self.logo))

    def apply_theme(self):
        QApplication.instance().setStyleSheet(build_qss(ST["accent"]))
        self.rebuild_bg()
        self.refresh_macros()
        for w in self.findChildren(QWidget):
            w.update()

    def rebuild_bg(self):
        dpr = self.devicePixelRatioF()
        self.bg_pm = make_background(self.width(), self.height(), dpr, ST["accent"],
                                     self.settings.get("background", ""), int(self.settings.get("dim", 47)))
        self.blur_pm = blur_pixmap(self.bg_pm, dpr)
        self.update()
        for w in self.findChildren(Glass):
            w.update()

    # ---- window behavior
    def resizeEvent(self, e):
        if hasattr(self, "grip"):
            self.grip.move(self.width() - 22, self.height() - 22)
        if hasattr(self, "bg_timer"):
            self.bg_timer.start(40)
        super().resizeEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 26, 26)
        p.setClipPath(path)
        if self.bg_pm is not None:
            p.drawPixmap(0, 0, self.bg_pm)
        else:
            p.fillRect(r, QColor("#0a0818"))
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and e.position().y() < 56:
            wh = self.windowHandle()
            if wh:
                wh.startSystemMove()

    def closeEvent(self, e):
        self.emergency_stop()
        self.hot_stop.set()
        self.save()
        super().closeEvent(e)


def main():
    if IS_WIN:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Katon.App")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP)
    app.setFont(QFont("Segoe UI Variable Text", 10))
    ico = ASSETS / "katon.ico"
    if ico.exists():
        app.setWindowIcon(QIcon(str(ico)))
    accent = QColor(ACCENTS["Violet"])
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
        accent = QColor(ACCENTS.get(cfg.get("accent"), ACCENTS["Violet"]))
    except Exception:
        pass
    ST["accent"] = accent
    app.setStyleSheet(build_qss(accent))
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()