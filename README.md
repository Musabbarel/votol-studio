# VotolStudio

> **Bu proje, Ömer Musab Barel tarafından Gebze Teknik Üniversitesi Alfa Eta Elektrikli Araç
> Takımı bünyesinde geliştirilmiştir.**
>
> VotolStudio bağımsız bir projedir; VOTOL ile bir bağlantısı yoktur ve üretici tarafından
> desteklenmez. Yazılım "olduğu gibi", hiçbir garanti olmadan sunulur (bkz. [LICENSE](LICENSE)).
> Motor sürücüsüne yanlış değer yazmak motora, bataryaya veya sürücüye zarar verebilir;
> değerleri yazmadan önce kontrol etmek kullanıcının sorumluluğundadır.

## Ne yapar?

VotolStudio, VOTOL EM serisi (EM-30S, EM-50, EM-100, EM-150, EM-200) motor sürücülerini
bilgisayardan ayarlamak ve canlı verisini izlemek için Türkçe bir masaüstü uygulamasıdır.
Üreticinin yalnızca Windows'ta çalışan programının (EM_V60) yerine, Linux'ta da çalışan ve
aynı seri protokolü konuşan modern bir arayüz sunar. Aynı ayarlar için sürücüye orijinal
programla bayt bayt aynı paketleri gönderir ve `.ini` ayar dosyaları iki program arasında
ortaktır.

**Ayarlar**
- Sürücüdeki tüm parametreleri okur, değiştirir ve yazar: batarya ve voltaj korumaları,
  faz ve bara akımları, gaz kolu aralığı, vitesler, motor ve hall ayarları, 16 port.
- Her alanın yanında ne işe yaradığını ve önerilen değeri anlatan açıklama vardır.
- Değiştirilen alanın yanında sürücüdeki eski değer ve **Geri al** düğmesi görünür; menülerde
  yazılmamış değişiklik sayısı gösterilir. `Ctrl+F` ile ayarlar arasında arama yapılır.
- Yazmadan önce değişiklik listesi (eski → yeni, birimli) onaya sunulur; akım ve voltaj
  sınırları gibi riskli alanlar ayrıca işaretlenir.
- Her yazmadan önce sürücünün ayarları otomatik yedeklenir; son yazmadan önceki ayarlara
  dönülebilir. Adlandırılmış ayar profilleri kaydedilebilir; bir `.ini` dosyası sürücüdeki
  ayarlarla yan yana karşılaştırılabilir.

**Canlı veri**
- Devir, voltaj, akım, sürücü ve motor sıcaklığı, vites ve durum 250 ms'de bir güncellenir.
- Aktif arızalar açıklama ve "ne yapmalı" önerisiyle gösterilir.
- Anlık güç, net enerji (Wh) ve oturum boyunca tepe değerler hesaplanır.
- Çok serili canlı grafik, CSV kaydı ve kaydedilen CSV'yi açan kayıt görüntüleyici.
- **Sürüş modu:** tezgâh başında uzaktan okunabilen tam ekran gösterge.

**Güvenlik**
- Sürücüden okumadan yazma yapılmaz (sürücünün kendi kalibrasyon baytları korunur).
- Kullanıcının değiştirmediği alanların baytları aynen korunur.
- Uygulama açıldığında tüm değerler 0, seçim kutuları "Seçilmedi" olarak başlar; sürücüden
  okunmadan gerçek değer gösterilmez.

## Kurulum (Linux)

Python 3 ile çalışır (3.11 ve 3.13 sürümleriyle test edildi).

```bash
git clone https://github.com/Musabbarel/votol-studio.git
cd votol-studio
python3 -m pip install -r requirements.txt
./run.sh
```

Dağıtımınız `pip` kurulumuna izin vermiyorsa (externally-managed-environment hatası) sanal
ortam kullanın:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

Seri porta erişim için kullanıcınız `dialout` grubunda olmalı (komuttan sonra oturumu
kapatıp açın):

```bash
sudo usermod -aG dialout $USER
```

Masaüstüne ve uygulama menüsüne simge eklemek için bir kez çalıştırın:

```bash
./kisayol_kur.sh
```

Windows ve macOS'ta `python main.py` ile çalıştırılabilir; ancak bu platformlarda test
edilmemiştir.

## Kullanım

1. Portu ve baud hızını seçin: CAN'sız kablo **9600**, CAN'lı kablo **115200**.
2. **Bağlan**'a basın; parametreler otomatik okunur.
3. Ayarları değiştirin, **Sürücüye yaz** ile onaylayın.
4. Değişikliklerin etkin olması için kontağı kapatıp açın.

Donanım olmadan denemek için port listesinden **Sanal Sürücü**'yü seçin ya da
`./run.sh --simulator` ile başlatın.

Kısayollar: `Ctrl+R` oku, `Ctrl+Shift+W` yaz, `Ctrl+O` `.ini` aç, `Ctrl+S` `.ini` kaydet,
`Ctrl+F` ayar ara.

Yedekler ve profiller `~/.local/share/VotolStudio/` altında saklanır.

## Lisans

GNU General Public License v3.0. Ayrıntılar için [LICENSE](LICENSE) dosyasına bakın.
