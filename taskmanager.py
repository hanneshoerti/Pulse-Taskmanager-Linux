#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pulse - ein grafischer Task-Manager fuer Linux (im Stil des Windows Task-Managers).

Abhaengigkeiten:   pip install PyQt6 psutil      (alternativ PySide6 statt PyQt6)
Start:             python3 taskmanager.py
"""
import getpass
import glob
import math
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from collections import deque

try:
    import psutil
except ImportError:
    sys.exit("Das Modul 'psutil' fehlt.  Installieren mit:  pip install psutil")
try:
    from PyQt6 import QtCore, QtGui, QtNetwork, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtGui, QtNetwork, QtWidgets
    except ImportError:
        sys.exit("Qt fehlt.  Installieren mit:  pip install PyQt6")

Qt = QtCore.Qt

# Im AppImage/PyInstaller-Buendel zeigt LD_LIBRARY_PATH auf die mitgelieferten Bibliotheken.
# Fuer gestartete Systemprogramme (systemctl, pkexec, xdg-open ...) den Originalwert wiederherstellen.
if getattr(sys, "frozen", False):
    _orig = os.environ.get("LD_LIBRARY_PATH_ORIG")
    if _orig:
        os.environ["LD_LIBRARY_PATH"] = _orig
    else:
        os.environ.pop("LD_LIBRARY_PATH", None)

# --------------------------------------------------------------------------- Farben / Stil
BG, PANEL, PANEL2 = "#15171c", "#1d2027", "#272b34"
TEXT, DIM, BORDER = "#e7e9ef", "#8990a0", "#2f343f"
ACCENT = "#4cc2ff"
C_CPU, C_MEM, C_DISK, C_NET, C_GPU = "#4cc2ff", "#b78cff", "#5fd68f", "#ffb454", "#ff6b9d"
HISTORY = 60
SORT_ROLE, HEAT_ROLE = 0x0100, 0x0101
ME = getpass.getuser()

QSS = """
QWidget { background:@BG@; color:@TEXT@; font-size:13px; }
QLabel { background:transparent; }
QLabel#h1 { font-size:25px; font-weight:600; }
QLabel#sub { color:@DIM@; font-size:14px; }
QLabel#dim { color:@DIM@; font-size:12px; }
QLabel#statValue { font-size:19px; }
QLabel#brand { font-size:17px; font-weight:700; padding:6px 8px 14px 8px; }
QWidget#nav { background:#101216; }
QWidget#nav QPushButton { text-align:left; padding:10px 14px; border:none; border-left:3px solid transparent;
    border-radius:6px; color:@DIM@; background:transparent; font-size:14px; }
QWidget#nav QPushButton:hover { background:@PANEL@; color:@TEXT@; }
QWidget#nav QCheckBox { background:transparent; color:@DIM@; }
QWidget#nav QCheckBox:hover { color:@TEXT@; }
QWidget#nav QPushButton:checked { background:@PANEL2@; color:@TEXT@; border-left:3px solid @ACCENT@; }
QLineEdit, QComboBox { background:@PANEL2@; border:1px solid @BORDER@; border-radius:6px; padding:6px 10px; }
QLineEdit:focus, QComboBox:focus { border-color:@ACCENT@; }
QComboBox::drop-down { border:none; width:20px; }
QComboBox QAbstractItemView { background:@PANEL2@; border:1px solid @BORDER@; selection-background-color:@ACCENT@;
    selection-color:#000; }
QPushButton { background:@PANEL2@; border:1px solid @BORDER@; border-radius:6px; padding:6px 14px; }
QPushButton:hover { border-color:@ACCENT@; }
QPushButton:pressed { background:@PANEL@; }
QPushButton#danger { background:#b3382c; border-color:#b3382c; color:white; font-weight:600; }
QPushButton#danger:hover { background:#d0463a; }
QTableView { background:@PANEL@; border:1px solid @BORDER@; border-radius:8px; outline:0;
    selection-background-color:rgba(76,194,255,70); selection-color:@TEXT@; }
QHeaderView { background:@PANEL@; }
QHeaderView::section { background:@PANEL@; color:@DIM@; border:none; border-bottom:1px solid @BORDER@;
    border-right:1px solid @BORDER@; padding:6px 8px; }
QTableCornerButton::section { background:@PANEL@; border:none; }
QScrollBar:vertical { background:transparent; width:10px; margin:2px; }
QScrollBar::handle:vertical { background:#3a404c; border-radius:3px; min-height:30px; }
QScrollBar:horizontal { background:transparent; height:10px; margin:2px; }
QScrollBar::handle:horizontal { background:#3a404c; border-radius:3px; min-width:30px; }
QScrollBar::add-line, QScrollBar::sub-line { width:0; height:0; }
QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }
QFrame#card { background:transparent; border-radius:8px; border:1px solid transparent; }
QFrame#card:hover { background:@PANEL@; }
QFrame#card[selected="true"] { background:@PANEL2@; border:1px solid @BORDER@; }
QScrollArea { border:none; }
QProgressBar { background:@PANEL2@; border:none; border-radius:4px; max-height:8px; min-height:8px; }
QProgressBar::chunk { background:@C_DISK@; border-radius:4px; }
QMenu { background:@PANEL2@; border:1px solid @BORDER@; padding:5px; }
QMenu::item { padding:6px 26px 6px 14px; border-radius:4px; }
QMenu::item:selected { background:@ACCENT@; color:#000; }
QMenu::separator { height:1px; background:@BORDER@; margin:5px 8px; }
QCheckBox { spacing:7px; }
QCheckBox::indicator { width:15px; height:15px; border:1px solid #5a6170; border-radius:4px; background:@PANEL2@; }
QCheckBox::indicator:hover { border-color:@ACCENT@; }
QCheckBox::indicator:checked { background:@ACCENT@; border-color:@ACCENT@; }
QToolTip { background:@PANEL2@; color:@TEXT@; border:1px solid @BORDER@; padding:4px; }
QLabel#footer { color:@DIM@; padding:6px 14px; background:#101216; }
"""
for _k, _v in dict(BG=BG, PANEL=PANEL, PANEL2=PANEL2, TEXT=TEXT, DIM=DIM, BORDER=BORDER,
                   ACCENT=ACCENT, C_DISK=C_DISK).items():
    QSS = QSS.replace("@%s@" % _k, _v)


# --------------------------------------------------------------------------- Formatierung
def de(x, nd=1):
    return ("%.*f" % (nd, x)).replace(".", ",")


def fmt_bytes(n):
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "B" else "%s %s" % (de(n), unit)
        n /= 1024


def fmt_rate(n):
    return fmt_bytes(n) + "/s"


def fmt_bits(n):
    n = float(n or 0) * 8
    for unit in ("Bit/s", "Kbit/s", "Mbit/s", "Gbit/s"):
        if n < 1000 or unit == "Gbit/s":
            return "%s %s" % (de(n, 0 if unit == "Bit/s" else 1), unit)
        n /= 1000


def fmt_pct(v):
    return "%d %%" % round(v)


def fmt_uptime(sec):
    sec = int(sec)
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    return "%d:%02d:%02d:%02d" % (d, h, m, s)


def read_file(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def cpu_model():
    for line in read_file("/proc/cpuinfo").splitlines():
        if line.lower().startswith(("model name", "hardware", "cpu model")):
            return line.split(":", 1)[1].strip()
    return os.uname().machine


def cpu_temperature():
    """CPU-Temperatur in °C oder None. Bevorzugt den Paket-/Die-Sensor statt eines einzelnen Kerns."""
    try:
        temps = psutil.sensors_temperatures()
    except Exception:
        return None
    prefer = {"coretemp": ("package id 0", "physical id 0"), "k10temp": ("tdie", "tctl"),
              "zenpower": ("tdie", "tctl"), "cpu_thermal": (), "cpu-thermal": (), "soc_thermal": (),
              "acpitz": ()}
    for key, labels in prefer.items():
        sensors = [s for s in temps.get(key, []) if s.current and 0 < s.current < 150]
        if not sensors:
            continue
        for want in labels:
            for s in sensors:
                if s.label.lower().startswith(want):
                    return s.current
        return sensors[0].current
    return None


STATUS_DE = {"running": "Wird ausgeführt", "sleeping": "Ruhend", "idle": "Leerlauf", "stopped": "Angehalten",
             "zombie": "Zombie", "disk-sleep": "Wartet auf E/A", "tracing-stop": "Debugging", "dead": "Beendet",
             "parked": "Geparkt", "waking": "Wacht auf"}


# --------------------------------------------------------------------------- Hintergrund-Sammler
def gpu_sample():
    """Liefert Liste von GPUs: name, util (%), mem_used, mem_total (Bytes), temp."""
    gpus = []
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                 "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3).stdout
            for line in out.strip().splitlines():
                p = [x.strip() for x in line.split(",")]
                if len(p) >= 5:
                    num = lambda s: float(s) if s.replace(".", "", 1).isdigit() else 0.0
                    gpus.append(dict(name=p[0], util=num(p[1]), mem_used=num(p[2]) * 2 ** 20,
                                     mem_total=num(p[3]) * 2 ** 20, temp=num(p[4]) or None))
        except (OSError, subprocess.SubprocessError):
            pass
    for busy in sorted(glob.glob("/sys/class/drm/card[0-9]*/device/gpu_busy_percent")):
        dev = os.path.dirname(busy)
        try:
            util = float(read_file(busy, "0") or 0)
        except ValueError:
            continue
        temp = None
        for t in glob.glob(dev + "/hwmon/hwmon*/temp1_input"):
            try:
                temp = int(read_file(t)) / 1000
            except ValueError:
                pass
        to_i = lambda s: int(s) if s.isdigit() else 0
        gpus.append(dict(name="GPU (%s)" % os.path.basename(os.path.dirname(dev)), util=util,
                         mem_used=to_i(read_file(dev + "/mem_info_vram_used")),
                         mem_total=to_i(read_file(dev + "/mem_info_vram_total")), temp=temp))
    return gpus


class Worker(threading.Thread):
    """Sammelt Prozessliste und GPU-Daten, ohne die Oberflaeche zu blockieren."""
    ATTRS = ["pid", "name", "username", "status", "cpu_percent", "memory_info", "num_threads", "nice",
             "cmdline", "io_counters"]

    def __init__(self):
        super().__init__(daemon=True)
        self.interval = 1.0
        self.lock = threading.Lock()
        self.latest, self.gpus, self.seq = [], [], 0
        self._stop = threading.Event()
        self._io_prev, self._t_prev = {}, time.monotonic()
        self.ncpu = psutil.cpu_count() or 1
        self.procs_enabled = True  # aus, solange das Fenster im Tray versteckt ist (spart CPU)

    def stop(self):
        self._stop.set()

    def run(self):
        while not self._stop.is_set():
            t0 = time.monotonic()
            try:
                rows = self.collect() if self.procs_enabled else None
                gpus = gpu_sample()
                with self.lock:
                    self.gpus = gpus
                    if rows is not None:
                        self.latest = rows
                        self.seq += 1
            except Exception as exc:  # Sammler darf nie sterben
                print("Sammler-Fehler:", exc, file=sys.stderr)
            self._stop.wait(max(0.2, self.interval - (time.monotonic() - t0)))

    def collect(self):
        now = time.monotonic()
        dt = max(now - self._t_prev, 1e-3)
        self._t_prev = now
        rows, io_now = [], {}
        for p in psutil.process_iter(self.ATTRS):
            i = p.info
            mem = i["memory_info"].rss if i["memory_info"] else 0
            io_rate = 0.0
            if i["io_counters"]:
                tot = i["io_counters"].read_bytes + i["io_counters"].write_bytes
                io_now[i["pid"]] = tot
                if i["pid"] in self._io_prev:
                    io_rate = max(0.0, (tot - self._io_prev[i["pid"]]) / dt)
            name = i["name"] or "?"
            cmd = " ".join(i["cmdline"] or []) or "[%s]" % name
            rows.append(dict(pid=i["pid"], name=name, user=i["username"] or "?",
                             status=STATUS_DE.get(i["status"], i["status"] or "?"),
                             cpu=(i["cpu_percent"] or 0.0) / self.ncpu, mem=mem, io=io_rate,
                             threads=i["num_threads"] or 0, nice=i["nice"] if i["nice"] is not None else 0,
                             cmd=cmd))
        self._io_prev = io_now
        return rows


# --------------------------------------------------------------------------- Widgets
class Graph(QtWidgets.QWidget):
    """Verlaufsdiagramm mit einer oder mehreren Serien (60 Messpunkte)."""

    def __init__(self, colors, fixed_max=100.0, fmt=fmt_pct, mini=False, min_scale=1.0):
        super().__init__()
        self.colors, self.fixed_max, self.fmt, self.mini, self.min_scale = colors, fixed_max, fmt, mini, min_scale
        self.series = [deque([0.0] * HISTORY, maxlen=HISTORY) for _ in colors]
        if not mini:
            self.setMinimumHeight(110)
            self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, mini)

    def push(self, *vals):
        for s, v in zip(self.series, vals):
            s.append(float(v))
        self.update()

    def scale_max(self):
        if self.fixed_max:
            return self.fixed_max
        m = max(self.min_scale, max(max(s) for s in self.series))
        base = 10 ** math.floor(math.log10(m))
        for f in (1, 2, 5, 10):
            if base * f >= m:
                return base * f
        return m

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        r = QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        rad = 4 if self.mini else 7
        frame = QtGui.QPainterPath()
        frame.addRoundedRect(r, rad, rad)
        p.fillPath(frame, QtGui.QColor("#12141a"))
        p.setClipPath(frame)
        main = QtGui.QColor(self.colors[0])
        if not self.mini:
            gc = QtGui.QColor(main)
            gc.setAlpha(28)
            p.setPen(QtGui.QPen(gc, 1))
            for i in range(1, 10):
                x = r.left() + r.width() * i / 10
                p.drawLine(QtCore.QPointF(x, r.top()), QtCore.QPointF(x, r.bottom()))
            for i in range(1, 4):
                y = r.top() + r.height() * i / 4
                p.drawLine(QtCore.QPointF(r.left(), y), QtCore.QPointF(r.right(), y))
        mx = self.scale_max()
        for si, s in enumerate(self.series):
            col = QtGui.QColor(self.colors[si])
            pts = [QtCore.QPointF(r.left() + r.width() * i / (HISTORY - 1),
                                  r.bottom() - (r.height() - 2) * min(v / mx, 1.0)) for i, v in enumerate(s)]
            line = QtGui.QPainterPath(pts[0])
            for pt in pts[1:]:
                line.lineTo(pt)
            area = QtGui.QPainterPath(line)
            area.lineTo(r.bottomRight())
            area.lineTo(r.bottomLeft())
            area.closeSubpath()
            grad = QtGui.QLinearGradient(0, r.top(), 0, r.bottom())
            c1, c2 = QtGui.QColor(col), QtGui.QColor(col)
            c1.setAlpha(120 if si == 0 else 45)
            c2.setAlpha(12)
            grad.setColorAt(0, c1)
            grad.setColorAt(1, c2)
            p.fillPath(area, QtGui.QBrush(grad))
            pen = QtGui.QPen(col, 1.3 if self.mini else 1.7)
            if si > 0:
                pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(line)
        p.setClipping(False)
        bc = QtGui.QColor(main)
        bc.setAlpha(150)
        p.setPen(QtGui.QPen(bc, 1))
        p.drawRoundedRect(r, rad, rad)
        if not self.mini:
            f = p.font()
            f.setPixelSize(11)
            p.setFont(f)
            p.setPen(QtGui.QColor(DIM))
            inner = r.adjusted(8, 5, -8, -5)
            p.drawText(inner, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight, self.fmt(mx))
            p.drawText(inner, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight, "0")
            p.drawText(inner, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft, "60 Sekunden")


class SegBar(QtWidgets.QWidget):
    """Segmentierter Balken (z. B. Speicherzusammensetzung)."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self.setFixedHeight(26)

    def set_parts(self, parts):  # [(anteil, farbe, alpha)]
        self.parts = parts
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        r = QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QtGui.QPainterPath()
        path.addRoundedRect(r, 6, 6)
        p.setClipPath(path)
        p.fillRect(r, QtGui.QColor("#12141a"))
        x = r.left()
        for frac, color, alpha in self.parts:
            w = r.width() * frac
            c = QtGui.QColor(color)
            c.setAlpha(alpha)
            p.fillRect(QtCore.QRectF(x, r.top(), w, r.height()), c)
            x += w
        p.setClipping(False)
        c = QtGui.QColor(C_MEM)
        c.setAlpha(150)
        p.setPen(c)
        p.drawRoundedRect(r, 6, 6)


class DeviceCard(QtWidgets.QFrame):
    """Eintrag in der linken Geraeteliste der Leistungsseite."""

    def __init__(self, title, color, on_click):
        super().__init__()
        self.setObjectName("card")
        self.on_click = on_click
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        self.mini = Graph([color], mini=True)
        self.mini.setFixedSize(66, 42)
        lay.addWidget(self.mini)
        col = QtWidgets.QVBoxLayout()
        col.setSpacing(1)
        self.title = QtWidgets.QLabel(title)
        self.title.setStyleSheet("font-size:14px; font-weight:600;")
        self.sub = QtWidgets.QLabel("")
        self.sub.setObjectName("dim")
        for w in (self.title, self.sub):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            col.addWidget(w)
        lay.addLayout(col, 1)

    def set_selected(self, on):
        self.setProperty("selected", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, e):
        self.on_click(self)


class Panel(QtWidgets.QWidget):
    """Basis fuer eine Detailansicht der Leistungsseite."""

    def __init__(self, title, subtitle, color):
        super().__init__()
        self.card_title, self.color = title, color
        self.card = None
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(26, 18, 26, 18)
        v.setSpacing(10)
        head = QtWidgets.QHBoxLayout()
        t = QtWidgets.QLabel(title)
        t.setObjectName("h1")
        s = QtWidgets.QLabel(subtitle)
        s.setObjectName("sub")
        s.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        head.addWidget(t)
        head.addWidget(s, 1)
        v.addLayout(head)
        self.body = QtWidgets.QVBoxLayout()
        self.body.setSpacing(6)
        v.addLayout(self.body, 1)
        self.grid = QtWidgets.QGridLayout()
        self.grid.setHorizontalSpacing(30)
        self.grid.setVerticalSpacing(10)
        v.addLayout(self.grid)
        self.stats = {}

    def caption(self, text):
        lab = QtWidgets.QLabel(text)
        lab.setObjectName("dim")
        self.body.addWidget(lab)
        return lab

    def add_stats(self, *pairs):
        for key, label in pairs:
            i = len(self.stats)
            box = QtWidgets.QVBoxLayout()
            box.setSpacing(0)
            lab = QtWidgets.QLabel(label)
            lab.setObjectName("dim")
            val = QtWidgets.QLabel("–")
            val.setObjectName("statValue")
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            box.addWidget(lab)
            box.addWidget(val)
            self.grid.addLayout(box, i // 4, i % 4)
            self.stats[key] = val

    def set(self, key, text):
        self.stats[key].setText(str(text))

    def refresh(self, ctx):
        raise NotImplementedError


class CpuPanel(Panel):
    def __init__(self):
        super().__init__("CPU", cpu_model(), C_CPU)
        n = psutil.cpu_count() or 1
        row = QtWidgets.QHBoxLayout()
        self.cap = QtWidgets.QLabel("Auslastung in %")
        self.cap.setObjectName("dim")
        self.toggle = QtWidgets.QPushButton("Logische Prozessoren anzeigen")
        self.toggle.clicked.connect(self.switch)
        row.addWidget(self.cap)
        row.addStretch()
        row.addWidget(self.toggle)
        self.body.addLayout(row)
        self.stack = QtWidgets.QStackedWidget()
        self.graph = Graph([C_CPU])
        self.stack.addWidget(self.graph)
        cores = QtWidgets.QWidget()
        g = QtWidgets.QGridLayout(cores)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(5)
        cols = max(1, math.ceil(math.sqrt(n * 1.6)))
        self.core_graphs = []
        for i in range(n):
            cg = Graph([C_CPU], mini=True)
            cg.setMinimumSize(40, 30)
            cg.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
            cg.setToolTip("CPU %d" % i)
            cg.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            g.addWidget(cg, i // cols, i % cols)
            self.core_graphs.append(cg)
        self.stack.addWidget(cores)
        self.body.addWidget(self.stack, 1)
        self.add_stats(("util", "Auslastung"), ("freq", "Geschwindigkeit"), ("procs", "Prozesse"),
                       ("threads", "Threads"), ("uptime", "Betriebszeit"), ("temp", "Temperatur"),
                       ("cores", "Kerne / logische Prozessoren"), ("load", "Systemlast (1/5/15 min)"))
        self.set("cores", "%s / %s" % (psutil.cpu_count(logical=False) or "?", n))
        psutil.cpu_percent(percpu=True)

    def switch(self):
        i = 1 - self.stack.currentIndex()
        self.stack.setCurrentIndex(i)
        self.toggle.setText("Gesamtauslastung anzeigen" if i else "Logische Prozessoren anzeigen")

    def refresh(self, ctx):
        per = psutil.cpu_percent(percpu=True)
        total = sum(per) / max(len(per), 1)
        ctx["cpu"] = total
        self.graph.push(total)
        for g, v in zip(self.core_graphs, per):
            g.push(v)
        self.card.mini.push(total)
        freq = ""
        try:
            f = psutil.cpu_freq()
            if f and f.current:
                freq = "%s GHz" % de(f.current / 1000, 2)
        except Exception:
            pass
        temp = cpu_temperature()
        ctx["cpu_temp"] = temp
        sub = "%s  %s" % (fmt_pct(total), freq)
        self.card.sub.setText(sub + ("  (%d °C)" % temp if temp else ""))
        self.set("util", fmt_pct(total))
        self.set("freq", freq or "–")
        self.set("procs", ctx["nprocs"])
        self.set("threads", ctx["nthreads"])
        self.set("uptime", fmt_uptime(time.time() - psutil.boot_time()))
        self.set("temp", "%d °C" % temp if temp else "–")
        try:
            self.set("load", "  ".join(de(x, 2) for x in os.getloadavg()))
        except OSError:
            pass


class MemPanel(Panel):
    def __init__(self):
        super().__init__("Arbeitsspeicher", fmt_bytes(psutil.virtual_memory().total), C_MEM)
        self.caption("Speicherauslastung")
        self.graph = Graph([C_MEM])
        self.body.addWidget(self.graph, 1)
        self.caption("Zusammensetzung:  in Verwendung  ·  Cache/Puffer  ·  frei")
        self.bar = SegBar()
        self.body.addWidget(self.bar)
        self.add_stats(("used", "In Verwendung"), ("avail", "Verfügbar"), ("cache", "Cache / Puffer"),
                       ("free", "Frei"), ("swap", "Swap verwendet"), ("swaptot", "Swap gesamt"),
                       ("total", "Gesamt"), ("pct", "Auslastung"))

    def refresh(self, ctx):
        m, s = psutil.virtual_memory(), psutil.swap_memory()
        ctx["mem"] = m.percent
        used = m.total - m.available
        cache = getattr(m, "cached", 0) + getattr(m, "buffers", 0)
        self.graph.push(m.percent)
        self.card.mini.push(m.percent)
        self.card.sub.setText("%s / %s (%s)" % (fmt_bytes(used), fmt_bytes(m.total), fmt_pct(m.percent)))
        cfrac = min(cache, m.available) / m.total
        self.bar.set_parts([(used / m.total, C_MEM, 220), (cfrac, C_MEM, 90)])
        self.set("used", fmt_bytes(used))
        self.set("avail", fmt_bytes(m.available))
        self.set("cache", fmt_bytes(cache))
        self.set("free", fmt_bytes(m.free))
        self.set("swap", fmt_bytes(s.used))
        self.set("swaptot", fmt_bytes(s.total))
        self.set("total", fmt_bytes(m.total))
        self.set("pct", fmt_pct(m.percent))


def partitions_of(disk):
    """Eingehaengte Dateisysteme, die auf dem Datentraeger liegen (inkl. LVM/LUKS, eine Ebene)."""
    found, seen = [], set()
    for part in psutil.disk_partitions(all=False):
        real = os.path.basename(os.path.realpath(part.device))
        names = [real] + [os.path.basename(x) for x in glob.glob("/sys/class/block/%s/slaves/*" % real)]
        if any(n.startswith(disk) for n in names) and part.device not in seen:
            seen.add(part.device)
            found.append(part.mountpoint)
    return found


def list_disks():
    """Aktuell vorhandene physische Datentraeger (ohne Partitionen, Loop-Geraete, leere Kartenleser)."""
    try:
        io = psutil.disk_io_counters(perdisk=True) or {}
    except Exception:
        io = {}
    found = []
    for name in io:
        if not os.path.exists("/sys/block/" + name) or name.startswith(("loop", "ram", "zram", "dm-", "sr", "fd")):
            continue
        if read_file("/sys/block/%s/size" % name, "0") in ("", "0"):
            continue
        found.append(name)
    return sorted(found)


def list_nics():
    stats = psutil.net_if_stats()
    nics = [n for n, s in stats.items() if s.isup and n != "lo" and not n.startswith("veth")]
    return sorted(nics or [n for n in stats if n != "lo"])


def disk_kind(name):
    sysdir = os.path.realpath("/sys/block/" + name)
    if "/usb" in sysdir or read_file("/sys/block/%s/removable" % name) == "1":
        return "USB"
    if name.startswith("nvme"):
        return "SSD (NVMe)"
    return "HDD" if read_file("/sys/block/%s/queue/rotational" % name) == "1" else "SSD"


class DiskPanel(Panel):
    def __init__(self, name):
        sysb = "/sys/block/%s/device/" % name
        parts = (read_file(sysb + "vendor"), read_file(sysb + "model"))
        model = " ".join(x for x in parts if x and not x.lower().startswith("0x")) or name  # keine Hex-IDs
        super().__init__("Datenträger (%s)" % name, model, C_DISK)
        self.name = name
        self.kind = disk_kind(name)
        self.caption("Aktive Zeit")
        self.g_active = Graph([C_DISK])
        self.body.addWidget(self.g_active, 3)
        self.caption("Übertragungsrate  (— Lesen   - - Schreiben)")
        self.g_rate = Graph([C_DISK, "#c8f7d8"], fixed_max=None, fmt=fmt_rate, min_scale=100 * 1024)
        self.body.addWidget(self.g_rate, 2)
        self.mount_box = QtWidgets.QVBoxLayout()
        self.mount_box.setSpacing(4)
        self.body.addLayout(self.mount_box)
        self.mounts = {}  # Einhaengepunkt -> (Zeile, Balken, Info)
        self.add_stats(("active", "Aktive Zeit"), ("read", "Lesen"), ("write", "Schreiben"), ("cap", "Kapazität"),
                       ("kind", "Typ"), ("rtot", "Gelesen gesamt"), ("wtot", "Geschrieben gesamt"))
        try:
            self.set("cap", fmt_bytes(int(read_file("/sys/block/%s/size" % name, "0")) * 512))
        except ValueError:
            pass
        self.set("kind", self.kind)
        self.prev = None
        self.n = 0

    def showEvent(self, e):
        super().showEvent(e)
        self.update_mounts()

    def update_mounts(self):
        """Eingehaengte Partitionen aktualisieren - auch wenn ein Laufwerk erst spaeter eingehaengt wird."""
        mps = partitions_of(self.name)[:4]
        if mps != list(self.mounts):
            for row, _, _ in self.mounts.values():
                row.deleteLater()
            self.mounts = {}
            for mp in mps:
                row = QtWidgets.QWidget()
                h = QtWidgets.QHBoxLayout(row)
                h.setContentsMargins(0, 0, 0, 0)
                lab = QtWidgets.QLabel(mp)
                lab.setMinimumWidth(150)
                lab.setToolTip(mp)
                bar = QtWidgets.QProgressBar()
                bar.setTextVisible(False)
                info = QtWidgets.QLabel("")
                info.setObjectName("dim")
                info.setMinimumWidth(210)
                h.addWidget(lab)
                h.addWidget(bar, 1)
                h.addWidget(info)
                self.mount_box.addWidget(row)
                self.mounts[mp] = (row, bar, info)
        for mp, (_, bar, info) in self.mounts.items():
            try:
                u = psutil.disk_usage(mp)
                bar.setValue(int(u.percent))
                info.setText("%s frei von %s (%s belegt)" % (fmt_bytes(u.free), fmt_bytes(u.total), fmt_pct(u.percent)))
            except OSError:
                pass

    def refresh(self, ctx):
        cur = ctx["disks"].get(self.name)
        if not cur:
            return
        active = rd = wr = 0.0
        if self.prev:
            dt = ctx["dt"]
            rd = max(0, cur.read_bytes - self.prev.read_bytes) / dt
            wr = max(0, cur.write_bytes - self.prev.write_bytes) / dt
            busy = getattr(cur, "busy_time", 0) - getattr(self.prev, "busy_time", 0)
            active = max(0.0, min(100.0, busy / (dt * 10)))
        self.prev = cur
        self.g_active.push(active)
        self.g_rate.push(rd, wr)
        self.card.mini.push(active)
        self.card.sub.setText("%s  ·  %s" % (self.kind, fmt_pct(active)))
        self.set("active", fmt_pct(active))
        self.set("read", fmt_rate(rd))
        self.set("write", fmt_rate(wr))
        self.set("rtot", fmt_bytes(cur.read_bytes))
        self.set("wtot", fmt_bytes(cur.write_bytes))
        if self.n % 2 == 0 and self.isVisible():
            self.update_mounts()
        self.n += 1


class NetPanel(Panel):
    def __init__(self, nic):
        kind = "WLAN" if nic.startswith("wl") else "Ethernet" if nic.startswith(("en", "eth")) else "Netzwerk"
        super().__init__("%s (%s)" % (kind, nic), socket.gethostname(), C_NET)
        self.card_title = kind
        self.nic = nic
        self.caption("Datendurchsatz  (— Empfangen   - - Senden)")
        self.graph = Graph([C_NET, "#ffe3b8"], fixed_max=None, fmt=fmt_bits, min_scale=100 * 1000 / 8)
        self.body.addWidget(self.graph, 1)
        self.add_stats(("rx", "Empfangen"), ("tx", "Senden"), ("ip4", "IPv4-Adresse"), ("speed", "Verbindung"),
                       ("rxtot", "Empfangen gesamt"), ("txtot", "Gesendet gesamt"), ("ip6", "IPv6-Adresse"),
                       ("mac", "MAC-Adresse"))
        self.stats["ip6"].setStyleSheet("font-size:13px;")
        self.prev = None
        self.n = 0

    def refresh(self, ctx):
        cur = ctx["nets"].get(self.nic)
        if not cur:
            return
        rx = tx = 0.0
        if self.prev:
            rx = max(0, cur.bytes_recv - self.prev.bytes_recv) / ctx["dt"]
            tx = max(0, cur.bytes_sent - self.prev.bytes_sent) / ctx["dt"]
        self.prev = cur
        self.graph.push(rx, tx)
        self.card.mini.push(min(100.0, 100 * (rx + tx) / max(self.graph.scale_max(), 1)))
        self.card.sub.setText("↓ %s  ↑ %s" % (fmt_bits(rx), fmt_bits(tx)))
        self.set("rx", fmt_bits(rx))
        self.set("tx", fmt_bits(tx))
        self.set("rxtot", fmt_bytes(cur.bytes_recv))
        self.set("txtot", fmt_bytes(cur.bytes_sent))
        if self.n % 10 == 0:
            ip4 = ip6 = mac = "–"
            for a in psutil.net_if_addrs().get(self.nic, []):
                if a.family == socket.AF_INET:
                    ip4 = a.address
                elif a.family == socket.AF_INET6 and ip6 == "–":
                    ip6 = a.address.split("%")[0]
                elif a.family == psutil.AF_LINK:
                    mac = a.address
            st = psutil.net_if_stats().get(self.nic)
            self.set("ip4", ip4)
            self.set("ip6", ip6)
            self.set("mac", mac)
            self.set("speed", ("%d Mbit/s" % st.speed if st and st.speed else "aktiv") if st and st.isup
                     else "getrennt")
        self.n += 1


class GpuPanel(Panel):
    def __init__(self, idx, name):
        super().__init__("GPU %d" % idx, name, C_GPU)
        self.idx = idx
        self.caption("Auslastung")
        self.g_util = Graph([C_GPU])
        self.body.addWidget(self.g_util, 3)
        self.caption("Grafikspeicher")
        self.g_mem = Graph([C_GPU])
        self.body.addWidget(self.g_mem, 2)
        self.add_stats(("util", "Auslastung"), ("vram", "Grafikspeicher"), ("temp", "Temperatur"))

    def refresh(self, ctx):
        if self.idx >= len(ctx["gpus"]):
            return
        g = ctx["gpus"][self.idx]
        mp = 100 * g["mem_used"] / g["mem_total"] if g["mem_total"] else 0
        self.g_util.push(g["util"])
        self.g_mem.push(mp)
        self.card.mini.push(g["util"])
        t = "%d °C" % g["temp"] if g["temp"] else "–"
        self.card.sub.setText("%s  (%s)" % (fmt_pct(g["util"]), t))
        self.set("util", fmt_pct(g["util"]))
        self.set("vram", "%s / %s" % (fmt_bytes(g["mem_used"]), fmt_bytes(g["mem_total"])) if g["mem_total"]
                 else "–")
        self.set("temp", t)


# --------------------------------------------------------------------------- Prozesstabelle
COLS = [("Name", "name", 210), ("PID", "pid", 70), ("Benutzer", "user", 100), ("Status", "status", 120),
        ("CPU", "cpu", 80), ("Arbeitsspeicher", "mem", 120), ("Datenträger", "io", 105),
        ("Threads", "threads", 70), ("Nice", "nice", 55), ("Befehlszeile", "cmd", 300)]
NUMERIC = {"pid", "cpu", "mem", "io", "threads", "nice"}
HEAT_COLOR = {"cpu": C_CPU, "mem": C_MEM, "io": C_DISK}


class ProcModel(QtCore.QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.total_mem = psutil.virtual_memory().total
        self.totals = {"cpu": "", "mem": "", "io": ""}

    def rowCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else len(COLS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            title, key, _ = COLS[section]
            return "%s\n%s" % (self.totals[key], title) if self.totals.get(key) else title
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row, key = self.rows[index.row()], COLS[index.column()][1]
        v = row[key]
        if role == Qt.ItemDataRole.DisplayRole:
            if key == "cpu":
                return "%s %%" % de(v)
            if key == "mem":
                return fmt_bytes(v)
            if key == "io":
                return fmt_rate(v) if v >= 1024 else "0 KB/s"
            return str(v)
        if role == SORT_ROLE:
            return v.lower() if isinstance(v, str) else v
        if role == HEAT_ROLE:
            if key == "cpu":
                return min(1.0, v / 40)
            if key == "mem":
                return min(1.0, 5 * v / self.total_mem)
            if key == "io":
                return min(1.0, v / (30 * 2 ** 20))
            return None
        if role == Qt.ItemDataRole.ToolTipRole and key in ("cmd", "name"):
            return row["cmd"]
        return None

    def refresh(self, snap, cpu_total, mem_pct):
        new = {r["pid"]: r for r in snap}
        for i in range(len(self.rows) - 1, -1, -1):
            if self.rows[i]["pid"] not in new:
                self.beginRemoveRows(QtCore.QModelIndex(), i, i)
                del self.rows[i]
                self.endRemoveRows()
        have = set()
        for i, r in enumerate(self.rows):
            self.rows[i] = new[r["pid"]]
            have.add(r["pid"])
        add = [r for pid, r in new.items() if pid not in have]
        if add:
            n = len(self.rows)
            self.beginInsertRows(QtCore.QModelIndex(), n, n + len(add) - 1)
            self.rows.extend(add)
            self.endInsertRows()
        if self.rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, len(COLS) - 1))
        self.totals = {"cpu": fmt_pct(cpu_total), "mem": fmt_pct(mem_pct),
                       "io": fmt_rate(sum(r["io"] for r in self.rows))}
        self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, len(COLS) - 1)


class ProcFilter(QtCore.QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.text, self.only_mine = "", False
        self.setSortRole(SORT_ROLE)
        self.setDynamicSortFilter(True)

    def set_filter(self, text=None, only_mine=None):
        if text is not None:
            self.text = text.lower().strip()
        if only_mine is not None:
            self.only_mine = only_mine
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        r = self.sourceModel().rows[row]
        if self.only_mine and r["user"] != ME:
            return False
        t = self.text
        return not t or t in r["name"].lower() or t in r["cmd"].lower() or t == str(r["pid"]) \
            or t in r["user"].lower()


class HeatDelegate(QtWidgets.QStyledItemDelegate):
    """Zeichnet Zellen selbst - inkl. Windows-typischer Einfaerbung nach Auslastung."""

    def paint(self, painter, option, index):
        painter.save()
        r = option.rect
        key = COLS[index.column()][1]
        if option.state & QtWidgets.QStyle.StateFlag.State_Selected:
            painter.fillRect(r, QtGui.QColor(76, 194, 255, 70))
        else:
            heat = index.data(HEAT_ROLE)
            if heat is not None:
                c = QtGui.QColor(HEAT_COLOR[key])
                c.setAlphaF(0.07 + 0.6 * float(heat))
                painter.fillRect(r.adjusted(0, 0, -1, -1), c)
            elif option.state & QtWidgets.QStyle.StateFlag.State_MouseOver:
                painter.fillRect(r, QtGui.QColor(255, 255, 255, 10))
        painter.setPen(QtGui.QColor(TEXT if key in ("name", "cpu", "mem", "io") else "#b9bfcc"))
        inner = r.adjusted(10, 0, -10, 0)
        text = option.fontMetrics.elidedText(str(index.data() or ""), Qt.TextElideMode.ElideRight, inner.width())
        align = Qt.AlignmentFlag.AlignRight if key in NUMERIC else Qt.AlignmentFlag.AlignLeft
        painter.drawText(inner, align | Qt.AlignmentFlag.AlignVCenter, text)
        painter.restore()


def page_header(title, *widgets):
    row = QtWidgets.QHBoxLayout()
    lab = QtWidgets.QLabel(title)
    lab.setObjectName("h1")
    row.addWidget(lab)
    row.addStretch()
    for w in widgets:
        row.addWidget(w)
    return row


def run_root(args, parent):
    """Fuehrt einen Befehl mit Administratorrechten aus (grafische Passwortabfrage via pkexec)."""
    if not shutil.which("pkexec"):
        QtWidgets.QMessageBox.warning(parent, "Keine Berechtigung",
                                      "Dafür sind Administratorrechte nötig, 'pkexec' wurde aber nicht gefunden.")
        return
    subprocess.Popen(["pkexec"] + args)


class ProcessPage(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 14)
        v.setSpacing(12)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Suchen nach Name, PID, Benutzer …   (Strg+F)")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(320)
        self.mine = QtWidgets.QCheckBox("Nur meine Prozesse")
        self.kill_btn = QtWidgets.QPushButton("Task beenden")
        self.kill_btn.setObjectName("danger")
        self.kill_btn.setEnabled(False)
        v.addLayout(page_header("Prozesse", self.search, self.mine, self.kill_btn))

        self.model, self.proxy = ProcModel(), ProcFilter()
        self.proxy.setSourceModel(self.model)
        self.table = QtWidgets.QTableView()
        self.table.setModel(self.proxy)
        self.table.setItemDelegate(HeatDelegate(self.table))
        self.table.setShowGrid(False)
        self.table.setMouseTracking(True)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
        hh = self.table.horizontalHeader()
        hh.setMinimumHeight(48)
        hh.setStretchLastSection(True)
        hh.setHighlightSections(False)
        for i, (_, _, w) in enumerate(COLS):
            self.table.setColumnWidth(i, w)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(4, Qt.SortOrder.DescendingOrder)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.menu)
        v.addWidget(self.table, 1)

        self.search.textChanged.connect(lambda t: self.proxy.set_filter(text=t))
        self.mine.toggled.connect(lambda on: self.proxy.set_filter(only_mine=on))
        self.kill_btn.clicked.connect(lambda: self.send(signal.SIGTERM))
        self.table.selectionModel().selectionChanged.connect(
            lambda *_: self.kill_btn.setEnabled(bool(self.selected())))
        QtGui.QShortcut(QtGui.QKeySequence("Ctrl+F"), self, self.search.setFocus)
        QtGui.QShortcut(QtGui.QKeySequence("Delete"), self.table, lambda: self.send(signal.SIGTERM))

    def selected(self):
        rows = []
        for idx in self.table.selectionModel().selectedRows():
            rows.append(self.model.rows[self.proxy.mapToSource(idx).row()])
        return rows

    def send(self, sig):
        denied = []
        for r in self.selected():
            try:
                os.kill(r["pid"], sig)
            except PermissionError:
                denied.append(str(r["pid"]))
            except ProcessLookupError:
                pass
        if denied:
            ans = QtWidgets.QMessageBox.question(
                self, "Administratorrechte erforderlich",
                "%d Prozess(e) gehören einem anderen Benutzer.\nMit Administratorrechten fortfahren?" % len(denied))
            if ans == QtWidgets.QMessageBox.StandardButton.Yes:
                run_root(["kill", "-%d" % int(sig)] + denied, self)

    def renice(self, value):
        for r in self.selected():
            try:
                psutil.Process(r["pid"]).nice(value)
            except psutil.AccessDenied:
                run_root(["renice", "-n", str(value), "-p", str(r["pid"])], self)
            except psutil.Error:
                pass

    def open_location(self):
        for r in self.selected()[:1]:
            try:
                subprocess.Popen(["xdg-open", os.path.dirname(psutil.Process(r["pid"]).exe())])
            except (psutil.Error, OSError):
                QtWidgets.QMessageBox.information(self, "Dateipfad", "Der Pfad konnte nicht ermittelt werden.")

    def menu(self, pos):
        sel = self.selected()
        if not sel:
            return
        m = QtWidgets.QMenu(self)
        m.addAction("Task beenden  (SIGTERM)", lambda: self.send(signal.SIGTERM))
        m.addAction("Sofort beenden  (SIGKILL)", lambda: self.send(signal.SIGKILL))
        m.addSeparator()
        m.addAction("Anhalten", lambda: self.send(signal.SIGSTOP))
        m.addAction("Fortsetzen", lambda: self.send(signal.SIGCONT))
        pm = m.addMenu("Priorität festlegen")
        for label, val in (("Sehr hoch (-15)", -15), ("Hoch (-5)", -5), ("Normal (0)", 0), ("Niedrig (5)", 5),
                           ("Sehr niedrig (15)", 15)):
            pm.addAction(label, lambda v=val: self.renice(v))
        m.addSeparator()
        m.addAction("Dateipfad öffnen", self.open_location)
        cb = QtWidgets.QApplication.clipboard()
        m.addAction("PID kopieren", lambda: cb.setText(str(sel[0]["pid"])))
        m.addAction("Befehlszeile kopieren", lambda: cb.setText(sel[0]["cmd"]))
        m.exec(self.table.viewport().mapToGlobal(pos))


# --------------------------------------------------------------------------- Leistung
class PerformancePage(QtWidgets.QWidget):
    def __init__(self, gpus):
        super().__init__()
        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(10, 12, 0, 0)
        h.setSpacing(0)
        side = QtWidgets.QWidget()
        self.side_lay = QtWidgets.QVBoxLayout(side)
        self.side_lay.setContentsMargins(4, 4, 8, 4)
        self.side_lay.setSpacing(3)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidget(side)
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(265)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        h.addWidget(scroll)
        self.stack = QtWidgets.QStackedWidget()
        h.addWidget(self.stack, 1)

        # Reihenfolge: CPU, GPU(s), Arbeitsspeicher, Datentraeger, Netzwerk
        self.fixed = [CpuPanel()] + [GpuPanel(i, g["name"]) for i, g in enumerate(gpus)] + [MemPanel()]
        self.disks, self.nets = {}, {}
        for p in self.fixed:
            self._attach(p)
        self.last_scan = 0.0
        self.sync_devices()
        self.select(self.fixed[0].card)

    @property
    def panels(self):
        return self.fixed + [self.disks[k] for k in sorted(self.disks)] + [self.nets[k] for k in sorted(self.nets)]

    def _attach(self, p):
        p.card = DeviceCard(p.card_title, p.color, self.select)
        p.card.panel = p
        self.stack.addWidget(p)

    def _sync(self, current, wanted, factory):
        changed = False
        for key in [k for k in current if k not in wanted]:
            p = current.pop(key)
            if self.stack.currentWidget() is p:
                self.select(self.fixed[0].card)
            self.stack.removeWidget(p)
            p.card.deleteLater()
            p.deleteLater()
            changed = True
        for key in wanted:
            if key not in current:
                try:
                    p = factory(key)
                except Exception as exc:
                    print("Gerät %s nicht lesbar: %s" % (key, exc), file=sys.stderr)
                    continue
                self._attach(p)
                current[key] = p
                changed = True
        return changed

    def sync_devices(self):
        """Neu angesteckte bzw. entfernte Datentraeger und Netzwerkkarten erkennen."""
        self.last_scan = time.monotonic()
        changed = self._sync(self.disks, list_disks(), DiskPanel)
        changed |= self._sync(self.nets, list_nics(), NetPanel)
        if changed or self.side_lay.count() == 0:
            while self.side_lay.count():
                self.side_lay.takeAt(0)
            for p in self.panels:
                self.side_lay.addWidget(p.card)
            self.side_lay.addStretch()

    def select(self, card):
        for p in self.panels:
            p.card.set_selected(p.card is card)
        self.stack.setCurrentWidget(card.panel)

    def refresh(self, ctx):
        if time.monotonic() - self.last_scan >= 2:
            self.sync_devices()
        try:
            ctx["disks"] = psutil.disk_io_counters(perdisk=True) or {}
        except Exception:
            ctx["disks"] = {}
        ctx["nets"] = psutil.net_io_counters(pernic=True)
        for p in self.panels:
            try:
                p.refresh(ctx)
            except Exception as exc:
                print("Panel-Fehler (%s): %s" % (p.card_title, exc), file=sys.stderr)


# --------------------------------------------------------------------------- Dienste / Autostart
def make_table(headers, widths):
    t = QtWidgets.QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setShowGrid(False)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(30)
    t.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
    t.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
    t.horizontalHeader().setStretchLastSection(True)
    t.horizontalHeader().setHighlightSections(False)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    for i, w in enumerate(widths):
        t.setColumnWidth(i, w)
    return t


def fill_table(table, rows, color_col=None, colors=None):
    table.setSortingEnabled(False)
    table.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            item = QtWidgets.QTableWidgetItem(text)
            if c == color_col and colors:
                item.setForeground(QtGui.QColor(colors.get(text, DIM)))
            table.setItem(r, c, item)
    table.setSortingEnabled(True)


class ServicesPage(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.loaded = False
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 14)
        v.setSpacing(12)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Dienst suchen …")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(260)
        btns = []
        for label, action in (("Starten", "start"), ("Beenden", "stop"), ("Neu starten", "restart")):
            b = QtWidgets.QPushButton(label)
            b.clicked.connect(lambda _=False, a=action: self.act(a))
            btns.append(b)
        reload_btn = QtWidgets.QPushButton("Aktualisieren")
        reload_btn.clicked.connect(self.load)
        v.addLayout(page_header("Dienste", self.search, *btns, reload_btn))
        self.table = make_table(["Name", "Status", "Zustand", "Beschreibung"], [320, 110, 110])
        v.addWidget(self.table, 1)
        self.search.textChanged.connect(self.apply_filter)

    def load(self):
        self.loaded = True
        rows = []
        if shutil.which("systemctl"):
            try:
                out = subprocess.run(["systemctl", "list-units", "--type=service", "--all", "--no-legend", "--plain",
                                      "--no-pager"], capture_output=True, text=True, timeout=8).stdout
                for line in out.splitlines():
                    p = line.split(None, 4)
                    if len(p) >= 4 and p[0].endswith(".service"):
                        rows.append([p[0][:-8], p[2], p[3], p[4] if len(p) > 4 else ""])
            except (OSError, subprocess.SubprocessError):
                pass
        if not rows:
            rows = [["–", "", "", "systemd wurde nicht gefunden oder liefert keine Dienste."]]
        fill_table(self.table, rows, 1, {"active": C_DISK, "failed": "#ff6b6b", "activating": C_NET})
        self.apply_filter()

    def apply_filter(self):
        t = self.search.text().lower()
        for r in range(self.table.rowCount()):
            hit = any(t in (self.table.item(r, c).text().lower()) for c in (0, 3))
            self.table.setRowHidden(r, not hit)

    def act(self, action):
        r = self.table.currentRow()
        if r < 0 or self.table.item(r, 0).text() == "–":
            return
        subprocess.Popen(["systemctl", action, self.table.item(r, 0).text() + ".service"])
        QtCore.QTimer.singleShot(2500, self.load)


def parse_desktop(path):
    d, section = {}, False
    for line in read_file(path).splitlines():
        line = line.strip()
        if line.startswith("["):
            section = line == "[Desktop Entry]"
        elif section and "=" in line and not line.startswith("#"):
            k, val = line.split("=", 1)
            d.setdefault(k.strip(), val.strip())
    return d


class AutostartPage(QtWidgets.QWidget):
    USER_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "autostart")
    SYS_DIR = "/etc/xdg/autostart"

    def __init__(self):
        super().__init__()
        self.loaded = False
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 14)
        v.setSpacing(12)
        toggle = QtWidgets.QPushButton("Aktivieren / Deaktivieren")
        toggle.clicked.connect(self.toggle)
        reload_btn = QtWidgets.QPushButton("Aktualisieren")
        reload_btn.clicked.connect(self.load)
        v.addLayout(page_header("Autostart", toggle, reload_btn))
        self.table = make_table(["Name", "Status", "Quelle", "Befehl"], [280, 110, 110])
        v.addWidget(self.table, 1)
        self.files = {}

    def load(self):
        self.loaded = True
        self.files = {}
        for d in (self.SYS_DIR, self.USER_DIR):  # Benutzer-Eintraege ueberschreiben System-Eintraege
            for path in sorted(glob.glob(os.path.join(d, "*.desktop"))):
                self.files[os.path.basename(path)] = path
        rows = []
        for fname, path in sorted(self.files.items()):
            e = parse_desktop(path)
            off = e.get("Hidden", "").lower() == "true" or e.get("X-GNOME-Autostart-enabled", "").lower() == "false"
            rows.append([e.get("Name", fname), "Deaktiviert" if off else "Aktiviert",
                         "Benutzer" if path.startswith(self.USER_DIR) else "System", e.get("Exec", "")])
            rows[-1].append(fname)
        self.keys = {r[0]: r[4] for r in rows}
        fill_table(self.table, [r[:4] for r in rows], 1, {"Aktiviert": C_DISK})

    def toggle(self):
        r = self.table.currentRow()
        if r < 0:
            return
        fname = self.keys.get(self.table.item(r, 0).text())
        disable = self.table.item(r, 1).text() == "Aktiviert"
        if not fname:
            return
        target = os.path.join(self.USER_DIR, fname)
        try:
            os.makedirs(self.USER_DIR, exist_ok=True)
            lines = [l for l in read_file(self.files[fname]).splitlines()
                     if not l.startswith(("Hidden=", "X-GNOME-Autostart-enabled="))]
            if disable:
                i = lines.index("[Desktop Entry]") + 1 if "[Desktop Entry]" in lines else len(lines)
                lines.insert(i, "Hidden=true")
            with open(target, "w") as f:
                f.write("\n".join(lines) + "\n")
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self, "Autostart", "Änderung fehlgeschlagen:\n%s" % exc)
        self.load()


# --------------------------------------------------------------------------- Systemintegration
APP_ID = "pulse-taskmanager"
_CONFIG = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
_DATA = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
AUTOSTART_FILE = os.path.join(_CONFIG, "autostart", APP_ID + ".desktop")
MENU_FILE = os.path.join(_DATA, "applications", APP_ID + ".desktop")
ICON_FILE = os.path.join(_DATA, "icons", "hicolor", "256x256", "apps", APP_ID + ".png")


def launch_command():
    """Befehl, mit dem sich Pulse selbst wieder starten laesst (AppImage, Bundle oder Skript)."""
    if os.environ.get("APPIMAGE"):
        return [os.environ["APPIMAGE"]]
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, os.path.abspath(__file__)]


def desktop_exec(args):
    out = []
    for a in args:
        if a and all(c.isalnum() or c in "@%+=:,./-_" for c in a):
            out.append(a)
        else:
            esc = a.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
            out.append('"%s"' % esc.replace("\\", "\\\\"))
    return " ".join(out)


def write_desktop_file(path, extra_args, autostart):
    os.makedirs(os.path.dirname(ICON_FILE), exist_ok=True)
    make_icon(256).save(ICON_FILE, "PNG")
    lines = ["[Desktop Entry]", "Type=Application", "Name=Pulse Task-Manager", "GenericName=Task-Manager",
             "Comment=Prozesse, Leistung, Dienste und Autostart überwachen",
             "Exec=" + desktop_exec(launch_command() + extra_args), "Icon=" + ICON_FILE,
             "Categories=System;Monitor;", "Keywords=task;process;prozess;monitor;cpu;ram;",
             "Terminal=false", "StartupWMClass=pulse"]
    if autostart:
        lines += ["X-GNOME-Autostart-enabled=true", "X-KDE-autostart-after=panel"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(path, 0o755)


def desktop_enabled(path):
    if not os.path.exists(path):
        return False
    e = parse_desktop(path)
    return e.get("Hidden", "").lower() != "true" and e.get("X-GNOME-Autostart-enabled", "").lower() != "false"


def make_tray_icon(history, size=64):
    """Tray-Symbol mit kleinem Live-Verlauf der CPU-Auslastung."""
    pm = QtGui.QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    cur = history[-1] if history else 0
    color = QtGui.QColor(ACCENT if cur < 60 else C_NET if cur < 85 else "#ff5c5c")
    r = QtCore.QRectF(3, 3, size - 6, size - 6)
    frame = QtGui.QPainterPath()
    frame.addRoundedRect(r, size * 0.18, size * 0.18)
    p.fillPath(frame, QtGui.QColor("#1b1e25"))
    p.setClipPath(frame)
    vals = list(history)[-16:] or [0]
    vals = [vals[0]] * (16 - len(vals)) + vals
    # Grundlinie bei 18 %, damit das Symbol auch im Leerlauf gut erkennbar ist
    pts = [QtCore.QPointF(r.left() + r.width() * i / 15,
                          r.bottom() - r.height() * (0.18 + 0.72 * min(v, 100) / 100)) for i, v in enumerate(vals)]
    area = QtGui.QPainterPath(pts[0])
    for pt in pts[1:]:
        area.lineTo(pt)
    line = QtGui.QPainterPath(area)
    area.lineTo(r.bottomRight())
    area.lineTo(r.bottomLeft())
    fill = QtGui.QColor(color)
    fill.setAlpha(130)
    p.fillPath(area, fill)
    pen = QtGui.QPen(color, size / 12)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawPath(line)
    p.setClipping(False)
    p.setPen(QtGui.QPen(color, size / 20))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(frame)
    p.end()
    return QtGui.QIcon(pm)


# --------------------------------------------------------------------------- Hauptfenster
class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QtCore.QSettings("Pulse", "pulse")
        self.cpu_hist = deque(maxlen=16)
        self.quitting = False
        self.setWindowTitle("Pulse – Task-Manager")
        self.resize(1240, 780)
        self.worker = Worker()
        self.worker.start()
        self.seen_seq = -1
        self.nprocs = self.nthreads = 0

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        outer = QtWidgets.QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        h = QtWidgets.QHBoxLayout()
        h.setSpacing(0)
        outer.addLayout(h, 1)

        nav = QtWidgets.QWidget()
        nav.setObjectName("nav")
        nav.setFixedWidth(190)
        nl = QtWidgets.QVBoxLayout(nav)
        nl.setContentsMargins(10, 14, 10, 12)
        nl.setSpacing(4)
        brand = QtWidgets.QLabel("◉  Pulse")
        brand.setObjectName("brand")
        nl.addWidget(brand)
        self.stack = QtWidgets.QStackedWidget()
        self.proc_page = ProcessPage()
        self.perf_page = PerformancePage(gpu_sample())
        self.svc_page, self.auto_page = ServicesPage(), AutostartPage()
        self.group = QtWidgets.QButtonGroup(self)
        for i, (label, page) in enumerate((("▤   Prozesse", self.proc_page), ("◔   Leistung", self.perf_page),
                                           ("⚙   Dienste", self.svc_page), ("➜   Autostart", self.auto_page))):
            b = QtWidgets.QPushButton(label)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, n=i: self.show_page(n))
            self.group.addButton(b, i)
            nl.addWidget(b)
            self.stack.addWidget(page)
        nl.addStretch()
        lab = QtWidgets.QLabel("System")
        lab.setObjectName("dim")
        nl.addWidget(lab)
        self.cb_tray = QtWidgets.QCheckBox("Symbol im Tray")
        self.cb_tray.setToolTip("Pulse läuft beim Schließen im Infobereich weiter und ist per Klick sofort da.")
        self.cb_auto = QtWidgets.QCheckBox("Bei Anmeldung starten")
        self.cb_auto.setToolTip("Startet Pulse beim Anmelden unsichtbar im Tray.")
        self.cb_menu = QtWidgets.QCheckBox("Im Anwendungsmenü")
        self.cb_menu.setToolTip("Legt einen Eintrag im Startmenü/Anwendungsmenü an.")
        for cb in (self.cb_tray, self.cb_auto, self.cb_menu):
            nl.addWidget(cb)
        nl.addSpacing(10)
        lab = QtWidgets.QLabel("Aktualisierung")
        lab.setObjectName("dim")
        nl.addWidget(lab)
        self.speed = QtWidgets.QComboBox()
        for name, sec in (("Schnell (0,5 s)", 0.5), ("Normal (1 s)", 1.0), ("Langsam (2 s)", 2.0),
                          ("Angehalten", 0)):
            self.speed.addItem(name, sec)
        self.speed.setCurrentIndex(1)
        self.speed.currentIndexChanged.connect(self.set_speed)
        nl.addWidget(self.speed)
        h.addWidget(nav)
        h.addWidget(self.stack, 1)
        self.footer = QtWidgets.QLabel("")
        self.footer.setObjectName("footer")
        outer.addWidget(self.footer)

        self.last_t = time.monotonic()
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        self.show_page(1)  # Start immer mit "Leistung"
        QtCore.QTimer.singleShot(250, self.tick)
        self.setup_integration()

    # ---------------------------------------------------------------- Tray & Systemintegration
    def setup_integration(self):
        self.tray = None
        if QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QtWidgets.QSystemTrayIcon(make_tray_icon([0]), self)
            self.tray.setToolTip("Pulse Task-Manager")
            menu = QtWidgets.QMenu()
            menu.addAction("Pulse öffnen", self.show_window)
            menu.addAction("Leistung", lambda: self.show_window(1))
            menu.addAction("Prozesse", lambda: self.show_window(0))
            menu.addSeparator()
            self.act_auto = menu.addAction("Bei Anmeldung starten")
            self.act_auto.setCheckable(True)
            self.act_auto.toggled.connect(self.set_autostart)
            menu.addSeparator()
            menu.addAction("Beenden", self.quit_app)
            self.tray_menu = menu
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(self.tray_clicked)
        else:
            self.act_auto = None
            self.cb_tray.setEnabled(False)
            self.cb_tray.setToolTip("Kein Infobereich gefunden (unter GNOME z. B. die Erweiterung "
                                    "„AppIndicator“ installieren).")
        self.cb_tray.setChecked(bool(self.tray) and self.settings.value("tray", True, type=bool))
        self.cb_auto.setChecked(desktop_enabled(AUTOSTART_FILE))
        self.cb_menu.setChecked(os.path.exists(MENU_FILE))
        self.cb_tray.toggled.connect(self.set_tray)
        self.cb_auto.toggled.connect(self.set_autostart)
        self.cb_menu.toggled.connect(self.set_menu_entry)
        self.set_tray(self.cb_tray.isChecked())
        self.sync_checks()
        # Wurde das AppImage verschoben, die vorhandenen Eintraege auf den neuen Pfad aktualisieren
        try:
            if desktop_enabled(AUTOSTART_FILE):
                write_desktop_file(AUTOSTART_FILE, ["--tray"], True)
            if os.path.exists(MENU_FILE):
                write_desktop_file(MENU_FILE, [], False)
        except OSError:
            pass

    def tray_active(self):
        return bool(self.tray) and self.tray.isVisible()

    def sync_checks(self):
        auto = desktop_enabled(AUTOSTART_FILE)
        for w, val in ((self.cb_auto, auto), (self.act_auto, auto), (self.cb_menu, os.path.exists(MENU_FILE))):
            if w is not None and w.isChecked() != val:
                w.blockSignals(True)
                w.setChecked(val)
                w.blockSignals(False)
        if self.auto_page.loaded:
            self.auto_page.load()

    def set_tray(self, on):
        if not self.tray:
            return
        self.settings.setValue("tray", bool(on))
        self.tray.setVisible(bool(on))

    def set_autostart(self, on):
        try:
            if on:
                write_desktop_file(AUTOSTART_FILE, ["--tray"], True)
            elif os.path.exists(AUTOSTART_FILE):
                os.remove(AUTOSTART_FILE)
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self, "Autostart", "Änderung fehlgeschlagen:\n%s" % exc)
        self.sync_checks()

    def set_menu_entry(self, on):
        try:
            if on:
                write_desktop_file(MENU_FILE, [], False)
            elif os.path.exists(MENU_FILE):
                os.remove(MENU_FILE)
            if shutil.which("update-desktop-database"):
                subprocess.Popen(["update-desktop-database", os.path.dirname(MENU_FILE)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self, "Anwendungsmenü", "Änderung fehlgeschlagen:\n%s" % exc)
        self.sync_checks()

    def tray_clicked(self, reason):
        if reason == QtWidgets.QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible() and not self.isMinimized():
                self.hide_to_tray()
            else:
                self.show_window()

    def show_window(self, page=None):
        self.worker.procs_enabled = True
        if page is not None:
            self.show_page(page)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        QtCore.QTimer.singleShot(50, self.tick)

    def hide_to_tray(self):
        self.hide()
        self.worker.procs_enabled = False
        if not self.settings.value("tray_hint_shown", False, type=bool):
            self.settings.setValue("tray_hint_shown", True)
            self.tray.showMessage("Pulse läuft weiter", "Klick auf das Symbol öffnet Pulse wieder. "
                                  "Beenden über das Rechtsklick-Menü.", make_tray_icon(self.cpu_hist), 6000)

    def quit_app(self):
        self.quitting = True
        self.worker.stop()
        if self.tray:
            self.tray.hide()
        QtWidgets.QApplication.quit()

    def update_tray(self, ctx):
        self.cpu_hist.append(ctx["cpu"])
        if not self.tray_active():
            return
        self.tray.setIcon(make_tray_icon(self.cpu_hist))
        tip = "Pulse  ·  CPU %s" % fmt_pct(ctx["cpu"])
        if ctx.get("cpu_temp"):
            tip += " (%d °C)" % ctx["cpu_temp"]
        tip += "  ·  RAM %s" % fmt_pct(ctx["mem"])
        if ctx.get("gpus"):
            tip += "  ·  GPU %s" % fmt_pct(ctx["gpus"][0]["util"])
        self.tray.setToolTip(tip)

    def show_page(self, n):
        self.group.button(n).setChecked(True)
        self.stack.setCurrentIndex(n)
        page = self.stack.currentWidget()
        if hasattr(page, "loaded") and not page.loaded:
            page.load()

    def set_speed(self, _):
        sec = self.speed.currentData()
        if sec:
            self.worker.interval = sec
            self.timer.start(int(sec * 1000))
        else:
            self.timer.stop()

    def tick(self):
        now = time.monotonic()
        ctx = dict(dt=max(now - self.last_t, 1e-3), nprocs=self.nprocs, nthreads=self.nthreads, cpu=0.0, mem=0.0)
        self.last_t = now
        with self.worker.lock:
            seq, snap, ctx["gpus"] = self.worker.seq, self.worker.latest, self.worker.gpus
        self.perf_page.refresh(ctx)
        self.update_tray(ctx)
        if not self.isVisible():
            return
        if seq != self.seen_seq:
            self.seen_seq = seq
            self.nprocs, self.nthreads = len(snap), sum(r["threads"] for r in snap)
            self.proc_page.model.refresh(snap, ctx["cpu"], ctx["mem"])
        self.footer.setText("Prozesse: %d      Threads: %d      CPU: %s      Arbeitsspeicher: %s      "
                            "Betriebszeit: %s      %s@%s" % (self.nprocs, self.nthreads, fmt_pct(ctx["cpu"]),
                                                             fmt_pct(ctx["mem"]),
                                                             fmt_uptime(time.time() - psutil.boot_time()), ME,
                                                             socket.gethostname()))

    def closeEvent(self, e):
        if not self.quitting and self.tray_active():
            e.ignore()
            self.hide_to_tray()
            return
        e.accept()
        self.quit_app()


def make_icon(size=256):
    """Zeichnet das Programmsymbol (Pulslinie auf dunkler Kachel)."""
    pm = QtGui.QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    s = size / 256.0
    grad = QtGui.QLinearGradient(0, 0, 0, size)
    grad.setColorAt(0, QtGui.QColor("#2a2f3a"))
    grad.setColorAt(1, QtGui.QColor("#12141a"))
    p.setBrush(QtGui.QBrush(grad))
    p.setPen(QtGui.QPen(QtGui.QColor(ACCENT), 6 * s))
    p.drawRoundedRect(QtCore.QRectF(10 * s, 10 * s, 236 * s, 236 * s), 52 * s, 52 * s)
    pts = [(34, 140), (84, 140), (104, 84), (132, 190), (156, 112), (172, 140), (222, 140)]
    path = QtGui.QPainterPath(QtCore.QPointF(pts[0][0] * s, pts[0][1] * s))
    for x, y in pts[1:]:
        path.lineTo(x * s, y * s)
    pen = QtGui.QPen(QtGui.QColor(ACCENT), 15 * s)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    p.end()
    return pm


def main():
    start_hidden = "--tray" in sys.argv[1:]
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Pulse")
    app.setDesktopFileName(APP_ID)
    app.setWindowIcon(QtGui.QIcon(make_icon()))
    app.setQuitOnLastWindowClosed(False)

    # Nur eine Instanz: laeuft Pulse schon, wird dessen Fenster nach vorne geholt
    server_name = "%s-%d" % (APP_ID, os.getuid())
    sock = QtNetwork.QLocalSocket()
    sock.connectToServer(server_name)
    if sock.waitForConnected(300):
        if not start_hidden:
            sock.write(b"show")
            sock.waitForBytesWritten(300)
        sock.disconnectFromServer()
        return 0
    QtNetwork.QLocalServer.removeServer(server_name)
    server = QtNetwork.QLocalServer()
    server.listen(server_name)

    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    win = MainWindow()

    def on_connection():
        conn = server.nextPendingConnection()
        if conn is None:
            return
        conn.waitForReadyRead(300)
        if bytes(conn.readAll().data()).startswith(b"show"):
            win.show_window()
        conn.disconnectFromServer()

    server.newConnection.connect(on_connection)
    if start_hidden and win.tray_active():
        win.worker.procs_enabled = False
    else:
        win.show()
    code = app.exec()
    server.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
