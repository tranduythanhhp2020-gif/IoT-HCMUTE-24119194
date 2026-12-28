from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtGui import QPainter, QColor
from config import HERE


def icon(name, active):
    data = (HERE / 'assets' / (name + '.svg')).read_bytes()
    if active:
        data = data.replace(b'black', b'#00aaca' if name != 'Siren' else b'#ef202b')
    pix = QPixmap(256, 256)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    QSvgRenderer(data).render(painter)
    painter.end()
    return pix


class Controls:
    def __init__(self, ui):
        self.ui = ui
        self.auto = True
        self.manual = [False] * 3
        self.triggered = [False] * 3
        self.devices = []
        self.angle = 0
        self.phase = 0
        self.timer = QTimer(ui.controls)
        self.timer.timeout.connect(self.animate)
        self.timer.start(50)
        for i, name in enumerate(('Fan', 'Dry', 'Siren')):
            on = getattr(ui, 'btn' + name + 'On')
            off = getattr(ui, 'btn' + name + 'Off')
            bar = getattr(ui, 'slider' + name)
            level = getattr(ui, 'lblLevel' + name)
            image = getattr(ui, 'lblIcon' + name)
            self.devices.append((on, off, bar, image, [icon(name, state) for state in (False, True)]))
            bar.setMinimum(1)
            bar.valueChanged.connect(lambda value, idx=i: self.adjust(idx, value))
            bar.setToolTip('Kéo khi đang tắt để chuyển sang MANUAL và bật thiết bị')
            image.setMinimumSize(45, 45)
            on.clicked.connect(lambda _, idx=i: self.set_power(idx, True))
            off.clicked.connect(lambda _, idx=i: self.set_power(idx, False))
        ui.btnAuto.clicked.connect(lambda: self.mode(True))
        ui.btnManual.clicked.connect(lambda: self.mode(False))

    def adjust(self, idx, value):
        self.devices[idx][2].setToolTip(f'Mức đặt {value}%')
        if not self.outputs()[idx]:
            self.set_power(idx, True)
        else:
            self.refresh()

    def outputs(self):
        powers = self.triggered if self.auto else self.manual
        return [item[2].value() if powers[i] else 0 for i,item in enumerate(self.devices)]

    def set_power(self, idx, power):
        if self.auto:
            self.manual = self.triggered.copy()
            self.auto = False
        self.manual[idx] = power
        self.refresh()

    def mode(self, auto):
        if self.auto and not auto:
            self.manual = self.triggered.copy()
        self.auto = auto
        self.refresh()

    def refresh(self):
        self.ui.btnAuto.setChecked(self.auto)
        self.ui.btnManual.setChecked(not self.auto)
        for i, (on, off, bar, image, icons) in enumerate(self.devices):
            active = (self.triggered if self.auto else self.manual)[i]
            on.setChecked(active)
            off.setChecked(not active)
            label = getattr(self.ui, ('lblLevelFan','lblLevelDry','lblLevelSiren')[i])
            label.setText(f'{bar.value()}%')
            for button in (on, off):
                button.setToolTip('Bấm để chuyển sang MANUAL' if self.auto else '')
            image.setToolTip('Đang chạy' if active else 'Đã tắt')
        self.animate()

    def animate(self):
        levels = self.outputs()
        self.angle = (self.angle + levels[0]*0.2) % 360
        self.phase = (self.phase + 1) % 20
        for i, (_, _, _, image, icons) in enumerate(self.devices):
            level = levels[i]
            size = max(40, min(138, image.height()-6, self.ui.controls.width()//4))
            frame = QPixmap(256,256)
            frame.fill(Qt.GlobalColor.transparent)
            painter = QPainter(frame)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            if level:
                glow = QColor('#ff4564' if i==2 else '#00c8ed')
                glow.setAlpha(20+level)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(glow)
                painter.drawEllipse(2,2,252,252)
                if i==0:
                    painter.translate(128,128)
                    painter.rotate(self.angle)
                    painter.translate(-128,-128)
                elif i==1:
                    painter.setOpacity(.45+.0055*level)
                elif self.phase>=10:
                    painter.setOpacity(.4)
            painter.drawPixmap(0,0,icons[bool(level)])
            painter.end()
            image.setPixmap(frame.scaledToWidth(size, Qt.TransformationMode.SmoothTransformation))
