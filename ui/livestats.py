"""Canlı veri ve kayıtlar için ortak hesaplar (Qt gerektirmez).

Güç = voltaj × akım (akım işaretli: negatif değer rejen, yani bataryaya geri dönen güç).
Enerji, gerçek zaman damgalarıyla dikdörtgen toplamla hesaplanır; iki örnek arasında
MAX_GAP_S'den uzun boşluk varsa (bağlantı kopması, duraklatılmış kayıt) o aralık sayılmaz.
"""
from __future__ import annotations

import time
from typing import List, Optional, Sequence

MAX_GAP_S = 2.0


def energy_wh(times: Sequence[float], volts: Sequence[float], amps: Sequence[float],
              max_gap: float = MAX_GAP_S) -> float:
    """times saniye cinsinden, artan sırada. Dönüş: Wh (rejen düşülmüş net enerji)."""
    e = 0.0
    for i in range(1, len(times)):
        dt = times[i] - times[i - 1]
        if 0 < dt <= max_gap:
            e += volts[i - 1] * amps[i - 1] * dt
    return e / 3600.0


class LiveStats:
    """Oturum boyunca anlık güç, net enerji ve tepe değerler."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.reset()

    def reset(self):
        self.samples = 0
        self.power_w: Optional[float] = None
        self.energy_wh = 0.0
        self.max_current: Optional[float] = None
        self.max_regen: Optional[float] = None          # en büyük rejen akımı (pozitif sayı)
        self.min_voltage: Optional[float] = None
        self.max_rpm: Optional[int] = None
        self.max_ctrl_temp: Optional[int] = None
        self.max_motor_temp: Optional[int] = None
        self.max_power: Optional[float] = None
        self._last: Optional[tuple] = None              # (zaman, voltaj, akım)
        self.started = self.clock()

    @staticmethod
    def _mx(a, b):
        return b if a is None or b > a else a

    def add(self, voltage: float, current: float, rpm: int, ctrl_temp: int, motor_temp: int,
            now: Optional[float] = None):
        now = self.clock() if now is None else now
        if self._last is not None:
            dt = now - self._last[0]
            if 0 < dt <= MAX_GAP_S:
                self.energy_wh += self._last[1] * self._last[2] * dt / 3600.0
        self._last = (now, voltage, current)
        self.samples += 1
        self.power_w = voltage * current
        self.max_power = self._mx(self.max_power, self.power_w)
        if current >= 0:
            self.max_current = self._mx(self.max_current, current)
        else:
            self.max_regen = self._mx(self.max_regen, -current)
        if voltage > 0:
            self.min_voltage = voltage if self.min_voltage is None else min(self.min_voltage, voltage)
        self.max_rpm = self._mx(self.max_rpm, abs(rpm))
        self.max_ctrl_temp = self._mx(self.max_ctrl_temp, ctrl_temp)
        self.max_motor_temp = self._mx(self.max_motor_temp, motor_temp)

    def add_telemetry(self, t, now: Optional[float] = None):
        self.add(t.voltage, t.current, t.rpm, t.controller_temp, t.motor_temp, now)
