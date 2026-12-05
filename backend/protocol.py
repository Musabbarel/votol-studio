"""
VOTOL EM serisi sürücü iletişim protokolü ve parametre modeli.

Üreticinin Windows yazılımıyla (EM_V60 / "LD-EM-V3") birlikte çalışabilirlik amacıyla, o yazılımın
davranışı incelenerek yazılmış ve iki program sanal bir sürücüye yan yana bağlanarak
doğrulanmıştır: aynı ayarlar için sürücüye bayt bayt aynı paketler gönderilir.

Çerçeve (24 bayt):
  [0] başlık  C9 = PC -> sürücü, C0 = sürücü -> PC
  [1] 0x14    (içerik uzunluğu = 20)
  [2] 0x02    (cihaz adresi)
  [3..21]     komut + veri
  [22]        bayt 0..21'in XOR'u
  [23] 0x0D

Sayfa paketlerinde [3] = 'P' (yazma) / 'R' (okuma cevabı), [4] = sayfa no (1..7),
[5..21] = 17 baytlık veri. .ini dosyası 7 x 17 = 119 satırlık bu veridir.

Orijinal yazılım bir sayfayı yazarken yalnızca bildiği alanları değiştirir; sürücüden
okunan diğer bitler/baytlar korunur. Bu modül de aynı şekilde her sayfanın ham
baytlarını saklar ve paketlemeyi bu ham verinin üzerine yapar.
"""

from __future__ import annotations

import math
import struct
from typing import Dict, List, Optional, Tuple

FRAME_LEN = 24
HEADER_PC = 0xC9
HEADER_CTRL = 0xC0
CONTENT_LEN = 0x14
DEVICE_ADDR = 0x02
TRAILER = 0x0D
PAGE_COUNT = 7
PAYLOAD_LEN = 17


# --------------------------------------------------------------------------- yardımcılar

def f32(x: float) -> float:
    """Orijinal yazılım değerleri 32-bit float olarak tutar; aynı yuvarlamayı üretmek için."""
    return struct.unpack("<f", struct.pack("<f", float(x)))[0]


def trunc_i(x: float) -> int:
    """C dilindeki (int) dönüşümü: sıfıra doğru kesme."""
    return int(math.trunc(x))


def u16(hi: int, lo: int) -> int:
    return ((hi & 0xFF) << 8) | (lo & 0xFF)


def s16(hi: int, lo: int) -> int:
    v = u16(hi, lo)
    return v - 0x10000 if v & 0x8000 else v


def put16(buf: bytearray, idx: int, value: int) -> None:
    value = int(value) & 0xFFFF
    buf[idx] = (value >> 8) & 0xFF
    buf[idx + 1] = value & 0xFF


def checksum(frame: bytes) -> int:
    c = frame[0]
    for b in frame[1:22]:
        c ^= b
    return c & 0xFF


def finalize(frame: bytearray) -> bytes:
    frame[1] = CONTENT_LEN
    frame[22] = checksum(frame)
    frame[23] = TRAILER
    return bytes(frame)


def make_command(cmd: str, header: int = HEADER_PC) -> bytes:
    """C9 14 02 + ASCII komut (LDGET, RESET, CLERR ...) + sıfırlar."""
    f = bytearray(FRAME_LEN)
    f[0] = header
    f[2] = DEVICE_ADDR
    raw = cmd.encode("ascii")
    f[3:3 + len(raw)] = raw
    return finalize(f)


def frame_is_valid(frame: bytes) -> bool:
    return (len(frame) == FRAME_LEN and frame[0] in (HEADER_PC, HEADER_CTRL)
            and frame[1] == CONTENT_LEN and frame[23] == TRAILER
            and checksum(frame) == frame[22])


# --------------------------------------------------------------------------- sabit tablolar

MODEL_CODES: List[Tuple[int, str]] = [
    (5, "EM-30S"), (10, "EM-50"), (20, "EM-100"), (30, "EM-150"), (40, "EM-200"),
]
BATTERY_VOLTAGES = ["48V", "60V", "72V", "84V", "96V"]
# Batarya voltajı seçilince doldurulan değerler: (aşırı, düşük, yumuşak düşük, histerezis) V.
# Değerler orijinal yazılımın batarya seçimiyle doldurduğu değerlerle aynıdır.
BATTERY_DEFAULTS = [
    (60.8, 42.0, 45.0, 1.0),     # 48V
    (72.5, 52.5, 55.5, 1.0),     # 60V
    (89.5, 63.0, 66.0, 1.0),     # 72V
    (104.9, 73.5, 76.5, 1.0),    # 84V
    (119.6, 84.0, 87.0, 1.0),    # 96V
]
BRANDS = ["Standart (0)", "Marka 1", "Marka 2"] + [f"Marka {i}" for i in range(3, 16)]
BAUD_RATES = [9600, 19200, 115200, 256000]
CONTROLLER_STATES = ["IDLE", "INIT", "START", "RUN", "STOP", "BRAKE", "WAIT", "FAULT"]
CONTROLLER_STATES_TR = {
    "IDLE": "Beklemede", "INIT": "Başlatılıyor", "START": "Kalkış", "RUN": "Çalışıyor",
    "STOP": "Duruyor", "BRAKE": "Frenleme", "WAIT": "Bekliyor", "FAULT": "Arıza",
}

PORT_NAMES = ["PD0", "JTCK", "SWD", "PA11", "PB3", "PD1", "PA12", "PC15",
              "PA0", "PB9", "PB4", "PA15", "PB2", "PC14", "PB5", "PD15 (CAN)"]
PORT_BRANCHES = ["F", "U", "D"]  # radyo grubu sırası: F=0, U=1, D=2

# Orijinal yazılımdaki 128 maddelik port fonksiyon listesi (combo index = sıra - 1).
_PORT_FUNCS_EN = [
    "empty", "low_speed_switch", "low_speed_indication", "mid_speed_indication",
    "high_speed_indication", "high_speed_switch", "egear_butten", "anti_theft",
    "one-click repair", "reverse_set", "single_wire_communication", "side_sustain",
    "hall_smulat_output", "soft_start_selct", "cruise_butten", "high_break", "park_input",
    "sport_input", "undef_IO_option", "emergent_stop", "LY_undef_IO_option", "self-learning",
    "LY_single_wire_communication", "speed_limit", "eabs_on_off", "cruise_with_lamehome",
    "egear_with_lamehome", "low_break", "half_test_single_wire_communication",
    "park_with_lamehome", "reverse_pressed_run", "hill_down_disable", "voltage_select",
    "auto_cruise_enable", "DRN_switch_D_butten", "DRN_switch_R_butten", "ebreak_ctl_deal",
    "KTY83_122", "pre_charger", "main_relay_on_deal", "high_break_plus_deal",
    "low_break_plus_deal", "change_motor_direct (+180)", "low_speed_switch_butten",
    "120_change_motor_direct (+120)", "60_change_motor_direct",
    "two_egear", "four_egear", "egear_two_current", "footplat_enable", "coast_enable",
    "KTY84_150", "B3380", "egear_add (+)", "egear_sub (-)", "park_with_auto_enter",
    "Lead_acid_Lithium_selcet", "park_hold_dectet", "cruise_with_reverse",
    "remove_speed_limit_with_58", "seat_switch_dectet", "fan_ctrl", "e_break_ctl",
    "footplate_through_CAN", "park_R_cruise_lamehome", "TCS_off", "park_R_egear_lamehome",
    "Key_power_InterLock", "empty_func", "empty_func", "long_press_enter_Reverse",
    "LED_ERR_flash", "Res_VOL_ctl_output", "Pb_Li_switch", "Vol_switch",
] + ["empty_func"] * 12 + [
    "angle_senser_mode", "speed_mode_select", "empty_func", "empty_func",
    "Tx_Steering_angle_Analog0x200", "fix_turn",
] + ["empty_func"] * 25 + [
    "Limited_Slip_Differential", "accelerator_moden_slect", "H_CAN_ID", "G_CAN_ID",
    "F_CAN_ID", "E_CAN_ID", "D_CAN_ID", "C_CAN_ID", "B_CAN_ID", "A_CAN_ID",
]
assert len(_PORT_FUNCS_EN) == 128, len(_PORT_FUNCS_EN)
# orijinal listedeki numaralı maddelerle doğrulama
for _n, _name in [(17, "park_input"), (19, "undef_IO_option"), (29, "half_test_single_wire_communication"),
                  (38, "KTY83_122"), (52, "KTY84_150"), (65, "park_R_cruise_lamehome"),
                  (71, "long_press_enter_Reverse"), (88, "angle_senser_mode"), (92, "Tx_Steering_angle_Analog0x200"),
                  (119, "Limited_Slip_Differential"), (128, "A_CAN_ID")]:
    assert _PORT_FUNCS_EN[_n - 1] == _name, (_n, _PORT_FUNCS_EN[_n - 1])

_PORT_FUNCS_TR = {
    "empty": "Boş", "low_speed_switch": "1. vites (düşük hız) anahtarı",
    "low_speed_indication": "Düşük hız göstergesi", "mid_speed_indication": "Orta hız göstergesi",
    "high_speed_indication": "Yüksek hız göstergesi", "high_speed_switch": "3. vites (yüksek hız) anahtarı",
    "egear_butten": "Buton ile vites değiştirme", "anti_theft": "Hırsızlık alarmı",
    "one-click repair": "Tek tuşla kurtarma", "reverse_set": "Geri vites",
    "single_wire_communication": "Tek hat gösterge iletişimi", "side_sustain": "Yan ayak sensörü",
    "hall_smulat_output": "Hall simülasyon hız çıkışı", "soft_start_selct": "Yumuşak kalkış seçimi",
    "cruise_butten": "Hız sabitleyici butonu", "high_break": "Fren girişi (12V / yüksek)",
    "park_input": "Park (P) girişi", "sport_input": "Spor (S) modu girişi",
    "undef_IO_option": "Tanımsız IO", "emergent_stop": "Acil durdurma",
    "self-learning": "Otomatik açı öğrenme", "speed_limit": "Hız sınırlama girişi",
    "eabs_on_off": "E-ABS aç/kapa", "low_break": "Fren girişi (GND / düşük)",
    "reverse_pressed_run": "Basılı tutunca geri", "hill_down_disable": "Yokuş iniş kapatma",
    "voltage_select": "Voltaj seçimi", "auto_cruise_enable": "Otomatik hız sabitleme",
    "pre_charger": "Ön şarj", "main_relay_on_deal": "Ana röle kontrolü",
    "footplat_enable": "Gaz pedalı etkin", "coast_enable": "Serbest sürüş",
    "fan_ctrl": "Fan kontrolü", "seat_switch_dectet": "Sele anahtarı algılama",
    "TCS_off": "Çekiş kontrolü kapalı", "LED_ERR_flash": "Arıza LED'i yanıp sönme",
    "empty_func": "Boş fonksiyon",
}


def port_function_label(index: int) -> str:
    """Combo index (0..127) -> '19: undef_IO_option — Tanımsız IO' gibi bir metin."""
    if not 0 <= index < 128:
        return f"{index + 1}: (bilinmeyen)"
    en = _PORT_FUNCS_EN[index]
    tr = _PORT_FUNCS_TR.get(en)
    return f"{index + 1}: {en}" + (f" — {tr}" if tr else "")


PORT_FUNCTIONS = [port_function_label(i) for i in range(128)]

# Arıza bit maskesi (üretici kılavuzu, bölüm 4.1)
ERROR_CODES: Dict[int, Tuple[str, str]] = {
    0x00000001: ("E_BRAKE_ON", "Fren devrede"),
    0x00000002: ("OVER_CURRENT", "Donanımsal aşırı akım"),
    0x00000004: ("UNDER_VOLTAGE", "Düşük voltaj"),
    0x00000008: ("HALL_ERROR", "Hall sensör hatası"),
    0x00000010: ("OVER_VOLTAGE", "Aşırı voltaj"),
    0x00000020: ("MCU_ERROR", "Sürücü hatası"),
    0x00000040: ("MOTOR_BLOCK", "Motor kilitlendi"),
    0x00000080: ("FOOTPLATE_ERR", "Gaz kolu hatası"),
    0x00000100: ("SPEED_CONTROL", "Kontrolsüz hızlanma"),
    0x00000200: ("WRITING_EEPROM", "EEPROM yazılıyor"),
    0x00000800: ("START_UP_FAILURE", "Kalite kontrol hatası"),
    0x00001000: ("OVERHEAT", "Sürücü aşırı ısındı"),
    0x00002000: ("OVER_CURRENT1", "Yazılımsal aşırı akım"),
    0x00004000: ("ACCELERATE_PADAL_ERR", "Gaz kolu arızası"),
    0x00008000: ("ICS1_ERR", "Akım sensörü 1 hatası"),
    0x00010000: ("ICS2_ERR", "Akım sensörü 2 hatası"),
    0x00020000: ("BREAK_ERR", "Fren arızası"),
    0x00040000: ("HALL_SEL_ERROR", "Hall seçim hatası"),
    0x00080000: ("MOSFET_DRIVER_FAULT", "MOSFET sürücü arızası"),
    0x00100000: ("MOSFET_HIGH_SHORT", "MOSFET kısa devre"),
    0x00200000: ("PHASE_OPEN", "Faz kablosu kopuk"),
    0x00400000: ("PHASE_SHORT", "Faz kısa devre"),
    0x00800000: ("MCU_CHIP_ERROR", "İşlemci hatası"),
    0x01000000: ("PRE_CHARGE_ERROR", "Ön şarj hatası"),
    0x08000000: ("OVERHEAT1", "Motor aşırı ısındı"),
    0x80000000: ("SOC_ZERO_ERROR", "Batarya SOC 0"),
}

# Orijinal "Gösterge" sayfasındaki 9 arıza kutusu ve kullandıkları maskeler
FAULT_LAMPS: List[Tuple[str, int]] = [
    ("Gaz kolu", 0x80), ("Fren", 0x01), ("Motor hall", 0x08), ("Düşük voltaj", 0x04),
    ("Aşırı voltaj", 0x10), ("Aşırı akım", 0x02), ("Sürücü arızası", 0x800200),
    ("Kontrolsüz", 0x800), ("Aşırı ısınma", 0x1000),
]

# LED yanıp sönme kodları (kılavuz 4.1, ikinci tablo)
LED_BLINK_CODES = [
    ("0x11", "Diğer"), ("0x12", "Gaz kolu hatası"), ("0x13", "Hall hatası"),
    ("0x14", "Düşük voltaj"), ("0x21", "Sürücü aşırı ısınma"), ("0x22", "Röle sürücü hatası"),
    ("0x23", "CAN iletişim zaman aşımı"), ("0x24", "Sürücü hatası"), ("0x25", "Ön şarj hatası"),
    ("0x31", "Sensör iletişim hatası"), ("0x32", "Açı sensörü hatası"), ("0x33", "Motor aşırı ısınma"),
    ("0x34", "Soğutucu aşırı ısınma"), ("0x35", "Motor kilitlenmesi"), ("0x42", "Aşırı akım"),
    ("0x43", "Röle hatası"),
]


# --------------------------------------------------------------------------- parametre modeli

class VotolParameters:
    """Sürücünün tüm ayarları. Alan adları orijinal arayüzdeki karşılıklarıyla eşleşir."""

    def __init__(self) -> None:
        """Program açılışındaki durum: sürücüden okunana kadar tüm sayısal alanlar 0, anahtarlar
        kapalı, seçim alanları None ("Seçilmedi"). Tipik değerler için apply_typical_em100()."""
        self.raw: List[bytearray] = [bytearray(PAYLOAD_LEN) for _ in range(PAGE_COUNT)]
        self.loaded_from_device = False
        self.model_code = None
        self.battery_voltage_idx = None
        self.brand = None
        self.over_voltage = 0.0
        self.under_voltage = 0.0
        self.soft_under_voltage = 0.0
        self.under_voltage_variation = 0.0
        self.regenerative_current = 0
        self.phase_current = 0
        self.vol_cal = 0
        self.cur_cal = 0
        self.max_bus_current = 0
        self.low_speed_ratio = 0
        self.mid_speed_ratio = 0
        self.high_speed_ratio = 0
        self.flux_weakening = 0
        self.kp = 0
        self.start_phase_current = 0
        self.soft_start_enable = False
        self.motor_noise_reduction = False
        self.switch_3speed = None
        self.motor_type_v = None
        self.speed_limit_enable = False
        self.default_gear = None
        self.speed_ratio = 0
        self.soft_start_grade = None
        self.logout_time = 0
        self.recovery_time = 0
        self.mtpa = 0
        self.hall_shift_angle = 0
        self.initial_temp = 0
        self.over_temp = 0
        self.max_temp = 0
        self.speed_rise = None
        self.speed_fall = None
        self.tc1 = 0
        self.damping = 0
        self.display_speed_adj = 0
        self.reverse_speed_limit = 0
        self.direction_rev = None
        self.auto_logout_enable = False
        self.exchange_hall = False
        self.exchange_phase = False
        self.hhc_enable = False
        self.pole_pairs = 0
        self.ebs_ratio = 0
        self.sw_version = 0.0
        self.hw_version = 0.0
        self.moving_assist = False
        self.constant_speed = False
        self.speedometer_hall = None
        self.cruise_enable = False
        self.double_voltage = False
        self.double_voltage_high = None
        self.secure_boot = False
        self.moving_assist_ratio = 0
        self.booster_torque = 0
        self.max_limited_rpm = 0
        self.low_speed_current_ratio = 0
        self.mid_speed_current_ratio = 0
        self.over_modulation = 0
        self.ki = 0
        self.limit_phase_current = 0
        self.protect_time = 0
        self.weak_flux = 0
        self.ports: List[Dict[str, Optional[int]]] = [
            {"func": None, "io": 0, "sw": 0, "branch": None, "la": 0} for _ in range(16)]
        self.can_id_idx = 0
        self.can_baud_idx = 0
        self.can_auto_baud = False
        self.throttle_start_voltage = 0.0
        self.throttle_end_voltage = 0.0
        self.throttle_low_protect = 0.0
        self.throttle_high_protect = 0.0
        self.rate_of_decline = 0
        self.rate_of_rise = 0
        self.start_torque = 0
        self.combinative_torque = 0
        self.motor_r = 0
        self.motor_l = 0
        self.motor_psi = 0
        self.motor_sf = 0

    # --- kolaylıklar
    @property
    def model_name(self) -> str:
        for code, name in MODEL_CODES:
            if code == self.model_code:
                return name
        if self.model_code is None:
            return "Seçilmedi"
        return f"Kod {self.model_code}"

    def unselected(self) -> List[str]:
        """Değeri hâlâ "Seçilmedi" (None) olan alanların adları."""
        out = [k for k, v in vars(self).items() if v is None]
        for i, pt in enumerate(self.ports):
            if pt.get("func") is None or pt.get("branch") is None:
                out.append(f"port{i}")
        return out

    def copy(self) -> "VotolParameters":
        import copy
        return copy.deepcopy(self)


# --------------------------------------------------------------------------- paketleme

def apply_typical_em100(p: "VotolParameters") -> "VotolParameters":
    """Kılavuzdaki tipik EM-100 / 72V değerleri (sanal sürücü ve testler için).
    v3.1'e kadar bunlar programın açılış değerleriydi."""
    # Her sayfanın ham 17 baytı (bilinmeyen bitlerin korunması için)

    # ---- Sayfa 1: temel ayarlar
    p.model_code = 20                 # 5/10/20/30/40 = EM-30S/50/100/150/200
    p.battery_voltage_idx = 2         # 0..4 -> 48/60/72/84/96V
    p.brand = 0
    p.over_voltage = 88.0
    p.under_voltage = 63.0
    p.soft_under_voltage = 66.0
    p.under_voltage_variation = 1.0
    p.regenerative_current = 25
    p.phase_current = 150
    p.vol_cal = 0                     # voltaj kalibrasyonu (sürücüden okunur)
    p.cur_cal = 0                     # akım kalibrasyonu (sürücüden okunur)

    # ---- Sayfa 2: akım / akı zayıflatma / 3 vites
    p.max_bus_current = 65
    p.low_speed_ratio = 60
    p.mid_speed_ratio = 80
    p.high_speed_ratio = 100
    p.flux_weakening = 1500
    p.kp = 1000
    p.start_phase_current = 120
    p.soft_start_enable = True
    p.motor_noise_reduction = False
    p.switch_3speed = False           # False = buton ile, True = anahtar ile
    p.motor_type_v = False            # False = yüzey montaj (hub), True = V-tipi
    p.speed_limit_enable = False
    p.default_gear = 1                # 0 = düşük, 1 = orta, 2 = yüksek
    p.speed_ratio = 100
    p.soft_start_grade = 1            # 1..16
    p.logout_time = 30
    p.recovery_time = 30
    p.mtpa = 15

    # ---- Sayfa 3: motor
    p.hall_shift_angle = -60
    p.initial_temp = 120
    p.over_temp = 140
    p.max_temp = 150
    p.speed_rise = 0                  # 0..15 (gizli motor sayfası, ekranda 1..16)
    p.speed_fall = 7
    p.tc1 = 105
    p.damping = 15
    p.display_speed_adj = 9540
    p.reverse_speed_limit = 30
    p.direction_rev = False           # FWD / REV
    p.auto_logout_enable = False
    p.exchange_hall = False
    p.exchange_phase = False
    p.hhc_enable = False
    p.pole_pairs = 4
    p.ebs_ratio = 20
    p.sw_version = 0.0
    p.hw_version = 0.0

    # ---- Sayfa 4: çıkış / vites akımları / KI
    p.moving_assist = False
    p.constant_speed = False
    p.speedometer_hall = False        # False = tek hat (One-Lin), True = hall
    p.cruise_enable = False
    p.double_voltage = False
    p.double_voltage_high = False
    p.secure_boot = False
    p.moving_assist_ratio = 20
    p.booster_torque = 0
    p.max_limited_rpm = 1200
    p.low_speed_current_ratio = 80
    p.mid_speed_current_ratio = 100
    p.over_modulation = 0
    p.ki = 350
    p.limit_phase_current = 150
    p.protect_time = 0
    p.weak_flux = 0

    # ---- Sayfa 5/6: 16 port
    p.ports: List[Dict[str, int]] = [
        {"func": 0, "io": 0, "sw": 0, "branch": 0, "la": 0} for _ in range(16)]
    p.ports[15]["func"] = 18          # PD15 varsayılan: 19 (undef_IO_option)
    p.can_id_idx = 0                  # sayfa 6 son bayt, düşük 4 bit (A..H)
    p.can_baud_idx = 0                # yüksek 4 bit & 3
    p.can_auto_baud = False           # yüksek 4 bit & 8

    # ---- Sayfa 7: gaz kolu / kalkış / gizli motor parametreleri
    p.throttle_start_voltage = 1.2
    p.throttle_end_voltage = 4.2
    p.throttle_low_protect = 0.8
    p.throttle_high_protect = 4.6
    p.rate_of_decline = 80
    p.rate_of_rise = 120
    p.start_torque = 0
    p.combinative_torque = 0
    p.motor_r = 0
    p.motor_l = 0
    p.motor_psi = 0
    p.motor_sf = 0
    return p


def typical_em100() -> "VotolParameters":
    return apply_typical_em100(VotolParameters())


# --------------------------------------------------------------------------- saklama aralıkları
#
# Sürücüden okunabilecek TÜM değerlerin aralığı (bayt düzeninden çıkar). Arayüzdeki giriş
# kutuları en az bu kadar geniş olmalıdır; aksi halde sürücüdeki değer ekranda sessizce
# kırpılır ve "Sürücüye yaz" ile kırpılmış değer geri yazılır (v3.0'daki 2000 A hatası).
# Şemadaki lo/hi değerleri yalnızca "önerilen aralık"tır ve uyarı için kullanılır.

_U16 = (0, 65535)
_S16 = (-32768, 32767)
_U8 = (0, 255)
STORAGE_RANGE: Dict[str, Tuple[float, float]] = {
    # sayfa 1
    "over_voltage": (0, 6553.5), "soft_under_voltage": (0, 6553.5), "under_voltage": (0, 6553.5),
    "under_voltage_variation": (0, 25.5), "regenerative_current": _U16, "phase_current": _U16,
    "vol_cal": _U16, "cur_cal": _U16,
    # sayfa 2
    "max_bus_current": _U16, "low_speed_ratio": _U8, "mid_speed_ratio": _U8, "high_speed_ratio": _U8,
    "flux_weakening": _U16, "kp": _U16, "start_phase_current": _U16, "speed_ratio": _U8,
    "logout_time": _U8, "recovery_time": _U8, "mtpa": _U8,
    # sayfa 3
    "hall_shift_angle": _S16, "initial_temp": _U8, "over_temp": _U8, "max_temp": _U8, "tc1": _U8,
    "damping": _U16, "display_speed_adj": _U16, "reverse_speed_limit": _U8, "pole_pairs": _U8,
    "ebs_ratio": _U8, "sw_version": (0, 2.55), "hw_version": (0, 2.55),
    # sayfa 4
    "moving_assist_ratio": (0, 199), "booster_torque": _U16, "max_limited_rpm": _U16,
    "low_speed_current_ratio": _U8, "mid_speed_current_ratio": _U8, "over_modulation": _U8,
    "ki": _U16, "limit_phase_current": _U16, "protect_time": _S16,
    # sayfa 7
    "throttle_start_voltage": (0, 5.52), "throttle_end_voltage": (0, 5.52),
    "throttle_low_protect": (0, 5.52), "throttle_high_protect": (0, 5.52),
    "rate_of_decline": _U8, "rate_of_rise": _U8, "start_torque": _U16, "combinative_torque": _U16,
    "motor_r": _U16, "motor_l": _U16, "motor_psi": _U16, "motor_sf": _U8,
}

GEAR_UNSET = 3          # sayfa 2 bayt 11'de vites biti yok (sürücü öyle göndermiş)


def _gear_from_flags(fl: int) -> int:
    if fl & 0x08:
        return 0
    if fl & 0x04:
        return 1
    if fl & 0x02:
        return 2
    return GEAR_UNSET


def _moving_assist_from_raw(raw: int) -> int:
    return (raw * 100 + 99) >> 15


def _resolved(p: VotolParameters) -> VotolParameters:
    """'Seçilmedi' (None) alanları, sayfanın ham baytlarından çözülen değerle doldurur.
    Böylece seçilmemiş bir alan paketlenirken ham baytı değişmez (okunmadıysa 0 kalır)."""
    if not p.unselected():
        return p
    q = p.copy()
    t = VotolParameters()
    for i in range(PAGE_COUNT):
        unpack_page(t, i + 1, bytes(p.raw[i]))
    for k, v in vars(q).items():
        if v is None:
            setattr(q, k, getattr(t, k))
    for i, pt in enumerate(q.ports):
        for kk in ("func", "branch"):
            if pt.get(kk) is None:
                pt[kk] = t.ports[i][kk]
    return q


def pack_page(p: VotolParameters, page: int) -> bytearray:
    """Bir sayfanın 17 baytlık verisini üretir."""
    p = _resolved(p)
    d = bytearray(p.raw[page - 1])

    if page == 1:
        d[0] = p.model_code & 0xFF
        d[1] = (p.battery_voltage_idx & 0x0F) | ((p.brand & 0x0F) << 4)
        put16(d, 2, trunc_i(f32(f32(p.over_voltage) * f32(10.0))))
        put16(d, 4, trunc_i(f32(f32(p.soft_under_voltage) * f32(10.0))))
        d[6] = trunc_i(f32(f32(p.under_voltage_variation) * f32(10.0))) & 0xFF
        put16(d, 7, p.regenerative_current)
        put16(d, 9, p.phase_current)
        put16(d, 11, trunc_i(f32(f32(p.under_voltage) * f32(10.0))))
        put16(d, 13, p.vol_cal)
        put16(d, 15, p.cur_cal)

    elif page == 2:
        put16(d, 0, p.max_bus_current)
        d[2] = p.low_speed_ratio & 0xFF
        d[3] = p.mid_speed_ratio & 0xFF
        d[4] = p.high_speed_ratio & 0xFF
        put16(d, 5, p.flux_weakening)
        put16(d, 7, p.kp)
        put16(d, 9, p.start_phase_current)
        fl = 0
        if p.motor_type_v:
            fl |= 0x10
        if p.soft_start_enable:
            fl |= 0x80
        if p.motor_noise_reduction:
            fl |= 0x40
        if p.switch_3speed:
            fl |= 0x20
        if p.speed_limit_enable:
            fl |= 0x01
        # GEAR_UNSET: sürücüde vites biti yoktu ve kullanıcı değiştirmedi -> bit yazılmaz
        fl |= {0: 0x08, 1: 0x04, 2: 0x02}.get(p.default_gear, 0)
        d[11] = fl
        d[12] = p.speed_ratio & 0xFF
        # 1..16 dışındaki ham değer (sürücüden öyle gelmişse) aynen korunur
        d[13] = p.soft_start_grade & 0xFF
        d[14] = p.logout_time & 0xFF
        d[15] = p.recovery_time & 0xFF
        d[16] = p.mtpa & 0xFF

    elif page == 3:
        put16(d, 0, p.hall_shift_angle)
        d[2] = p.initial_temp & 0xFF
        d[3] = p.over_temp & 0xFF
        d[4] = p.max_temp & 0xFF
        d[5] = ((p.speed_fall & 0x0F) << 4) | (p.speed_rise & 0x0F)
        d[6] = p.tc1 & 0xFF
        put16(d, 7, p.damping)
        put16(d, 9, p.display_speed_adj)
        d[11] = p.reverse_speed_limit & 0xFF
        fl = 0
        if p.direction_rev:
            fl = 0x80
        if p.auto_logout_enable:
            fl |= 0x40
        if p.exchange_hall:
            fl |= 0x20
        if p.exchange_phase:
            fl |= 0x10
        if p.hhc_enable:
            fl |= 0x08
        d[12] = fl
        d[13] = p.pole_pairs & 0xFF
        d[14] = p.ebs_ratio & 0xFF
        # d[15], d[16] = SW / HW sürümü. Salt okunur bilgi; okunan bayt aynen geri yazılır.
        # (Orijinal yazılım bunları (v + 0.01) * 100 ile yeniden hesaplar ve float hatası
        #  yüzünden her yazmada sürüm baytını 1 artırır; bu hata bilerek taşınmadı.)

    elif page == 4:
        fl = 0
        if p.moving_assist:
            fl |= 0x01
        if p.constant_speed:
            fl |= 0x02
        if not p.speedometer_hall:
            fl |= 0x04
        if p.cruise_enable:
            fl |= 0x08
        if p.double_voltage:
            fl |= 0x10
        if p.double_voltage_high:
            fl |= 0x20
        if p.secure_boot:
            fl |= 0x40
        d[0] = fl
        # oran -> ham dönüşümü kayıplı; oran değişmediyse ham değeri aynen koru
        if _moving_assist_from_raw(u16(d[1], d[2])) != p.moving_assist_ratio:
            # 200 ve üstü 16 bite sığmaz (taşınca 0 olur); en büyük ham değerde tutulur
            put16(d, 1, min(0xFFFF, ((p.moving_assist_ratio & 0xFFFFFFFF) << 15) // 100))
        put16(d, 3, p.booster_torque)
        put16(d, 5, p.max_limited_rpm)
        d[7] = p.low_speed_current_ratio & 0xFF
        d[8] = p.mid_speed_current_ratio & 0xFF
        d[9] = p.over_modulation & 0xFF
        put16(d, 10, p.ki)
        put16(d, 12, p.limit_phase_current)
        put16(d, 14, p.protect_time)
        d[16] = p.weak_flux & 0xFF

    elif page in (5, 6):
        base = 0 if page == 5 else 8
        # Orijinal yazılım her portun üst 4 bitini 0xC olarak gönderir; uyum için aynısı yapılır.
        word = 0xCCCC
        for i in range(8):
            pt = p.ports[base + i]
            word = (word & 0xF7FF) | ((pt["la"] & 1) << 11)
            word = (word & 0xFF80) | (pt["func"] & 0x7F)
            word = (word & 0xF97F) | ((pt["io"] & 1) << 7) | ((pt["branch"] & 3) << 9)
            word = (word & 0xFEFF) | ((pt["sw"] & 1) << 8)
            put16(d, i * 2, word)
        # sayfa 6'nın son baytı (CAN ayarı) yazmada değiştirilmez, okunan değer korunur

    elif page == 7:
        def thr(v: float) -> int:
            return trunc_i(f32(f32(v) * f32(255.0)) / 5.5) & 0xFF
        d[0] = thr(p.throttle_start_voltage)
        d[1] = thr(p.throttle_end_voltage)
        d[2] = thr(p.throttle_low_protect)
        d[3] = thr(p.throttle_high_protect)
        d[4] = p.rate_of_decline & 0xFF
        d[5] = p.rate_of_rise & 0xFF
        put16(d, 6, p.start_torque)
        put16(d, 8, p.combinative_torque)
        put16(d, 10, p.motor_r)
        put16(d, 12, p.motor_l)
        put16(d, 14, p.motor_psi)
        d[16] = p.motor_sf & 0xFF

    return d


def unpack_page(p: VotolParameters, page: int, data: bytes) -> None:
    """Sürücüden gelen 17 baytı modele uygular."""
    d = bytes(data[:PAYLOAD_LEN])
    p.raw[page - 1] = bytearray(d)

    if page == 1:
        p.model_code = d[0]
        p.battery_voltage_idx = d[1] & 0x0F
        p.brand = d[1] >> 4
        p.over_voltage = round(u16(d[2], d[3]) / 10.0, 1)
        p.soft_under_voltage = round(u16(d[4], d[5]) / 10.0, 1)
        p.under_voltage_variation = round(d[6] / 10.0, 1)
        p.regenerative_current = u16(d[7], d[8])
        p.phase_current = u16(d[9], d[10])
        p.under_voltage = round(u16(d[11], d[12]) / 10.0, 1)
        p.vol_cal = u16(d[13], d[14])
        p.cur_cal = u16(d[15], d[16])

    elif page == 2:
        p.max_bus_current = u16(d[0], d[1])
        p.low_speed_ratio = d[2]
        p.mid_speed_ratio = d[3]
        p.high_speed_ratio = d[4]
        p.flux_weakening = u16(d[5], d[6])
        p.kp = u16(d[7], d[8])
        p.start_phase_current = u16(d[9], d[10])
        fl = d[11]
        p.soft_start_enable = bool(fl & 0x80)
        p.motor_noise_reduction = bool(fl & 0x40)
        p.switch_3speed = bool(fl & 0x20)
        p.motor_type_v = bool(fl & 0x10)
        p.speed_limit_enable = bool(fl & 0x01)
        p.default_gear = _gear_from_flags(fl)
        p.speed_ratio = d[12]
        p.soft_start_grade = d[13]          # 1..16 dışıysa arayüz "Kod N" olarak gösterir
        p.logout_time = d[14]
        p.recovery_time = d[15]
        p.mtpa = d[16]

    elif page == 3:
        p.hall_shift_angle = s16(d[0], d[1])
        p.initial_temp = d[2]
        p.over_temp = d[3]
        p.max_temp = d[4]
        p.speed_rise = d[5] & 0x0F
        p.speed_fall = d[5] >> 4
        p.tc1 = d[6]
        p.damping = u16(d[7], d[8])
        p.display_speed_adj = u16(d[9], d[10])
        p.reverse_speed_limit = d[11]
        fl = d[12]
        p.direction_rev = bool(fl & 0x80)
        p.auto_logout_enable = bool(fl & 0x40)
        p.exchange_hall = bool(fl & 0x20)
        p.exchange_phase = bool(fl & 0x10)
        p.hhc_enable = bool(fl & 0x08)
        p.pole_pairs = d[13]
        p.ebs_ratio = d[14]
        p.sw_version = d[15] / 100.0
        p.hw_version = d[16] / 100.0

    elif page == 4:
        fl = d[0]
        p.moving_assist = bool(fl & 0x01)
        p.constant_speed = bool(fl & 0x02)
        p.speedometer_hall = not bool(fl & 0x04)
        p.cruise_enable = bool(fl & 0x08)
        p.double_voltage = bool(fl & 0x10)
        p.double_voltage_high = bool(fl & 0x20)
        p.secure_boot = bool(fl & 0x40)
        p.moving_assist_ratio = _moving_assist_from_raw(u16(d[1], d[2]))
        p.booster_torque = u16(d[3], d[4])
        p.max_limited_rpm = u16(d[5], d[6])
        p.low_speed_current_ratio = d[7]
        p.mid_speed_current_ratio = d[8]
        p.over_modulation = d[9]
        p.ki = u16(d[10], d[11])
        p.limit_phase_current = u16(d[12], d[13])
        p.protect_time = s16(d[14], d[15])
        p.weak_flux = d[16]

    elif page in (5, 6):
        base = 0 if page == 5 else 8
        for i in range(8):
            w = u16(d[i * 2], d[i * 2 + 1])
            p.ports[base + i] = {
                "func": w & 0x7F,
                "io": (w >> 7) & 1,
                "sw": (w >> 8) & 1,
                "branch": (w >> 9) & 3,
                "la": (w >> 11) & 1,
            }
        if page == 6:
            p.can_id_idx = min(7, d[16] & 0x0F)
            p.can_baud_idx = (d[16] >> 4) & 0x03
            p.can_auto_baud = bool((d[16] >> 4) & 0x08)

    elif page == 7:
        def thr(raw: int) -> float:
            return math.floor((raw * 550) // 255 + 2.2) / 100.0
        p.throttle_start_voltage = thr(d[0])
        p.throttle_end_voltage = thr(d[1])
        p.throttle_low_protect = thr(d[2])
        p.throttle_high_protect = thr(d[3])
        p.rate_of_decline = d[4]
        p.rate_of_rise = d[5]
        p.start_torque = u16(d[6], d[7])
        p.combinative_torque = u16(d[8], d[9])
        p.motor_r = u16(d[10], d[11])
        p.motor_l = u16(d[12], d[13])
        p.motor_psi = u16(d[14], d[15])
        p.motor_sf = d[16]


def write_frame(p: VotolParameters, page: int) -> bytes:
    f = bytearray(FRAME_LEN)
    f[0] = HEADER_PC
    f[2] = DEVICE_ADDR
    f[3] = ord("P")
    f[4] = page
    f[5:22] = pack_page(p, page)
    return finalize(f)


def all_write_frames(p: VotolParameters) -> List[bytes]:
    return [write_frame(p, i) for i in range(1, PAGE_COUNT + 1)]


def page_frame_from_ctrl(page: int, payload: bytes) -> bytes:
    f = bytearray(FRAME_LEN)
    f[0] = HEADER_CTRL
    f[2] = DEVICE_ADDR
    f[3] = ord("R")
    f[4] = page
    f[5:22] = payload[:PAYLOAD_LEN]
    return finalize(f)


# --------------------------------------------------------------------------- SHOW (canlı veri sorgusu)

class RemoteControl:
    """Orijinal gelişmiş sayfadaki 'remote control' kutusu. SHOW paketinde gönderilir."""

    def __init__(self) -> None:
        self.enabled = False         # 0x55 = uzaktan, 0xAA = yerel
        self.throttle_volts = 0.0    # kaydırıcı (V)
        self.gear = 0                # 0=L 1=M 2=H 3=S
        self.brake = False
        self.reverse = False
        self.lock = False
        self.switch_state = 0        # 0/1/2 (üç durumlu anahtar)


def throttle_raw(volts: float) -> int:
    # Kaydırıcı 0.01 V adımlıdır; orijinal değer *59.4545 ile çarpılır
    steps = int(round(volts * 100))
    return trunc_i(steps * 59.45454545454545) & 0xFFFF


def show_frame(p: VotolParameters, rc: Optional[RemoteControl] = None, can_mode: bool = False,
               calibration_write: bool = False) -> bytes:
    """250 ms'de bir gönderilen SHOW sorgusu."""
    rc = rc or RemoteControl()
    f = bytearray(FRAME_LEN)
    f[0] = HEADER_PC
    f[2] = DEVICE_ADDR
    f[3:7] = b"SHOW"
    if can_mode:
        f[5] = ord("O") + (p.can_id_idx & 7)
        f[6] = ord("A") if p.can_auto_baud else ord("W") + (p.can_baud_idx & 3)
    f[12] = 0x55 if rc.enabled else 0xAA
    put16(f, 13, throttle_raw(rc.throttle_volts) if rc.enabled else 0)
    b = rc.gear & 0xFF
    if rc.brake:
        b |= 0x80
    if rc.reverse:
        b |= 0x40
    if rc.lock:
        b |= 0x20
    if rc.switch_state == 1:
        b |= 0x10
    elif rc.switch_state == 2:
        b |= 0x08
    f[15] = b
    f[16] = p.weak_flux & 0xFF
    f[17] = 0x55 if calibration_write else 0xAA
    put16(f, 18, p.vol_cal)
    put16(f, 20, p.cur_cal)
    return finalize(f)


# --------------------------------------------------------------------------- canlı veri

class TelemetryData:
    def __init__(self) -> None:
        self.valid = False
        self.kind = ""
        self.rpm = 0
        self.voltage = 0.0
        self.current = 0.0
        self.fault_code = 0
        self.controller_temp = 0
        self.motor_temp = 0
        self.temp_coefficient = 0
        self.gear_idx = 0
        self.is_reverse = False
        self.is_park = False
        self.is_brake = False
        self.is_antitheft = False
        self.is_sidestand = False
        self.is_regen = False
        self.state_idx = 0

    @property
    def state_name(self) -> str:
        if 0 <= self.state_idx < len(CONTROLLER_STATES):
            return CONTROLLER_STATES[self.state_idx]
        return f"#{self.state_idx}"

    @property
    def active_faults(self) -> List[Tuple[int, str, str]]:
        return [(bit, n, d) for bit, (n, d) in ERROR_CODES.items() if self.fault_code & bit]

    @property
    def gear_name(self) -> str:
        return "LMHS"[self.gear_idx & 3]

    def as_row(self) -> List:
        return [self.rpm, self.voltage, self.current, self.controller_temp, self.motor_temp,
                self.temp_coefficient, self.gear_name, int(self.is_reverse), int(self.is_park),
                int(self.is_brake), int(self.is_regen), self.state_name, f"0x{self.fault_code:08X}"]


TELEMETRY_CSV_HEADER = ["zaman", "rpm", "voltaj_V", "akim_A", "surucu_C", "motor_C",
                        "sicaklik_katsayisi", "vites", "geri", "park", "fren", "rejen",
                        "durum", "ariza"]


def parse_telemetry(frame: bytes, t: Optional[TelemetryData] = None) -> TelemetryData:
    """YB / E1 / E2 paketi."""
    t = t or TelemetryData()
    t.kind = frame[3:5].decode("ascii", "replace")
    t.voltage = u16(frame[5], frame[6]) / 10.0
    t.current = s16(frame[7], frame[8]) / 10.0
    t.fault_code = (frame[10] << 24) | (frame[11] << 16) | (frame[12] << 8) | frame[13]
    t.rpm = s16(frame[14], frame[15])
    t.controller_temp = frame[16] - 50
    t.motor_temp = frame[17] - 50
    t.temp_coefficient = u16(frame[18], frame[19])
    g = frame[20]
    t.gear_idx = g & 0x03
    t.is_reverse = not (g & 0x04)
    t.is_park = not (g & 0x08)
    t.is_brake = not (g & 0x10)
    t.is_antitheft = not (g & 0x20)
    t.is_sidestand = not (g & 0x40)
    t.is_regen = not (g & 0x80)
    t.state_idx = frame[21]
    t.valid = True
    return t


def build_telemetry_frame(t: TelemetryData, kind: bytes = b"YB") -> bytes:
    """Emülatör ve testler için: sürücünün göndereceği YB paketini üretir."""
    f = bytearray(FRAME_LEN)
    f[0] = HEADER_CTRL
    f[2] = DEVICE_ADDR
    f[3:5] = kind
    put16(f, 5, int(round(t.voltage * 10)))
    put16(f, 7, int(round(t.current * 10)))
    f[10] = (t.fault_code >> 24) & 0xFF
    f[11] = (t.fault_code >> 16) & 0xFF
    f[12] = (t.fault_code >> 8) & 0xFF
    f[13] = t.fault_code & 0xFF
    put16(f, 14, t.rpm)
    f[16] = (t.controller_temp + 50) & 0xFF
    f[17] = (t.motor_temp + 50) & 0xFF
    put16(f, 18, t.temp_coefficient)
    g = t.gear_idx & 3
    if not t.is_reverse:
        g |= 0x04
    if not t.is_park:
        g |= 0x08
    if not t.is_brake:
        g |= 0x10
    if not t.is_antitheft:
        g |= 0x20
    if not t.is_sidestand:
        g |= 0x40
    if not t.is_regen:
        g |= 0x80
    f[20] = g
    f[21] = t.state_idx & 0xFF
    return finalize(f)


# --------------------------------------------------------------------------- çerçeve ayıklayıcı

class FrameParser:
    """Seri akıştan 24 baytlık geçerli çerçeveleri ayıklar."""

    def __init__(self) -> None:
        self.buf = bytearray()
        self.bad_frames = 0

    def feed(self, data: bytes) -> List[bytes]:
        self.buf.extend(data)
        out: List[bytes] = []
        while True:
            # başlık ara: C0 veya C9 ve ardından sıfırdan farklı uzunluk
            start = -1
            for i in range(len(self.buf) - 1):
                if self.buf[i] in (HEADER_CTRL, HEADER_PC) and self.buf[i + 1] != 0:
                    start = i
                    break
            if start < 0:
                if len(self.buf) > 1:
                    del self.buf[:-1]
                break
            if start:
                del self.buf[:start]
            length = self.buf[1] + 4
            if length > 64:
                del self.buf[:1]
                continue
            if len(self.buf) < length:
                break
            cand = bytes(self.buf[:length])
            chk = cand[0]
            for b in cand[1:length - 2]:
                chk ^= b
            if chk == cand[length - 2] and cand[length - 1] == TRAILER:
                out.append(cand)
                del self.buf[:length]
            else:
                self.bad_frames += 1
                del self.buf[:1]
        return out


# --------------------------------------------------------------------------- .ini

def export_ini(p: VotolParameters) -> str:
    """Orijinal ile aynı: her sayfanın 17 baytı, işaretli char olarak '%d\\r\\n'."""
    lines = []
    for page in range(1, PAGE_COUNT + 1):
        for b in pack_page(p, page):
            lines.append(str(b - 256 if b > 127 else b))
    return "\r\n".join(lines) + "\r\n"


def parse_ini_bytes(content: str) -> List[bytes]:
    tokens = [t.strip() for t in content.replace("\r", "\n").split("\n") if t.strip()]
    if len(tokens) < PAGE_COUNT * PAYLOAD_LEN:
        raise ValueError(f"Dosyada {len(tokens)} değer var, en az 119 olmalı.")
    vals = []
    for t in tokens[:PAGE_COUNT * PAYLOAD_LEN]:
        vals.append(int(t) & 0xFF)
    return [bytes(vals[i * 17:(i + 1) * 17]) for i in range(PAGE_COUNT)]


def import_ini(content: str, p: VotolParameters, keep_calibration: bool = True) -> None:
    pages = parse_ini_bytes(content)
    vol_cal, cur_cal = p.vol_cal, p.cur_cal
    for i, data in enumerate(pages, start=1):
        unpack_page(p, i, data)
    if keep_calibration and (vol_cal or cur_cal):
        p.vol_cal, p.cur_cal = vol_cal, cur_cal


# --------------------------------------------------------------------------- komutlar

COMMANDS = {
    "LDGET": "Tüm parametreleri oku",
    "RESET": "Sürücüyü yeniden başlat (arızaları temizler)",
    "CLERR": "Arıza kayıtlarını temizle (CAN modu)",
    "CLESR": "Arıza kayıtlarını temizle",
    "RESTT": "Hata ayıklama hattını yeniden başlat (reset usb)",
    "RSFSE": "Sürücü yapılandırmasını fabrika ayarına döndür",
    "SWTCE": "SW anahtarı (fabrika menüsü)",
}


def clear_faults_command(can_mode: bool) -> bytes:
    return make_command("CLERR" if can_mode else "CLESR")
