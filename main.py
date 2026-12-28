import sys
from datetime import datetime, timedelta, timezone

import requests
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal, QRectF, QPointF
from PyQt5.QtGui import (
    QFont, QPainter, QColor, QPen, QBrush, QPainterPath, QPolygonF
)
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
    QVBoxLayout, QHBoxLayout, QGridLayout, QSizePolicy, QGraphicsDropShadowEffect
)
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

# -----------------------------------------------------------------------------
# CẤU HÌNH
# -----------------------------------------------------------------------------
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
LATITUDE = 10.8231
LONGITUDE = 106.6297
VIETNAM_TZ = timezone(timedelta(hours=7))
REFRESH_INTERVAL_MS = 20 * 60 * 1000

# Bảng màu retro: giấy ngà, mực xanh đậm, cam đất, vàng mù tạt và xanh ngọc.
COLORS = {
    "paper": "#F1EBDD",
    "paper_light": "#FBF7EF",
    "ink": "#24352F",
    "ink_soft": "#52635A",
    "line": "#263A32",
    "green": "#426B5A",
    "green_dark": "#2D5144",
    "mint": "#B8D1C1",
    "teal": "#4B8982",
    "orange": "#C96F49",
    "yellow": "#E4B84F",
    "pink": "#D98B78",
    "muted": "#7F897D",
    "white": "#FFFDF7",
}

WEATHER_CODES = {
    0: "Trời quang",
    1: "Ít mây",
    2: "Mây rải rác",
    3: "Nhiều mây",
    45: "Sương mù",
    48: "Sương mù đóng băng",
    51: "Mưa phùn nhẹ",
    53: "Mưa phùn",
    55: "Mưa phùn dày",
    56: "Mưa phùn lạnh nhẹ",
    57: "Mưa phùn lạnh",
    61: "Mưa nhỏ",
    63: "Mưa vừa",
    65: "Mưa lớn",
    66: "Mưa lạnh nhẹ",
    67: "Mưa lạnh lớn",
    71: "Tuyết nhẹ",
    73: "Tuyết vừa",
    75: "Tuyết lớn",
    77: "Mưa tuyết",
    80: "Mưa rào nhẹ",
    81: "Mưa rào vừa",
    82: "Mưa rào mạnh",
    85: "Mưa tuyết rào nhẹ",
    86: "Mưa tuyết rào mạnh",
    95: "Dông",
    96: "Dông kèm mưa đá",
    99: "Dông mạnh kèm mưa đá",
}


def weather_description(code):
    try:
        return WEATHER_CODES.get(int(code), "Chưa xác định")
    except (TypeError, ValueError):
        return "Chưa xác định"


def vietnamese_weekday(dt, short=False):
    names = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]
    short_names = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]
    return (short_names if short else names)[dt.weekday()]


# -----------------------------------------------------------------------------
# TIỆN ÍCH GIAO DIỆN
# -----------------------------------------------------------------------------
def add_hard_shadow(widget, offset=4):
    """Bóng đổ cứng kiểu in lụa/đồ họa retro."""
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(0)
    shadow.setOffset(offset, offset)
    shadow.setColor(QColor(36, 53, 47, 85))
    widget.setGraphicsEffect(shadow)


class PatternFrame(QFrame):
    """Khung trang trí chấm halftone và sọc hình học, không dùng ảnh nền."""
    def __init__(self, pattern="dots", parent=None):
        super().__init__(parent)
        self.pattern = pattern
        self.setAttribute(Qt.WA_StyledBackground, True)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(COLORS["green"]))
        painter.setOpacity(0.10)
        if self.pattern == "dots":
            for x in range(max(14, self.width() - 105), self.width() - 8, 11):
                for y in range(12, min(self.height() - 8, 90), 11):
                    painter.drawEllipse(QPointF(x, y), 1.7, 1.7)
        elif self.pattern == "stripes":
            painter.setPen(QPen(QColor(COLORS["orange"]), 3))
            for x in range(12, self.width(), 18):
                painter.drawLine(x, 5, x - 45, self.height() - 5)
        painter.end()


class DeviceIcon(QWidget):
    """Icon thiết bị vector có trạng thái bật/tắt rõ ràng."""
    def __init__(self, kind, color, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.color = QColor(color)
        self.is_active = False
        self.setFixedSize(48, 48)
        self.setToolTip("Biểu tượng đổi màu và hình dạng theo trạng thái thiết bị")

    def set_active(self, active):
        active = bool(active)
        if self.is_active != active:
            self.is_active = active
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.width() / 48.0, self.height() / 48.0)

        ink = QColor(COLORS["ink"])
        inactive = QColor("#B9B6AA")
        accent = self.color if self.is_active else inactive
        active_accent = self.is_active
        pen = QPen(ink, 2.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(QBrush(accent))

        if self.kind == "light":
            # Bóng đèn sáng có quầng tia; khi tắt chuyển xám và mất tia sáng.
            p.drawEllipse(QRectF(14, 7, 20, 21))
            p.drawLine(19, 29, 29, 29)
            p.drawLine(19, 33, 29, 33)
            p.drawLine(21, 37, 27, 37)
            if active_accent:
                p.setPen(QPen(QColor(COLORS["orange"]), 2.6, Qt.SolidLine, Qt.RoundCap))
                for x1, y1, x2, y2 in (
                    (24, 0, 24, 3), (7, 11, 10, 14), (38, 14, 41, 11),
                    (5, 25, 9, 25), (39, 25, 43, 25), (12, 4, 15, 7), (33, 7, 36, 4)
                ):
                    p.drawLine(x1, y1, x2, y2)

        elif self.kind == "fan":
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QRectF(7, 7, 34, 34))
            p.setBrush(QBrush(accent))
            p.drawEllipse(QRectF(20, 20, 8, 8))
            blade_pen = QPen(ink if active_accent else QColor("#77796F"), 2.0,
                             Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            p.setPen(blade_pen)
            for angle in (0, 120, 240):
                p.save()
                p.translate(24, 24)
                p.rotate(angle)
                blade = QPainterPath()
                blade.moveTo(0, -3)
                blade.cubicTo(-7, -10, -5, -19, 1, -17)
                blade.cubicTo(7, -14, 5, -7, 2, -2)
                p.drawPath(blade)
                p.restore()
            p.setPen(pen)
            p.drawLine(24, 41, 24, 46)
            if active_accent:
                p.setPen(QPen(QColor(COLORS["teal"]), 2.0, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(QRectF(2, 2, 44, 44), 20 * 16, 52 * 16)
                p.drawArc(QRectF(2, 2, 44, 44), 200 * 16, 52 * 16)

        elif self.kind == "ac":
            p.drawRoundedRect(QRectF(4, 7, 40, 19), 4, 4)
            p.setBrush(Qt.NoBrush)
            p.drawLine(12, 16, 36, 16)
            p.drawLine(12, 21, 29, 21)
            if active_accent:
                airflow = QPen(QColor(COLORS["teal"]), 2.6, Qt.SolidLine, Qt.RoundCap)
                p.setPen(airflow)
                for x in (13, 24, 35):
                    path = QPainterPath(QPointF(x, 30))
                    path.cubicTo(x - 4, 33, x + 4, 36, x, 40)
                    p.drawPath(path)
            else:
                p.setPen(QPen(QColor("#88877C"), 2.3, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(13, 31, 35, 31)
            p.setPen(pen)
            p.drawLine(9, 44, 39, 44)

        elif self.kind == "tv":
            p.drawRoundedRect(QRectF(4, 8, 40, 29), 5, 5)
            p.setBrush(QBrush(QColor(COLORS["yellow"]) if active_accent else QColor("#D5D1C6")))
            p.drawRoundedRect(QRectF(9, 13, 30, 19), 2, 2)
            if active_accent:
                p.setPen(QPen(QColor(COLORS["orange"]), 2.0, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(15, 26, 21, 19)
                p.drawLine(21, 19, 27, 25)
                p.drawLine(27, 25, 34, 17)
            else:
                p.setPen(QPen(QColor("#8B8A80"), 2.2, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(18, 22, 30, 22)
            p.setPen(pen)
            p.setBrush(QBrush(accent))
            p.drawEllipse(QRectF(35, 33, 3, 3))
            p.drawLine(18, 42, 30, 42)
        p.end()


class WeatherIcon(QWidget):
    """Biểu tượng thời tiết vector, nét đậm và hiển thị nhất quán trên Windows."""
    def __init__(self, code=2, size=58, parent=None):
        super().__init__(parent)
        self.code = int(code or 0)
        self.setFixedSize(size, size)

    def set_code(self, code):
        try:
            self.code = int(code)
        except (TypeError, ValueError):
            self.code = 2
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = min(self.width(), self.height()) / 64.0
        p.scale(s, s)
        ink = QColor(COLORS["ink"])
        sun = QColor(COLORS["yellow"])
        cloud = QColor(COLORS["white"])
        rain = QColor(COLORS["teal"])
        pen = QPen(ink, 2.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(QBrush(sun))

        is_fog = self.code in (45, 48)
        is_snow = self.code in (71, 73, 75, 77, 85, 86)
        is_thunder = self.code >= 95
        is_rain = self.code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82)
        is_cloudy = self.code in (1, 2, 3) or is_fog or is_rain or is_snow or is_thunder

        if self.code == 0 or self.code == 1:
            p.drawEllipse(QRectF(19, 15, 26, 26))
            for angle in range(0, 360, 45):
                import math
                a = math.radians(angle)
                x1, y1 = 32 + math.cos(a) * 17, 28 + math.sin(a) * 17
                x2, y2 = 32 + math.cos(a) * 23, 28 + math.sin(a) * 23
                p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
            if self.code == 0:
                p.end()
                return

        if is_cloudy:
            p.setBrush(QBrush(cloud))
            path = QPainterPath()
            path.moveTo(13, 47)
            path.cubicTo(5, 47, 4, 36, 12, 32)
            path.cubicTo(13, 23, 25, 19, 32, 26)
            path.cubicTo(40, 20, 53, 25, 53, 35)
            path.cubicTo(63, 37, 62, 49, 52, 49)
            path.closeSubpath()
            p.drawPath(path)

        if is_fog:
            p.setPen(QPen(rain, 3.2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(13, 54, 51, 54)
            p.drawLine(19, 59, 44, 59)
        elif is_thunder:
            p.setPen(QPen(ink, 2.3, Qt.SolidLine, Qt.RoundJoin))
            p.setBrush(QBrush(sun))
            p.drawPolygon(QPolygonF([QPointF(34, 43), QPointF(24, 58), QPointF(32, 58), QPointF(28, 64), QPointF(44, 48), QPointF(36, 48)]))
        elif is_snow:
            p.setPen(QPen(rain, 2.2, Qt.SolidLine, Qt.RoundCap))
            for x in (22, 39):
                p.drawLine(x - 5, 54, x + 5, 54)
                p.drawLine(x, 49, x, 59)
                p.drawLine(x - 4, 50, x + 4, 58)
                p.drawLine(x - 4, 58, x + 4, 50)
        elif is_rain:
            p.setPen(QPen(rain, 3.5, Qt.SolidLine, Qt.RoundCap))
            for x in (20, 32, 44):
                p.drawLine(x + 2, 52, x - 2, 60)
        p.end()


# -----------------------------------------------------------------------------
# LẤY DỮ LIỆU THỜI TIẾT
# -----------------------------------------------------------------------------
class WeatherWorker(QThread):
    succeeded = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def run(self):
        params = {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,wind_speed_10m",
            "hourly": "temperature_2m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min",
            "timezone": "Asia/Ho_Chi_Minh",
            "past_hours": 12,
            "forecast_hours": 1,
            "forecast_days": 7,
        }
        try:
            response = requests.get(WEATHER_URL, params=params, timeout=15)
            response.raise_for_status()
            payload = response.json()
            if not all(key in payload for key in ("current", "hourly", "daily")):
                raise ValueError("Dịch vụ thời tiết không trả về đủ dữ liệu.")
            self.succeeded.emit(payload)
        except requests.RequestException as exc:
            self.failed.emit(f"Không thể tải dữ liệu thời tiết: {exc}")
        except (ValueError, KeyError, TypeError) as exc:
            self.failed.emit(f"Dữ liệu thời tiết không hợp lệ: {exc}")


# -----------------------------------------------------------------------------
# LỊCH SỬ NHIỆT ĐỘ 12 GIỜ
# -----------------------------------------------------------------------------
class WeatherChart(FigureCanvas):
    """Biểu đồ gọn chỉ thể hiện nhiệt độ trong 12 giờ vừa qua."""
    def __init__(self, parent=None):
        self.figure = Figure(figsize=(5.2, 1.42), dpi=100, facecolor=COLORS["paper_light"])
        self.ax = self.figure.add_subplot(111)
        super().__init__(self.figure)
        self.setParent(parent)
        self.setMinimumHeight(122)
        self.setMaximumHeight(146)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.figure.subplots_adjust(left=0.075, right=0.985, top=0.88, bottom=0.27)
        self._samples = []
        self._hover_annotation = None
        self.mpl_connect("motion_notify_event", self._on_hover)
        self.setCursor(Qt.CrossCursor)
        self.setToolTip("Di chuột lên một điểm để xem nhiệt độ tại giờ đó")
        self.draw_placeholder()

    def _style_axes(self):
        self.ax.set_facecolor(COLORS["paper_light"])
        self.ax.tick_params(colors=COLORS["ink_soft"], labelsize=9, length=0, pad=5)
        for spine in self.ax.spines.values():
            spine.set_color(COLORS["line"])
            spine.set_linewidth(0.9)
        self.ax.spines["top"].set_visible(False)
        self.ax.spines["right"].set_visible(False)
        self.ax.spines["left"].set_visible(False)
        self.ax.grid(True, axis="y", color="#DED5C5", linestyle=(0, (2, 3)), linewidth=0.8)
        self.ax.set_ylabel("°C", color=COLORS["orange"], fontsize=9, fontweight="bold", rotation=0, labelpad=10)
        self.ax.yaxis.set_label_coords(-0.035, 1.02)

    def _on_hover(self, event):
        """Hiện giờ và nhiệt độ khi rê chuột gần một điểm trên đường biểu diễn."""
        annotation = self._hover_annotation
        if annotation is None or not self._samples or event.inaxes is not self.ax or event.xdata is None or event.ydata is None:
            if annotation is not None and annotation.get_visible():
                annotation.set_visible(False)
                self.draw_idle()
            return

        index = min(range(len(self._samples)), key=lambda i: abs(i - event.xdata))
        point_time, temperature = self._samples[index]
        vertical_tolerance = max(1.0, (max(v for _, v in self._samples) - min(v for _, v in self._samples)) * 0.22)
        if abs(event.xdata - index) > 0.58 or abs(event.ydata - temperature) > vertical_tolerance:
            if annotation.get_visible():
                annotation.set_visible(False)
                self.draw_idle()
            return

        annotation.xy = (index, temperature)
        annotation.set_text(f"{point_time:%H:%M}  ·  {temperature:.1f}°C")
        annotation.set_visible(True)
        self.draw_idle()

    def draw_placeholder(self):
        self._samples = []
        self._hover_annotation = None
        self.ax.clear()
        self._style_axes()
        self.ax.set_xticks([])
        self.ax.set_yticks([])
        self.ax.text(
            0.5, 0.5, "Đang chờ dữ liệu nhiệt độ 12 giờ qua...",
            color=COLORS["muted"], ha="center", va="center",
            transform=self.ax.transAxes, fontsize=10, fontweight="bold"
        )
        self.draw_idle()

    def update_data(self, hourly, current_time=None):
        times = hourly.get("time", [])
        temps = hourly.get("temperature_2m", [])
        if not times or not temps:
            self.draw_placeholder()
            return

        # API trả mốc giờ theo giờ địa phương. Chỉ lấy dữ liệu không muộn hơn
        # thời điểm hiện tại, tránh vô tình hiển thị dự báo tương lai.
        try:
            reference = datetime.strptime(current_time, "%Y-%m-%dT%H:%M") if current_time else datetime.now(VIETNAM_TZ).replace(tzinfo=None, minute=0, second=0, microsecond=0)
        except (TypeError, ValueError):
            reference = datetime.now(VIETNAM_TZ).replace(tzinfo=None, minute=0, second=0, microsecond=0)

        samples = []
        for stamp, temperature in zip(times, temps):
            try:
                point_time = datetime.strptime(stamp, "%Y-%m-%dT%H:%M")
                if temperature is None:
                    continue
                if point_time <= reference:
                    samples.append((point_time, float(temperature)))
            except (TypeError, ValueError):
                continue

        samples = samples[-12:]
        self._samples = samples
        if len(samples) < 2:
            self.draw_placeholder()
            return

        x = list(range(len(samples)))
        values = [item[1] for item in samples]
        labels = [item[0].strftime("%Hh") for item in samples]
        self.ax.clear()
        self._style_axes()

        # Đường nhiệt độ đậm, nền tô nhẹ và điểm cuối được nhấn rõ.
        baseline = min(values) - 1.8
        self.ax.fill_between(x, values, baseline, color=COLORS["yellow"], alpha=0.28, zorder=1)
        self.ax.plot(
            x, values, color=COLORS["green_dark"], linewidth=2.9,
            marker="o", markersize=4.8, markerfacecolor=COLORS["orange"],
            markeredgecolor=COLORS["ink"], markeredgewidth=0.9, zorder=3
        )
        self.ax.scatter([x[-1]], [values[-1]], s=48, color=COLORS["yellow"],
                        edgecolors=COLORS["ink"], linewidths=1.0, zorder=4)

        # Hiển thị nhãn cách quãng để biểu đồ nhỏ vẫn thoáng và dễ đọc.
        tick_positions = list(range(0, len(x), 2))
        if tick_positions[-1] != len(x) - 1:
            tick_positions.append(len(x) - 1)
        self.ax.set_xticks(tick_positions)
        self.ax.set_xticklabels([labels[i] for i in tick_positions], fontweight="bold")
        low, high = min(values), max(values)
        pad = max(1.2, (high - low) * 0.42)
        self.ax.set_ylim(low - pad, high + pad)
        self.ax.set_xlim(-0.35, len(x) - 0.65)
        self.ax.set_yticks(sorted(set(round(v, 1) for v in (low, (low + high) / 2, high))))
        self._hover_annotation = self.ax.annotate(
            "", xy=(0, 0), xytext=(0, 15), textcoords="offset points",
            ha="center", va="bottom", fontsize=9, fontweight="bold",
            color=COLORS["paper_light"],
            bbox=dict(boxstyle="round,pad=0.35", facecolor=COLORS["green_dark"],
                      edgecolor=COLORS["ink"], linewidth=1.1),
            arrowprops=dict(arrowstyle="-", color=COLORS["orange"], linewidth=1.3),
            zorder=10,
        )
        self._hover_annotation.set_visible(False)
        self.draw_idle()


# -----------------------------------------------------------------------------
# THẺ THIẾT BỊ VÀ DỰ BÁO
# -----------------------------------------------------------------------------
class DeviceCard(QFrame):
    toggled = pyqtSignal(str, bool)

    def __init__(self, name, subtitle, kind, accent, parent=None):
        super().__init__(parent)
        self.device_name = name
        self.is_on = False
        self.setObjectName("deviceCard")
        self.setProperty("accent", accent)
        self.setFixedHeight(142)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(13, 10, 13, 10)
        layout.setSpacing(5)

        top = QHBoxLayout()
        self.icon = DeviceIcon(kind, accent)
        top.addWidget(self.icon)
        top.addStretch(1)

        title = QLabel(name)
        title.setObjectName("deviceTitle")
        description = QLabel(subtitle)
        description.setObjectName("deviceSubtitle")
        description.setWordWrap(False)

        self.button = QPushButton("BẬT THIẾT BỊ")
        self.button.setObjectName("deviceButton")
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.clicked.connect(self.toggle)

        layout.addLayout(top)
        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(self.button)
        self._render_state()

    def toggle(self):
        self.set_state(not self.is_on, emit=True)

    def set_state(self, value, emit=False):
        self.is_on = bool(value)
        self._render_state()
        if emit:
            self.toggled.emit(self.device_name, self.is_on)

    def _render_state(self):
        # Trạng thái được thể hiện trực tiếp trên icon; bỏ nhãn BẬT/TẮT ở góc card.
        self.icon.set_active(self.is_on)
        self.button.setText("TẮT THIẾT BỊ" if self.is_on else "BẬT THIẾT BỊ")
        self.button.setProperty("active", self.is_on)
        self.button.style().unpolish(self.button)
        self.button.style().polish(self.button)


class ForecastCard(QFrame):
    def __init__(self, day, description, high, low, code, parent=None):
        super().__init__(parent)
        self.setObjectName("forecastCard")
        self.setMinimumWidth(90)
        self.setFixedHeight(122)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 7, 8, 7)
        layout.setSpacing(2)

        day_label = QLabel(day)
        day_label.setObjectName("forecastDay")
        day_label.setAlignment(Qt.AlignCenter)
        icon = WeatherIcon(code, 38)
        icon.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        icon_box = QHBoxLayout()
        icon_box.addStretch(1)
        icon_box.addWidget(icon)
        icon_box.addStretch(1)
        desc = QLabel(description)
        desc.setObjectName("forecastDesc")
        desc.setAlignment(Qt.AlignCenter)
        desc.setWordWrap(True)
        desc.setMinimumHeight(23)
        desc.setMaximumHeight(25)
        temps = QLabel(f"{round(high)}°  /  {round(low)}°")
        temps.setObjectName("forecastTemp")
        temps.setAlignment(Qt.AlignCenter)

        layout.addWidget(day_label)
        layout.addLayout(icon_box)
        layout.addWidget(desc)
        layout.addWidget(temps)


# -----------------------------------------------------------------------------
# CỬA SỔ CHÍNH
# -----------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Retro Home | Nhà thông minh")
        self.setMinimumSize(900, 640)
        self.weather_data = None
        self.worker = None
        self.device_cards = {}
        self._build_ui()
        self._apply_style()

        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(1000)

        self.weather_timer = QTimer(self)
        self.weather_timer.timeout.connect(self.fetch_weather)
        self.weather_timer.start(REFRESH_INTERVAL_MS)
        self.update_clock()
        self.fetch_weather()

    def _build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        page = QVBoxLayout(root)
        page.setContentsMargins(16, 9, 16, 8)
        page.setSpacing(6)

        # Header: không còn sidebar, toàn bộ diện tích dành cho dashboard.
        header = QHBoxLayout()
        header.setSpacing(12)
        brand_box = QVBoxLayout()
        brand_box.setSpacing(0)
        eyebrow = QLabel("RETRO HOME SYSTEM  /  BẢNG ĐIỀU KHIỂN")
        eyebrow.setObjectName("eyebrow")
        heading = QLabel("NHÀ THÔNG MINH")
        heading.setObjectName("mainHeading")
        brand_box.addWidget(eyebrow)
        brand_box.addWidget(heading)
        header.addLayout(brand_box)
        header.addStretch(1)

        self.connection_badge = QLabel("●  ĐANG KẾT NỐI")
        self.connection_badge.setObjectName("connectionBadge")
        header.addWidget(self.connection_badge, alignment=Qt.AlignVCenter)

        clock_box = QVBoxLayout()
        clock_box.setSpacing(0)
        self.clock_label = QLabel("--:--")
        self.clock_label.setObjectName("clock")
        self.date_label = QLabel("ĐANG TẢI NGÀY...")
        self.date_label.setObjectName("dateLabel")
        clock_box.addWidget(self.clock_label, alignment=Qt.AlignRight)
        clock_box.addWidget(self.date_label, alignment=Qt.AlignRight)
        header.addLayout(clock_box)
        page.addLayout(header)

        # Hàng thời tiết hiện tại + lịch sử nhiệt độ 12 giờ.
        top_row = QHBoxLayout()
        top_row.setSpacing(12)

        self.current_panel = PatternFrame("dots")
        self.current_panel.setObjectName("currentPanel")
        add_hard_shadow(self.current_panel, 4)
        current_layout = QVBoxLayout(self.current_panel)
        current_layout.setContentsMargins(15, 12, 15, 10)
        current_layout.setSpacing(5)

        current_top = QHBoxLayout()
        current_title = QLabel("THỜI TIẾT HIỆN TẠI")
        current_title.setObjectName("panelEyebrow")
        self.api_badge = QLabel("ĐANG TẢI")
        self.api_badge.setObjectName("apiBadge")
        current_top.addWidget(current_title)
        current_top.addStretch(1)
        current_top.addWidget(self.api_badge)
        current_layout.addLayout(current_top)

        self.city_label = QLabel("TP. HỒ CHÍ MINH")
        self.city_label.setObjectName("cityTitle")
        current_layout.addWidget(self.city_label)

        weather_main = QHBoxLayout()
        weather_text = QVBoxLayout()
        weather_text.setSpacing(0)
        self.temperature_label = QLabel("--°C")
        self.temperature_label.setObjectName("temperature")
        self.condition_label = QLabel("Đang tải dữ liệu...")
        self.condition_label.setObjectName("condition")
        self.feels_label = QLabel("Cảm giác như --°C")
        self.feels_label.setObjectName("feelsLabel")
        weather_text.addWidget(self.temperature_label)
        weather_text.addWidget(self.condition_label)
        weather_text.addWidget(self.feels_label)
        weather_main.addLayout(weather_text)
        weather_main.addStretch(1)
        self.current_icon = WeatherIcon(2, 76)
        weather_main.addWidget(self.current_icon, alignment=Qt.AlignCenter)
        current_layout.addLayout(weather_main)

        metrics = QHBoxLayout()
        metrics.setSpacing(7)
        self.humidity_value = self._metric(metrics, "ĐỘ ẨM", "--%")
        self.wind_value = self._metric(metrics, "GIÓ", "-- km/h")
        self.rain_value = self._metric(metrics, "LƯỢNG MƯA", "-- mm")
        current_layout.addLayout(metrics)
        self.updated_label = QLabel("Nguồn dữ liệu: Open-Meteo")
        self.updated_label.setObjectName("updatedLabel")
        current_layout.addWidget(self.updated_label)
        top_row.addWidget(self.current_panel, 5)

        chart_panel = QFrame()
        chart_panel.setObjectName("chartPanel")
        add_hard_shadow(chart_panel, 4)
        chart_layout = QVBoxLayout(chart_panel)
        chart_layout.setContentsMargins(13, 10, 13, 7)
        chart_layout.setSpacing(3)
        chart_header = QHBoxLayout()
        chart_title = QLabel("NHIỆT ĐỘ 12 GIỜ QUA")
        chart_title.setObjectName("panelTitle")
        chart_legend = QLabel("12 GIỜ GẦN NHẤT")
        chart_legend.setObjectName("chartLegend")
        chart_header.addWidget(chart_title)
        chart_header.addStretch(1)
        chart_header.addWidget(chart_legend)
        chart_layout.addLayout(chart_header)
        self.chart = WeatherChart()
        chart_layout.addWidget(self.chart, 1)
        top_row.addWidget(chart_panel, 5)
        self.current_panel.setFixedHeight(192)
        chart_panel.setFixedHeight(192)
        page.addLayout(top_row)

        # Thiết bị.
        device_header = QHBoxLayout()
        device_title = QLabel("ĐIỀU KHIỂN THIẾT BỊ")
        device_title.setObjectName("sectionTitle")
        self.device_count = QLabel("0 / 4 THIẾT BỊ ĐANG BẬT")
        self.device_count.setObjectName("countBadge")
        self.all_on_button = QPushButton("BẬT TẤT CẢ")
        self.all_on_button.setObjectName("smallAction")
        self.all_off_button = QPushButton("TẮT TẤT CẢ")
        self.all_off_button.setObjectName("smallActionAlt")
        self.all_on_button.setCursor(Qt.PointingHandCursor)
        self.all_off_button.setCursor(Qt.PointingHandCursor)
        self.all_on_button.clicked.connect(lambda: self.set_all_devices(True))
        self.all_off_button.clicked.connect(lambda: self.set_all_devices(False))
        device_header.addWidget(device_title)
        device_header.addStretch(1)
        device_header.addWidget(self.device_count)
        device_header.addWidget(self.all_on_button)
        device_header.addWidget(self.all_off_button)
        page.addLayout(device_header)

        device_grid = QGridLayout()
        device_grid.setSpacing(10)
        definitions = [
            ("Đèn phòng khách", "Chiếu sáng", "light", COLORS["yellow"]),
            ("Quạt", "Lưu thông không khí", "fan", COLORS["teal"]),
            ("Điều hòa", "Làm mát phòng", "ac", COLORS["mint"]),
            ("Tivi", "Giải trí", "tv", COLORS["pink"]),
        ]
        for index, (name, subtitle, kind, accent) in enumerate(definitions):
            card = DeviceCard(name, subtitle, kind, accent)
            card.toggled.connect(self.on_device_toggled)
            self.device_cards[name] = card
            device_grid.addWidget(card, 0, index)
        page.addLayout(device_grid)

        # Dự báo 7 ngày.
        forecast_header = QHBoxLayout()
        forecast_title = QLabel("DỰ BÁO 7 NGÀY")
        forecast_title.setObjectName("sectionTitle")
        self.forecast_note = QLabel("TP. HỒ CHÍ MINH  ·  NHIỆT ĐỘ CAO / THẤP")
        self.forecast_note.setObjectName("sectionNote")
        forecast_header.addWidget(forecast_title)
        forecast_header.addStretch(1)
        forecast_header.addWidget(self.forecast_note)
        page.addLayout(forecast_header)

        self.daily_layout = QHBoxLayout()
        self.daily_layout.setSpacing(8)
        page.addLayout(self.daily_layout)

        # Footer.
        footer = QHBoxLayout()
        footer_label = QLabel("DỮ LIỆU THỜI TIẾT: OPEN-METEO   •   CÔNG TẮC THIẾT BỊ ĐANG Ở CHẾ ĐỘ MÔ PHỎNG")
        footer_label.setObjectName("footerText")
        footer.addWidget(footer_label)
        footer.addStretch(1)
        self.refresh_button = QPushButton("↻  LÀM MỚI THỜI TIẾT")
        self.refresh_button.setObjectName("refreshButton")
        self.refresh_button.setCursor(Qt.PointingHandCursor)
        self.refresh_button.clicked.connect(self.fetch_weather)
        footer.addWidget(self.refresh_button)
        page.addLayout(footer)

    def _metric(self, parent_layout, title, value):
        box = QFrame()
        box.setObjectName("metricBox")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(8, 5, 8, 5)
        layout.setSpacing(0)
        title_label = QLabel(title)
        title_label.setObjectName("metricTitle")
        value_label = QLabel(value)
        value_label.setObjectName("metricValue")
        layout.addWidget(title_label)
        layout.addWidget(value_label)
        parent_layout.addWidget(box, 1)
        return value_label

    def _apply_style(self):
        self.setStyleSheet(f"""
            * {{ font-family: 'Segoe UI', 'Arial'; }}
            QWidget#root {{ background: {COLORS['paper']}; color: {COLORS['ink']}; }}
            QLabel#eyebrow {{ color: {COLORS['teal']}; font-size: 10px; font-weight: 900; letter-spacing: 1.8px; }}
            QLabel#mainHeading {{ color: {COLORS['ink']}; font-family: 'Segoe UI'; font-size: 27px; font-weight: 900; letter-spacing: 1px; }}
            QLabel#connectionBadge {{ color: {COLORS['green_dark']}; background: {COLORS['mint']}; border: 2px solid {COLORS['line']}; border-radius: 9px; padding: 6px 10px; font-size: 10px; font-weight: 900; }}
            QLabel#clock {{ color: {COLORS['orange']}; font-family: 'Consolas'; font-size: 21px; font-weight: 900; }}
            QLabel#dateLabel {{ color: {COLORS['muted']}; font-size: 10px; font-weight: 800; }}

            QFrame#currentPanel {{ background: {COLORS['mint']}; border: 2px solid {COLORS['line']}; border-radius: 12px; }}
            QLabel#panelEyebrow {{ color: {COLORS['green_dark']}; font-size: 10px; font-weight: 900; letter-spacing: 1px; }}
            QLabel#apiBadge {{ color: {COLORS['paper_light']}; background: {COLORS['green_dark']}; border: 1px solid {COLORS['line']}; border-radius: 6px; padding: 4px 8px; font-size: 9px; font-weight: 900; }}
            QLabel#cityTitle {{ color: {COLORS['ink']}; font-size: 15px; font-weight: 900; letter-spacing: 1px; }}
            QLabel#temperature {{ color: {COLORS['ink']}; font-family: 'Consolas'; font-size: 41px; font-weight: 900; }}
            QLabel#condition {{ color: {COLORS['green_dark']}; font-size: 13px; font-weight: 900; }}
            QLabel#feelsLabel {{ color: {COLORS['ink_soft']}; font-size: 10px; font-weight: 700; }}
            QLabel#updatedLabel {{ color: {COLORS['ink_soft']}; font-size: 9px; }}
            QFrame#metricBox {{ background: rgba(255,253,247,0.62); border: 1px solid {COLORS['line']}; border-radius: 6px; }}
            QLabel#metricTitle {{ color: {COLORS['muted']}; font-size: 9px; font-weight: 900; }}
            QLabel#metricValue {{ color: {COLORS['ink']}; font-family: 'Consolas'; font-size: 13px; font-weight: 900; }}

            QFrame#chartPanel {{ background: {COLORS['paper_light']}; border: 2px solid {COLORS['line']}; border-radius: 12px; }}
            QLabel#panelTitle {{ color: {COLORS['ink']}; font-size: 14px; font-weight: 900; letter-spacing: 0.8px; }}
            QLabel#chartLegend {{ color: {COLORS['ink_soft']}; font-size: 10px; font-weight: 800; }}
            QLabel#sectionTitle {{ color: {COLORS['ink']}; font-size: 15px; font-weight: 900; letter-spacing: 0.8px; }}
            QLabel#sectionNote {{ color: {COLORS['muted']}; font-size: 10px; font-weight: 800; letter-spacing: 0.4px; }}
            QLabel#countBadge {{ color: {COLORS['ink']}; background: {COLORS['yellow']}; border: 1px solid {COLORS['line']}; border-radius: 6px; padding: 5px 8px; font-size: 9px; font-weight: 900; }}

            QFrame#deviceCard {{ background: {COLORS['paper_light']}; border: 2px solid {COLORS['line']}; border-radius: 10px; }}
            QLabel#deviceTitle {{ color: {COLORS['ink']}; font-size: 13px; font-weight: 900; }}
            QLabel#deviceSubtitle {{ color: {COLORS['muted']}; font-size: 10px; }}
            QPushButton#deviceButton {{ color: {COLORS['paper_light']}; background: {COLORS['green_dark']}; border: 2px solid {COLORS['line']}; border-radius: 6px; padding: 7px 8px; font-size: 10px; font-weight: 900; }}
            QPushButton#deviceButton[active="true"] {{ color: {COLORS['ink']}; background: {COLORS['yellow']}; }}
            QPushButton#deviceButton:hover, QPushButton#smallAction:hover, QPushButton#smallActionAlt:hover, QPushButton#refreshButton:hover {{ border: 2px solid {COLORS['orange']}; }}
            QPushButton#smallAction {{ color: {COLORS['paper_light']}; background: {COLORS['green']}; border: 2px solid {COLORS['line']}; border-radius: 6px; padding: 5px 9px; font-size: 9px; font-weight: 900; }}
            QPushButton#smallActionAlt {{ color: {COLORS['ink']}; background: {COLORS['yellow']}; border: 2px solid {COLORS['line']}; border-radius: 6px; padding: 5px 9px; font-size: 9px; font-weight: 900; }}

            QFrame#forecastCard {{ background: {COLORS['paper_light']}; border: 1.5px solid {COLORS['line']}; border-radius: 8px; }}
            QLabel#forecastDay {{ color: {COLORS['green_dark']}; font-size: 11px; font-weight: 900; }}
            QLabel#forecastDesc {{ color: {COLORS['muted']}; font-size: 10px; font-weight: 700; }}
            QLabel#forecastTemp {{ color: {COLORS['ink']}; font-family: 'Consolas'; font-size: 13px; font-weight: 900; }}
            QLabel#footerText {{ color: {COLORS['muted']}; font-size: 10px; font-weight: 700; }}
            QPushButton#refreshButton {{ color: {COLORS['paper_light']}; background: {COLORS['orange']}; border: 2px solid {COLORS['line']}; border-radius: 6px; padding: 6px 10px; font-size: 9px; font-weight: 900; }}
        """)

    def update_clock(self):
        now = datetime.now(VIETNAM_TZ)
        self.clock_label.setText(now.strftime("%H:%M:%S"))
        self.date_label.setText(f"{vietnamese_weekday(now)}  ·  {now:%d/%m/%Y}")

    def on_device_toggled(self, name, state):
        active = sum(1 for card in self.device_cards.values() if card.is_on)
        self.device_count.setText(f"{active} / 4 THIẾT BỊ ĐANG BẬT")

    def set_all_devices(self, state):
        for card in self.device_cards.values():
            card.set_state(state, emit=False)
        active = sum(1 for card in self.device_cards.values() if card.is_on)
        self.device_count.setText(f"{active} / 4 THIẾT BỊ ĐANG BẬT")

    def fetch_weather(self):
        if self.worker is not None and self.worker.isRunning():
            return
        self.refresh_button.setEnabled(False)
        self.refresh_button.setText("ĐANG TẢI...")
        self.api_badge.setText("ĐANG TẢI")
        self.connection_badge.setText("●  ĐANG KẾT NỐI")
        self.worker = WeatherWorker()
        self.worker.succeeded.connect(self.on_weather_success)
        self.worker.failed.connect(self.on_weather_error)
        self.worker.finished.connect(self.on_weather_finished)
        self.worker.start()

    def on_weather_finished(self):
        self.refresh_button.setEnabled(True)
        self.refresh_button.setText("↻  LÀM MỚI THỜI TIẾT")

    def on_weather_error(self, message):
        self.api_badge.setText("MẤT KẾT NỐI")
        self.connection_badge.setText("●  NGOẠI TUYẾN")
        self.updated_label.setText(message[:130])

    def on_weather_success(self, data):
        self.weather_data = data
        current = data["current"]
        code = current.get("weather_code", 0)
        desc = weather_description(code)
        self.temperature_label.setText(f"{round(current.get('temperature_2m') or 0)}°C")
        self.condition_label.setText(desc)
        self.feels_label.setText(f"Cảm giác như {round(current.get('apparent_temperature') or 0)}°C")
        self.current_icon.set_code(code)
        self.humidity_value.setText(f"{round(current.get('relative_humidity_2m') or 0)}%")
        self.wind_value.setText(f"{(current.get('wind_speed_10m') or 0):.1f} km/h")
        self.rain_value.setText(f"{(current.get('precipitation') or 0):.1f} mm")
        self.api_badge.setText("ĐÃ CẬP NHẬT")
        self.connection_badge.setText("●  TRỰC TUYẾN")
        self.updated_label.setText("Cập nhật lúc " + datetime.now(VIETNAM_TZ).strftime("%H:%M:%S"))
        self.chart.update_data(data.get("hourly", {}), current.get("time"))
        self.populate_daily(data.get("daily", {}))

    def populate_daily(self, daily):
        while self.daily_layout.count():
            item = self.daily_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        dates = daily.get("time", [])
        codes = daily.get("weather_code", [])
        highs = daily.get("temperature_2m_max", [])
        lows = daily.get("temperature_2m_min", [])
        today = datetime.now(VIETNAM_TZ).date()
        shown = 0
        for i, date_text in enumerate(dates):
            try:
                date = datetime.strptime(date_text, "%Y-%m-%d")
            except (TypeError, ValueError):
                continue
            if date.date() < today:
                continue
            code = codes[i] if i < len(codes) else 0
            high = highs[i] if i < len(highs) and highs[i] is not None else 0
            low = lows[i] if i < len(lows) and lows[i] is not None else 0
            day_label = "HÔM NAY" if date.date() == today else f"{vietnamese_weekday(date, short=True)}  {date:%d/%m}"
            card = ForecastCard(day_label, weather_description(code), high, low, code)
            self.daily_layout.addWidget(card, 1)
            shown += 1
            if shown == 7:
                break

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            self.worker.quit()
            self.worker.wait(1500)
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Retro Home")
    app.setFont(QFont("Segoe UI", 9))
    window = MainWindow()

    # Tự chọn kích thước vừa với vùng màn hình khả dụng, không cần phóng to.
    screen = app.primaryScreen()
    if screen is not None:
        available = screen.availableGeometry()
        width = min(1180, max(900, available.width() - 40))
        height = min(710, max(640, available.height() - 24))
        window.resize(width, height)
        window.move(
            available.x() + (available.width() - width) // 2,
            available.y() + (available.height() - height) // 2,
        )
    else:
        window.resize(1160, 700)

    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
