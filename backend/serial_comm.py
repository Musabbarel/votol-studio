"""
Seri port yönetimi ve sürücüyle konuşan arka plan iş parçacığı.

Tüm seri erişim tek bir iş parçacığında yapılır. Arayüz işleri (oku / yaz / komut) bir
kuyruğa koyar; iş parçacığı boşta iken orijinal yazılımdaki gibi 250 ms'de bir SHOW
sorgusu gönderip canlı veriyi alır.
"""

from __future__ import annotations

import queue
import threading
import time
from typing import Callable, Dict, List, Optional

from backend import protocol as P
from backend.emulator import EmulatorTransport, VirtualController

try:
    import serial
    import serial.tools.list_ports
    PYSERIAL_AVAILABLE = True
except Exception:  # pragma: no cover
    PYSERIAL_AVAILABLE = False

SIMULATOR = "SIMULATOR"
POLL_INTERVAL = 0.25


class SerialTransport:
    def __init__(self, port: str, baudrate: int):
        if not PYSERIAL_AVAILABLE:
            raise RuntimeError("pyserial kurulu değil: pip install pyserial")
        self.port_name = port
        self.baudrate = baudrate
        self.ser = None

    def open(self) -> None:
        self.ser = serial.Serial(self.port_name, self.baudrate, bytesize=8, parity="N",
                                 stopbits=1, timeout=0, write_timeout=1)
        self.ser.reset_input_buffer()

    @property
    def is_open(self) -> bool:
        return bool(self.ser and self.ser.is_open)

    def close(self) -> None:
        if self.ser:
            try:
                self.ser.close()
            except Exception:
                pass
        self.ser = None

    def write(self, data: bytes) -> int:
        n = self.ser.write(data)
        self.ser.flush()
        return n

    def read(self, timeout: float = 0.05) -> bytes:
        deadline = time.monotonic() + timeout
        buf = bytearray()
        while True:
            n = self.ser.in_waiting
            if n:
                buf += self.ser.read(n)
                time.sleep(0.004)
                continue
            if buf or time.monotonic() >= deadline:
                return bytes(buf)
            time.sleep(0.004)


class Job:
    def __init__(self, kind: str, done: Optional[Callable[[bool, str, object], None]] = None, **kw):
        self.kind = kind
        self.done = done
        self.kw = kw


class VotolManager:
    """Bağlantı, okuma/yazma ve canlı veri yöneticisi.

    Geri çağırmalar arka plan iş parçacığından çağrılır; arayüz bunları Qt sinyaline
    çevirmelidir.
    """

    def __init__(self) -> None:
        self.parameters = P.VotolParameters()
        self.telemetry = P.TelemetryData()
        self.remote = P.RemoteControl()
        self.can_mode = False
        self.transport = None
        self.port_name = ""
        self.is_connected = False
        self.is_simulator = False
        self.polling_enabled = True
        self.simulator_ctrl: Optional[VirtualController] = None

        self.tx_count = 0
        self.rx_count = 0
        self.error_count = 0
        self.last_rx_time = 0.0
        self.calibration_frames = 0

        self._jobs: "queue.Queue[Job]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._parser = P.FrameParser()
        self._pages: Dict[int, bytes] = {}
        self._pn_received = False

        self.on_telemetry: Optional[Callable[[P.TelemetryData], None]] = None
        self.on_status: Optional[Callable[[str, bool], None]] = None
        self.on_log: Optional[Callable[[str], None]] = None
        self.on_frame: Optional[Callable[[str, bytes], None]] = None   # ("TX"/"RX", çerçeve)

    # ------------------------------------------------------------------ port listesi
    @staticmethod
    def list_ports() -> List[Dict[str, str]]:
        ports = [{"device": SIMULATOR, "description": "Sanal Sürücü (donanımsız test)"}]
        if PYSERIAL_AVAILABLE:
            for p in sorted(serial.tools.list_ports.comports(), key=lambda x: x.device):
                dev = p.device or ""
                if "Bluetooth" in dev or dev.endswith("debug-console"):
                    continue
                desc = p.description if p.description and p.description != "n/a" else ""
                ports.append({"device": dev, "description": f"{dev}  {desc}".strip()})
        return ports

    @property
    def link_alive(self) -> bool:
        return self.is_connected and (time.monotonic() - self.last_rx_time) < 1.5

    # ------------------------------------------------------------------ bağlantı
    def connect(self, port: str, baudrate: int) -> None:
        self.disconnect()
        try:
            if port == SIMULATOR:
                self.simulator_ctrl = VirtualController()
                self.transport = EmulatorTransport(self.simulator_ctrl)
                self.is_simulator = True
            else:
                self.transport = SerialTransport(port, baudrate)
                self.is_simulator = False
            self.transport.open()
        except Exception as e:
            self.transport = None
            raise ConnectionError(self._explain_open_error(port, e)) from e
        self.port_name = port
        self.is_connected = True
        self.parameters.loaded_from_device = False
        self._parser = P.FrameParser()
        self._running = True
        self._thread = threading.Thread(target=self._loop, name="votol-io", daemon=True)
        self._thread.start()
        self._status("Port açıldı", True)
        self.log(f"{port} açıldı ({baudrate} baud).")

    @staticmethod
    def _explain_open_error(port: str, e: Exception) -> str:
        msg = str(e)
        if "Permission" in msg or "Errno 13" in msg:
            return (f"{port} için izin yok. Linux'ta şunu çalıştırıp oturumu yeniden açın:\n"
                    "sudo usermod -aG dialout $USER")
        if "busy" in msg.lower() or "Errno 16" in msg:
            return f"{port} başka bir program tarafından kullanılıyor."
        return f"{port} açılamadı: {msg}"

    def disconnect(self) -> None:
        was = self.is_connected
        self._running = False
        if self._thread and self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join(timeout=2.0)
        self._thread = None
        if self.transport:
            self.transport.close()
        self.transport = None
        self.is_connected = False
        self.is_simulator = False
        self.telemetry = P.TelemetryData()
        while True:
            try:
                j = self._jobs.get_nowait()
            except queue.Empty:
                break
            if j.done:
                j.done(False, "Bağlantı kesildi.", None)
        if was:
            self.log("Bağlantı kesildi.")
            self._status("Bağlantı yok", False)

    # ------------------------------------------------------------------ dış API (kuyruğa)
    def read_parameters(self, done=None) -> None:
        self._submit(Job("read", done))

    def write_parameters(self, params: P.VotolParameters, done=None, verify: bool = True) -> None:
        self._submit(Job("write", done, params=params.copy(), verify=verify))

    def send_command(self, cmd: str, done=None) -> None:
        self._submit(Job("cmd", done, cmd=cmd))

    def write_calibration(self, vol_cal: int, cur_cal: int, done=None) -> None:
        self._submit(Job("cal", done, vol_cal=vol_cal, cur_cal=cur_cal))

    def _submit(self, job: Job) -> None:
        if not self.is_connected:
            if job.done:
                job.done(False, "Önce sürücüye bağlanın.", None)
            return
        self._jobs.put(job)

    # ------------------------------------------------------------------ iş parçacığı
    def _loop(self) -> None:
        next_poll = 0.0
        while self._running:
            try:
                try:
                    job = self._jobs.get(timeout=0.02)
                except queue.Empty:
                    job = None
                if job:
                    self._run_job(job)
                    next_poll = time.monotonic() + POLL_INTERVAL
                    continue
                self._pump(0.02)
                if self.polling_enabled and time.monotonic() >= next_poll:
                    next_poll = time.monotonic() + POLL_INTERVAL
                    cal = self.calibration_frames > 0
                    if cal:
                        self.calibration_frames -= 1
                    self._send(P.show_frame(self.parameters, self.remote, self.can_mode, cal))
            except Exception as e:  # seri hata -> bağlantıyı kapat
                self.error_count += 1
                self.log(f"Seri port hatası: {e}")
                self._running = False
                self.is_connected = False
                if self.transport:
                    self.transport.close()
                self._status("Bağlantı koptu", False)
                return

    def _send(self, frame: bytes) -> None:
        self.transport.write(frame)
        self.tx_count += 1
        if self.on_frame:
            self.on_frame("TX", frame)

    def _pump(self, timeout: float) -> None:
        data = self.transport.read(timeout)
        if not data:
            return
        bad_before = self._parser.bad_frames
        for fr in self._parser.feed(data):
            self._dispatch(fr)
        self.error_count += self._parser.bad_frames - bad_before

    def _dispatch(self, fr: bytes) -> None:
        self.rx_count += 1
        self.last_rx_time = time.monotonic()
        if self.on_frame:
            self.on_frame("RX", fr)
        if fr[0] != P.HEADER_CTRL:
            return
        kind = fr[3:5]
        if kind in (b"YB", b"E1", b"E2"):
            P.parse_telemetry(fr, self.telemetry)
            if self.on_telemetry:
                self.on_telemetry(self.telemetry)
        elif fr[3] == ord("R") and 1 <= fr[4] <= 7:
            self._pages[fr[4]] = bytes(fr[5:22])
        elif kind == b"PN":
            self._pn_received = True

    def _wait(self, cond: Callable[[], bool], timeout: float) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if cond():
                return True
            self._pump(0.02)
        return cond()

    def _run_job(self, job: Job) -> None:
        ok, msg, data = False, "", None
        try:
            if job.kind == "read":
                ok, msg, data = self._do_read()
            elif job.kind == "write":
                ok, msg, data = self._do_write(job.kw["params"], job.kw["verify"])
            elif job.kind == "cmd":
                self._send(P.make_command(job.kw["cmd"]))
                ok, msg = True, f"{job.kw['cmd']} komutu gönderildi."
            elif job.kind == "cal":
                self.parameters.vol_cal = job.kw["vol_cal"]
                self.parameters.cur_cal = job.kw["cur_cal"]
                self.calibration_frames = 2       # orijinal: 2 SHOW paketinde 0x55
                ok, msg = True, "Kalibrasyon değerleri gönderiliyor."
        except Exception as e:
            ok, msg = False, f"Hata: {e}"
        self.log(msg)
        if job.done:
            job.done(ok, msg, data)

    def _do_read(self):
        self._pages = {}
        for attempt in range(4):
            self._send(P.make_command("LDGET"))
            if self._wait(lambda: len(self._pages) == 7, 0.8):
                break
        if len(self._pages) < 7:
            missing = [i for i in range(1, 8) if i not in self._pages]
            self.error_count += 1
            if not self._pages:
                return False, ("Sürücü cevap vermedi. Kabloyu, kontağın açık olduğunu ve baud "
                               "hızını kontrol edin (CAN'sız kablo 9600, CAN'lı 115200)."), None
            return False, f"Bazı sayfalar alınamadı: {missing}. Tekrar deneyin.", None
        newp = self.parameters.copy()
        for i in range(1, 8):
            P.unpack_page(newp, i, self._pages[i])
        newp.loaded_from_device = True
        self.parameters = newp
        return True, f"Parametreler okundu ({newp.model_name}).", newp

    def _do_write(self, params: P.VotolParameters, verify: bool):
        if self.telemetry.valid and abs(self.telemetry.rpm) > 0 and self.link_alive:
            return False, "Motor dönerken yazılamaz. Önce motoru durdurun.", None
        frames = P.all_write_frames(params)
        acked = False
        for attempt in range(2):
            self._pn_received = False
            for fr in frames:
                time.sleep(0.1)
                self._send(fr)
                self._pump(0.0)
            if self._wait(lambda: self._pn_received, 0.6):
                acked = True
                break
        if not acked:
            self.error_count += 1
            return False, "Sürücü yazmayı onaylamadı (PN gelmedi). Ayarlar yazılmamış olabilir.", None
        params = params.copy()
        for i, fr in enumerate(frames, start=1):
            params.raw[i - 1] = bytearray(fr[5:22])
        params.loaded_from_device = True
        self.parameters = params
        if verify:
            time.sleep(0.15)
            self._pages = {}
            self._send(P.make_command("LDGET"))
            if self._wait(lambda: len(self._pages) == 7, 1.0):
                diff = [i for i in range(1, 8) if self._pages[i] != frames[i - 1][5:22]]
                if diff:
                    return True, (f"Yazıldı, ancak geri okumada farklı sayfalar var: {diff}. "
                                  "Sürücü bazı değerleri sınırlamış olabilir."), params
                return True, "Yazıldı ve geri okunarak doğrulandı.", params
        return True, "Yazıldı (sürücü onayladı).", params

    # ------------------------------------------------------------------ yardımcılar
    def log(self, msg: str) -> None:
        if msg and self.on_log:
            self.on_log(msg)

    def _status(self, text: str, connected: bool) -> None:
        if self.on_status:
            self.on_status(text, connected)
