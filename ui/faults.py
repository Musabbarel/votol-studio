"""Arıza kodu → kullanıcıya 'ne yapmalı' önerisi.

Öneriler genel ve güvenlidir; teknik eşik değeri uydurulmaz. Anahtar, backend/protocol.py
ERROR_CODES içindeki bit değeridir (ad değil), böylece protokol adları değişse de eşleşme bozulmaz.
"""
from typing import Dict

ARIZA_ONERILERI: Dict[int, str] = {
    0x1: "Fren kolunu ve fren sinyal kablosunu kontrol edin; fren bırakılınca arıza kalkmalı.",
    0x2: "Akım sınırlarını düşürün ve motor/faz bağlantılarını kontrol edin.",
    0x4: "Batarya voltajını ölçün ve düşük voltaj eşiğinin bataryaya uygun olduğunu doğrulayın.",
    0x8: "Hall sensör kablosunun bağlantısını ve konnektörünü kontrol edin.",
    0x10: "Batarya voltajını ve aşırı voltaj eşiğini kontrol edin; rejen akımını azaltın.",
    0x20: "Sürücüyü yeniden başlatın; tekrarlanırsa servise başvurun.",
    0x40: "Motorun dönüşünü engelleyen bir şey olup olmadığına bakın.",
    0x80: "Gaz kolu kablosunu ve konnektörünü kontrol edin.",
    0x100: "Gaz kolunu bırakıp yeniden deneyin; gaz kolu ayarını kontrol edin.",
    0x200: "EEPROM yazma bitene kadar kontağı kapatmayın.",
    0x800: "Motor ve sürücü ayarlarını kontrol edin; ayarları yeniden yazıp tekrar deneyin.",
    0x1000: "Sürücünün soğumasını bekleyin ve havalandırmayı kontrol edin.",
    0x2000: "Yazılımsal akım sınırını ve yük koşullarını kontrol edin.",
    0x4000: "Gaz kolu arızası: kablo ve konnektörü kontrol edin.",
    0x8000: "Akım sensörü 1 bağlantısını kontrol edin.",
    0x10000: "Akım sensörü 2 bağlantısını kontrol edin.",
    0x20000: "Fren sistemini ve fren sensörünü kontrol edin.",
    0x40000: "Hall seçim ayarını motor türüne göre kontrol edin.",
    0x80000: "Sürücü içi MOSFET arızası; servise başvurun.",
    0x100000: "MOSFET kısa devresi; motoru ve bağlantıları kapatıp servise başvurun.",
    0x200000: "Motor faz kablolarından birinin kopuk olup olmadığını kontrol edin.",
    0x400000: "Faz kablolarında kısa devre olabilir; kabloları kontrol edin.",
    0x800000: "Sürücü işlemci arızası; servise başvurun.",
    0x1000000: "Ön şarj devresini ve batarya bağlantısını kontrol edin.",
    0x8000000: "Motor soğuyana kadar bekleyin; sıcaklık ayarlarını kontrol edin.",
    0x80000000: "Bataryanın şarj durumunu (SOC) kontrol edin.",
}


def oneri(bit: int) -> str:
    return ARIZA_ONERILERI.get(bit, "Ayrıntı için sürücü kılavuzuna bakın.")
