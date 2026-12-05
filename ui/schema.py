"""
Arayüzdeki tüm parametre alanlarının tanımı.

Her alan: model özniteliği, etiket, tip, sınırlar, birim ve üç parçalı yardım metni
(Nedir / Ne işe yarar / Önerilen değer). Açıklamalar üreticinin "Controller Debugging
Manual" belgesine dayanır.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from backend import protocol as P


@dataclass
class Field:
    key: str
    label: str
    kind: str = "int"                 # int / float / bool / choice / radio
    lo: float = 0
    hi: float = 65535
    step: float = 1
    decimals: int = 0
    unit: str = ""
    what: str = ""
    why: str = ""
    advice: str = ""
    choices: Sequence = field(default_factory=list)   # (değer, etiket)
    readonly: bool = False
    unknown_labels: dict = field(default_factory=dict)  # listede olmayan değerler için etiket
    revert_outside: Optional[Tuple[float, float]] = None  # bu aralık dışı girişi geri al (orijinal gibi)

    def help_html(self) -> str:
        parts = [f"<b>{self.label}</b>"]
        if self.what:
            parts.append(f"<p><span style='color:#2dd4bf'>Nedir:</span> {self.what}</p>")
        if self.why:
            parts.append(f"<p><span style='color:#2dd4bf'>Etkisi:</span> {self.why}</p>")
        if self.advice:
            parts.append(f"<p><span style='color:#f5b544'>Öneri:</span> {self.advice}</p>")
        return "".join(parts)


@dataclass
class Card:
    title: str
    fields: List[Field]
    subtitle: str = ""
    column: int = 0
    expert: bool = False


MODEL_CHOICES = [(c, n) for c, n in P.MODEL_CODES]
BATTERY_CHOICES = list(enumerate(P.BATTERY_VOLTAGES))
BRAND_CHOICES = [(i, f"{i}") for i in range(16)]
GEAR_CHOICES = [(0, "Düşük (L)"), (1, "Orta (M)"), (2, "Yüksek (H)")]
GRADE_CHOICES = [(i, str(i)) for i in range(1, 17)]
NIBBLE_CHOICES = [(i, str(i + 1)) for i in range(16)]


# --------------------------------------------------------------------- Batarya & Gaz
PAGE_BATTERY = [
    Card("Sürücü ve batarya", [
        Field("model_code", "Sürücü modeli", "choice", choices=MODEL_CHOICES,
              what="Sürücünün donanım modeli (sayfa 1, bayt 0).",
              why="Sürücüden okunur. Firmware model koduna göre limitleri belirler.",
              advice="Sürücüden okunan değeri değiştirmeyin."),
        Field("battery_voltage_idx", "Batarya voltajı", "choice", choices=BATTERY_CHOICES,
              what="Sistemin nominal batarya voltajı.",
              why="Voltaj koruma eşiklerinin hangi aralıkta değerlendirileceğini belirler.",
              advice="Batarya paketinizin nominal voltajını seçin."),
        Field("brand", "Marka kodu", "choice", choices=BRAND_CHOICES,
              what="Üretici marka kodu (sayfa 1, bayt 1 üst 4 bit).",
              advice="Sürücüden okunan değeri koruyun."),
    ], column=0),
    Card("Batarya koruması", [
        Field("over_voltage", "Aşırı voltaj", "float", 20, 150, 0.1, 1, "V",
              "Bu voltajın üstünde sürücü motoru durdurur.",
              "Kontak açıldığında araç hareket etmiyorsa aşırı voltaj korumasına girmiş olabilir.",
              "Tam dolu batarya voltajının biraz üstü. 72V kurşun-asit örneği: 89.5 V."),
        Field("under_voltage", "Düşük voltaj", "float", 10, 150, 0.1, 1, "V",
              "Bu voltajın altında sürücü çalışmayı durdurur.",
              "Batarya bu değer + histerezis seviyesine şarj olana kadar araç çalışmaz.",
              "Lityum bataryada BMS kesme voltajının üstünde olmalı. Örnek: 63 V."),
        Field("soft_under_voltage", "Yumuşak düşük voltaj", "float", 10, 150, 0.1, 1, "V",
              "Bu voltajın altında akım ve hız kademeli düşürülür.",
              "Batarya bitmeden önce gücü azaltarak bataryayı korur.",
              "Düşük voltajdan yaklaşık 3 V yüksek. Örnek: 66 V."),
        Field("under_voltage_variation", "Düşük voltaj histerezisi", "float", 0, 6, 0.1, 1, "V",
              "Düşük voltaj arızasından çıkmak için gereken fark.",
              "Örnek: düşük voltaj 63 V ve histerezis 1 V ise araç 64 V'ta tekrar çalışır.",
              "Genellikle 1."),
        Field("regenerative_current", "Rejeneratif akım", "int", 0, 500, 1, 0, "A",
              "Fren ve gaz bırakmada bataryaya geri verilen en yüksek şarj akımı.",
              "Çok yüksek değer BMS korumasını tetikleyebilir.",
              "Bataryanın kabul ettiği en yüksek şarj akımı. Geri şarj desteklemiyorsa 0."),
        Field("phase_current", "Faz akımı sınırı", "int", 0, 2000, 1, 0, "A",
              "Motora verilen en yüksek faz akımı. Sürücüdeki ham değer ölçeksiz gösterilir "
              "(orijinal programdaki 'Phase current' kutusuyla aynı sayı).",
              "Çok yüksek değer sürücüyü ısıtır ve MOSFET'leri yakabilir.",
              "Üreticinin model için verdiği değeri aşmayın."),
    ], column=0),
    Card("Gaz kolu", [
        Field("throttle_low_protect", "Düşük koruma", "float", 0, 5.52, 0.01, 2, "V",
              "Kontak açılırken gaz sinyali bunun altındaysa gaz arızası verilir.",
              advice="Genellikle 0.3 – 0.8 V."),
        Field("throttle_start_voltage", "Başlangıç voltajı", "float", 0, 5.52, 0.01, 2, "V",
              "Motorun dönmeye başladığı gaz voltajı.",
              advice="Gaz kolunun boştaki voltajından biraz yüksek. Örnek: 1.2 – 1.3 V."),
        Field("throttle_end_voltage", "Tam gaz voltajı", "float", 0, 5.52, 0.01, 2, "V",
              "Tam çıkışa ulaşılan gaz voltajı.",
              advice="Gaz kolunun en yüksek voltajından biraz düşük. Örnek: 4.2 – 4.3 V."),
        Field("throttle_high_protect", "Yüksek koruma", "float", 0, 5.52, 0.01, 2, "V",
              "Gaz voltajı bunun üstüne çıkarsa motor durur (kopuk kablo koruması).",
              advice="Örnek: 4.6 – 4.8 V."),
    ], column=1),
    Card("Kalkış", [
        Field("rate_of_rise", "Hızlanma eğimi", "int", 10, 255, 1, 0, "",
              "Gaz açıldığında torkun artış hızı.", "Yüksek değer daha sert kalkış.",
              "10 – 255."),
        Field("rate_of_decline", "Yavaşlama eğimi", "int", 10, 200, 1, 0, "",
              "Gaz bırakıldığında torkun düşüş hızı.",
              "Yüksek değer gaz bırakınca daha belirgin yavaşlama.", "10 – 200."),
        Field("start_torque", "Kalkış torku", "int", 0, 65535, 1, 0, "",
              "Kalkıştaki başlangıç torku (dişli boşluğu için).", advice="Genellikle 0."),
        Field("combinative_torque", "Birleşik tork (gecikme)", "int", 0, 350, 1, 0, "",
              "Dişli boşluğu alma süresi. Büyük değer daha belirgin kalkış gecikmesi.",
              advice="Şanzımanlı orta motorlar için. 0 – 350."),
    ], column=1),
]

# --------------------------------------------------------------------- Akım & Vites
PAGE_CURRENT = [
    Card("Akım ve akı zayıflatma", [
        Field("max_bus_current", "Ana bara akımı", "int", 0, 2000, 1, 0, "A",
              "Bataryadan çekilecek en yüksek akım.",
              "Fazla yüksek değer sürücü MOSFET'lerini yakabilir.",
              "Mühendis önerisine göre ayarlayın."),
        Field("start_phase_current", "Kalkış faz akımı", "int", 0, 2000, 1, 0, "A",
              "İlk hızlanma bölümündeki en yüksek faz akımı.",
              advice="Faz akımı sınırından küçük veya eşit olmalı."),
        Field("limit_phase_current", "Sınırlı faz akımı", "int", 0, 2000, 1, 0, "A",
              "Kondansatör koruma süresi dolduğunda uygulanan faz akımı.",
              advice="Üretici belgesindeki değeri kullanın."),
        Field("protect_time", "Koruma süresi", "int", -32768, 32767, 1, 0, "",
              "En yüksek faz akımının sürdürülebileceği süre.",
              advice="Üretici belgesindeki değeri kullanın."),
        Field("flux_weakening", "Akı zayıflatma", "int", 0, 5000, 10, 0, "",
              "Motoru nominal hızının üstünde döndürmek için alan zayıflatma.",
              "Yüksek değer daha fazla hız, ama motorda mıknatıs kaybı ve MOSFET yanma riski.",
              "En fazla 5000. Hub motorda hız artışı %120 – %135'i geçmemeli."),
        Field("ki", "KI", "int", 100, 1200, 50, 0, "",
              "Yüksek hızdaki titreşim ayarı.", "Titreşim varsa artırın, yoksa azaltın.",
              "100 – 1200, 50'şer adım."),
        Field("kp", "KP", "int", 0, 65535, 10, 0, "",
              "Kalkıştaki motor sesi ve rezonans ayarı.",
              "Ses ve rezonans yüksekse küçültün, değilse artırın."),
        Field("over_modulation", "Aşırı modülasyon", "int", 0, 100, 1, 0, "",
              "Nominal hızı artırarak boşta akımı düşürür.",
              advice="Hub motor 0 – 14, orta motor 10 – 20."),
        Field("mtpa", "MTPA", "int", 0, 255, 1, 0, "",
              "Amper başına en yüksek tork eşleşmesi (V-mıknatıslı orta motorlar).",
              advice="Hub motor 15. Orta motor: <2000W 45, 2000W 65, 3000W 85, >3000W 105."),
    ], column=0),
    Card("Üç vites", [
        Field("switch_3speed", "Vites seçimi", "radio", choices=[(False, "Buton"), (True, "Anahtar")],
              what="Vitesin butonla mı anahtarla mı seçildiği.",
              advice="Port ayarları bu seçimle uyumlu olmalı."),
        Field("default_gear", "Açılış vitesi", "choice", choices=GEAR_CHOICES,
              what="Kontak açıldığında seçili vites (buton modunda geçerli).",
              unknown_labels={P.GEAR_UNSET: "Ayarsız (sürücüde vites biti yok)"}),
        Field("low_speed_ratio", "1. vites hız", "int", 0, 100, 1, 0, "%",
              "Düşük vites hızı = oran × en yüksek devir."),
        Field("mid_speed_ratio", "2. vites hız", "int", 0, 100, 1, 0, "%"),
        Field("high_speed_ratio", "3. vites hız", "int", 0, 100, 1, 0, "%"),
        Field("low_speed_current_ratio", "1. vites akım", "int", 0, 100, 1, 0, "%",
              "Düşük vites akımı = oran × ana bara akımı."),
        Field("mid_speed_current_ratio", "2. vites akım", "int", 0, 100, 1, 0, "%"),
    ], column=1),
    Card("Kalkış ve hız sınırı", [
        Field("soft_start_enable", "Yumuşak kalkış", "bool",
              what="Kapalıysa sert kalkış.", advice="Seviye yükseldikçe kalkış gücü artar."),
        Field("soft_start_grade", "Yumuşak kalkış seviyesi", "choice", choices=GRADE_CHOICES),
        Field("speed_limit_enable", "Hız sınırı", "bool",
              what="Sınır hız = oran × en yüksek devir."),
        Field("speed_ratio", "Hız sınırı oranı", "int", 0, 100, 1, 0, "%"),
        Field("max_limited_rpm", "En yüksek devir", "int", 0, 65535, 10, 0, "rpm",
              "Motorun ulaşacağı en yüksek devir.",
              advice="Genellikle ≤ motor nominal devri + akı zayıflatma değeri."),
        Field("constant_speed", "Sabit hız", "bool",
              what="Güç aralığında motor devrini sabit tutar."),
        Field("hhc_enable", "Yokuşta tutma (HHC)", "bool",
              what="Yokuşta geri kaymayı önleyen park desteği."),
    ], column=1),
    Card("S modu otomatik çıkış", [
        Field("auto_logout_enable", "Otomatik çıkış", "bool",
              what="S (spor) modu süre dolunca hız ve akımı otomatik düşürür."),
        Field("logout_time", "Çıkış süresi", "int", 0, 255, 1, 0, "s"),
        Field("recovery_time", "Tekrar kullanım beklemesi", "int", 0, 255, 1, 0, "s",
              "S modunun tekrar kullanılabilmesi için geçmesi gereken süre."),
    ], column=0),
]

# --------------------------------------------------------------------- Motor
PAGE_MOTOR = [
    Card("Motor", [
        Field("pole_pairs", "Kutup çifti", "int", 1, 255, 1, 0, "",
              "Motorun kutup çifti sayısı.", "Yanlış değer hız göstergesini ve devri bozar.",
              "Motor etiketine göre."),
        Field("hall_shift_angle", "Hall kayma açısı", "int", -180, 180, 1, 0, "°",
              advice="Hub motorlarda genellikle -60.",
              revert_outside=(-180, 180)),
        Field("direction_rev", "Dönüş yönü", "radio", choices=[(False, "İleri (FWD)"), (True, "Geri (REV)")]),
        Field("exchange_hall", "Hall sarı-mavi değiştir", "bool",
              what="Kablo değiştirmeden hall sırasını ters çevirir."),
        Field("exchange_phase", "Faz mavi-yeşil değiştir", "bool"),
        Field("motor_type_v", "Mıknatıs tipi", "radio",
              choices=[(False, "Yüzey montaj (hub)"), (True, "V-tipi (orta motor)")]),
    ], column=0),
    Card("Çıkış ve sürüş", [
        Field("speedometer_hall", "Hız göstergesi", "radio",
              choices=[(False, "Tek hat (One-Lin)"), (True, "Hall")],
              advice="Port ayarı ile aynı olmalı."),
        Field("cruise_enable", "Hız sabitleyici", "bool", advice="Port ayarında cruise seçilmeli."),
        Field("moving_assist", "Yürüme desteği", "bool",
              what="Aracı itme desteği (yaklaşık 3 km/h)."),
        Field("moving_assist_ratio", "Yürüme hızı oranı", "int", 0, 100, 1, 0, "%"),
        Field("booster_torque", "Yürüme torku", "int", 0, 65535, 1, 0, ""),
        Field("reverse_speed_limit", "Geri vites hız sınırı", "int", 0, 100, 1, 0, "%",
              "Geri hız = oran × en yüksek devir."),
        Field("ebs_ratio", "EBS (motor freni) oranı", "int", 0, 100, 1, 0, "%",
              "Gaz bırakma ve frende rejeneratif fren gücü.",
              advice="2 tekerli 8 – 20, 3-4 tekerli 20 – 30."),
        Field("double_voltage", "Çift voltaj", "bool",
              advice="Port ayarında voltaj seçimi fonksiyonu gerekir."),
        Field("double_voltage_high", "Çift voltaj varsayılanı", "radio",
              choices=[(False, "Düşük"), (True, "Yüksek")]),
        Field("secure_boot", "Güvenli başlatma", "bool", advice="Varsayılan kapalı."),
    ], column=1),
    Card("Sıcaklık koruması", [
        Field("initial_temp", "Koruma başlangıcı", "int", 0, 255, 1, 0, "°C",
              "Bu sıcaklıkta güç sınırlamaya başlar."),
        Field("over_temp", "İkinci kademe", "int", 0, 255, 1, 0, "°C"),
        Field("max_temp", "Kesme sıcaklığı", "int", 0, 255, 1, 0, "°C",
              "Bu sıcaklıkta motor çıkışı kesilir."),
        Field("tc1", "Sürücü koruma (T.C.1)", "int", 0, 255, 1, 0, "°C",
              "Sürücü bu sıcaklıkta güç sınırlar, +20 °C'de çıkışı keser."),
        Field("motor_noise_reduction", "Motor gürültü azaltma", "bool"),
        Field("damping", "Sönümleme", "int", 0, 65535, 1, 0, "",
              "Motorun kendiliğinden dönmesini önler.",
              "Çok büyük değer motoru çok hızlı durdurur ve beklemede akım sesi yapar.", "10 – 30."),
        Field("display_speed_adj", "Gösterge hız ayarı / TCS", "int", 0, 65535, 265, 0, "",
              advice="265'in katları."),
    ], column=0),
    Card("Sürüm bilgisi", [
        Field("sw_version", "Yazılım sürümü", "float", 0, 2.55, 0.01, 2, "", readonly=True),
        Field("hw_version", "Donanım sürümü", "float", 0, 2.55, 0.01, 2, "", readonly=True),
    ], column=1),
    Card("Uzman motor parametreleri", [
        Field("motor_r", "R (direnç)", "int", 0, 65535),
        Field("motor_l", "L (endüktans)", "int", 0, 65535),
        Field("motor_psi", "ψ (akı)", "int", 0, 65535),
        Field("motor_sf", "S_F", "int", 0, 255),
        Field("speed_rise", "Hız artış kademesi", "choice", choices=NIBBLE_CHOICES),
        Field("speed_fall", "Hız düşüş kademesi", "choice", choices=NIBBLE_CHOICES),
    ], subtitle="Orijinal yazılımda gizli sayfadadır. Emin değilseniz değiştirmeyin.",
        column=1, expert=True),
]

ALL_FIELDS = {f.key: f for page in (PAGE_BATTERY, PAGE_CURRENT, PAGE_MOTOR)
              for c in page for f in c.fields}


# Orijinal EM_V60'ın yazmadan önce uyguladığı sert sınırlar. Orijinal bu aralık dışında yazmayı reddeder. Yeni uygulama da
# kullanıcı bu alanları aralık dışına DEĞİŞTİRİRSE yazmayı reddeder; sürücüden öyle okunmuş ve
# değiştirilmemiş değer ise aynen korunur (orijinal bu durumda hiç yazamıyordu).
# Not: hall açısı burada değil; orijinal -180..180 dışı girişi anında geri alır,
# yeni uygulamada Field.revert_outside ile aynısı yapılır.
ORIGINAL_HARD_LIMITS = {
    "under_voltage_variation": (0.0, 6.0),
    "reverse_speed_limit": (0, 100),
    "moving_assist_ratio": (0, 100),
}
