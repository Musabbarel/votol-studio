"""
Sanal VOTOL sürücü (donanımsız test için).

Orijinal protokole birebir uyar: LDGET -> 7 adet 'R' sayfası, P1..P7 -> EEPROM'a yazar ve
7. sayfadan sonra 'PN' onayı yollar, SHOW -> YB canlı veri paketi. Uzaktan kumanda
(SHOW paketi içindeki gaz/vites/fren) simülasyona yansır.

Hem uygulama içindeki "Sanal Sürücü" bağlantısında hem de testlerde kullanılır.
`python3 -m backend.emulator` ile bir sanal seri port (pty) üzerinde de çalıştırılabilir.
"""

from __future__ import annotations

import math
import os
import random
import threading
import time
from collections import deque
from typing import Deque, List, Optional

from backend import protocol as P


def default_eeprom() -> List[bytes]:
    """Kılavuzdaki tipik EM-100 / 72V değerleriyle bir EEPROM görüntüsü."""
    p = P.typical_em100()
    p.vol_cal = 1490
    p.cur_cal = 81
    p.sw_version = 6.0
    p.hw_version = 3.1
    p.pole_pairs = 4
    p.switch_3speed = True
    p.ports[0]["func"] = 1      # PD0 -> 2: low_speed_switch
    p.ports[2]["func"] = 5      # SWD -> 6: high_speed_switch
    p.ports[3]["func"] = 9      # PA11 -> 10: reverse_set
    p.ports[9]["func"] = 10     # PB9 -> 11: single_wire_communication
    p.ports[12]["func"] = 15    # PB2 -> 16: high_break
    p.raw[2][15] = 60     # SW sürüm 0.60
    p.raw[2][16] = 31     # HW sürüm 0.31
    pages = [bytes(P.pack_page(p, i)) for i in range(1, 8)]
    # sayfa 6 son bayt: CAN ID A, hız indeksi 1 (500k)
    pg6 = bytearray(pages[5])
    pg6[16] = 0x10
    pages[5] = bytes(pg6)
    return pages


class VirtualController:
    def __init__(self) -> None:
        self.eeprom: List[bytearray] = [bytearray(b) for b in default_eeprom()]
        self.pending: List[Optional[bytes]] = [None] * 7
        self.t0 = time.monotonic()
        self.fault_code = 0
        self.rpm = 0.0
        self.write_count = 0
        self.reset_count = 0
        self.last_remote = None
        self.drop_next = 0          # testler için: sonraki N cevabı yut
        self.log: List[bytes] = []  # alınan tüm paketler (testler için)

    # -------------------------------------------------- protokol
    def handle(self, frame: bytes) -> List[bytes]:
        self.log.append(frame)
        if not P.frame_is_valid(frame) or frame[0] != P.HEADER_PC:
            return []
        cmd = frame[3:8]
        out: List[bytes] = []
        if cmd == b"LDGET":
            for i in range(7):
                out.append(P.page_frame_from_ctrl(i + 1, bytes(self.eeprom[i])))
        elif frame[3] == ord("P") and 1 <= frame[4] <= 7:
            self.pending[frame[4] - 1] = bytes(frame[5:22])
            if frame[4] == 7:
                for i, data in enumerate(self.pending):
                    if data is not None:
                        self.eeprom[i] = bytearray(data)
                self.pending = [None] * 7
                self.write_count += 1
                ack = bytearray(P.FRAME_LEN)
                ack[0] = P.HEADER_CTRL
                ack[2] = P.DEVICE_ADDR
                ack[3:5] = b"PN"
                out.append(P.finalize(ack))
        elif frame[3:7] == b"SHOW":
            self._apply_remote(frame)
            if frame[17] == 0x55:   # kalibrasyon yazma isteği
                self.eeprom[0][13:17] = frame[18:22]
            out.append(P.build_telemetry_frame(self.telemetry()))
        elif cmd in (b"RESET", b"RESTT"):
            self.reset_count += 1
            self.fault_code = 0
        elif cmd in (b"CLERR", b"CLESR"):
            self.fault_code = 0
        elif cmd == b"RSFSE":
            self.eeprom = [bytearray(b) for b in default_eeprom()]
        if self.drop_next > 0:
            self.drop_next -= 1
            return []
        return out

    def _apply_remote(self, frame: bytes) -> None:
        self.last_remote = frame
        if frame[12] == 0x55:
            raw = P.u16(frame[13], frame[14])
            volts = raw / 5945.45
            p = P.VotolParameters()
            P.unpack_page(p, 7, bytes(self.eeprom[6]))
            span = max(0.1, p.throttle_end_voltage - p.throttle_start_voltage)
            frac = min(1.0, max(0.0, (volts - p.throttle_start_voltage) / span))
            if frame[15] & 0x80:
                frac = 0.0
            target = frac * 1200
            self.rpm += (target - self.rpm) * 0.25

    def telemetry(self) -> P.TelemetryData:
        t = P.TelemetryData()
        now = time.monotonic() - self.t0
        remote = self.last_remote is not None and self.last_remote[12] == 0x55
        if remote:
            rpm = self.rpm
            gear = self.last_remote[15] & 3
            brake = bool(self.last_remote[15] & 0x80)
            rev = bool(self.last_remote[15] & 0x40)
        else:
            s = (math.sin(now * 0.6) + 1) / 2
            rpm = s * 1150
            gear = 1
            brake = s < 0.04
            rev = False
        load = rpm / 1200.0
        t.rpm = int(-rpm if rev else rpm)
        t.voltage = round(72.4 - load * 2.6 + random.uniform(-0.1, 0.1), 1)
        t.current = round(load * 48 + random.uniform(-0.4, 0.4), 1)
        t.controller_temp = int(34 + load * 14)
        t.motor_temp = int(39 + load * 22)
        t.temp_coefficient = 1650
        t.gear_idx = gear
        t.is_reverse = rev
        t.is_park = False
        t.is_brake = brake
        t.is_regen = brake and rpm > 50
        t.fault_code = self.fault_code | (0x01 if brake else 0)
        t.state_idx = 7 if self.fault_code else (5 if brake else (3 if rpm > 20 else 0))
        return t


class EmulatorTransport:
    """Uygulama içi sanal seri port: yazılan paketleri sanal sürücüye iletir."""

    def __init__(self, controller: Optional[VirtualController] = None, latency: float = 0.01):
        self.ctrl = controller or VirtualController()
        self.parser = P.FrameParser()
        self.rx: Deque[bytes] = deque()
        self.latency = latency
        self.is_open = False
        self._lock = threading.Lock()

    def open(self) -> None:
        self.is_open = True

    def close(self) -> None:
        self.is_open = False

    def write(self, data: bytes) -> int:
        for fr in self.parser.feed(data):
            for resp in self.ctrl.handle(fr):
                with self._lock:
                    self.rx.append(resp)
        return len(data)

    def read(self, timeout: float = 0.05) -> bytes:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with self._lock:
                if self.rx:
                    time.sleep(self.latency)
                    out = b"".join(self.rx)
                    self.rx.clear()
                    return out
            time.sleep(0.003)
        return b""


def run_pty() -> None:
    """Sanal sürücüyü bir pty üzerinde çalıştırır; yolunu ekrana basar."""
    import tty
    master, slave = os.openpty()
    tty.setraw(master)
    tty.setraw(slave)
    print(f"Sanal VOTOL sürücü hazır: {os.ttyname(slave)}", flush=True)
    ctrl = VirtualController()
    parser = P.FrameParser()
    while True:
        data = os.read(master, 256)
        for fr in parser.feed(data):
            for resp in ctrl.handle(fr):
                os.write(master, resp)


if __name__ == "__main__":
    run_pty()
