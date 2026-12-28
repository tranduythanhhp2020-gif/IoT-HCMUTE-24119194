"""Mô phỏng minh họa theo giây. Tách hoàn toàn khỏi dữ liệu khí tượng."""
import math
import time


class Rooms:
    def __init__(self):
        self.history = [[], [], []]
        self.elapsed = 0
        self.cool = [0.] * 3
        self.dry = [0.] * 3
        for offset in range(-29, 1):
            self.step(0, (0,0,0), int(time.time()) + offset)

    def step(self, selected, outputs, stamp):
        self.elapsed += 1
        for i, rows in enumerate(self.history):
            fan, dryer, _ = outputs if i == selected else (0,0,0)
            self.cool[i] += (fan/20 - self.cool[i]) * .15
            self.dry[i] += (dryer/5 - self.dry[i]) * .15
            phase = self.elapsed/8 + i
            temp = 35 + 3*math.sin(phase) - self.cool[i]
            humidity = 82 + 8*math.cos(phase*.7) - self.dry[i]
            co = 7 + 5*math.sin(phase*.8)
            rows.append((stamp, (round(temp,1), round(humidity,1), round(co,3))))
            del rows[:-60]
