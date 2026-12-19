<p align="center"><img src="app/symbol.png" width="120" alt="LiberiaDPI"></p>
<h1 align="center">LiberiaDPI</h1>
<p align="center"><b>Freedom, Connected.</b> — Internet without boundaries</p>

**🇹🇷 Türkçe** · [🇬🇧 English below](#english)

## Nedir?
LiberiaDPI, internet sağlayıcıların bazı sitelere uyguladığı **DPI tabanlı erişim engellerini** aşmaya yardımcı olan, Windows için ücretsiz ve açık kaynaklı bir uygulamadır. Tek tuşla çalışır, VPN gibi trafiğini başka bir ülkeye taşımaz, bu yüzden hızını belirgin şekilde düşürmez.

## Özellikler
- Tek tuşla başlatma, sistem tepsisinde çalışma, otomatik başlatma
- Şifreli DNS: DoH, DoT ve özel DNS
- Yerel HTTP ve SOCKS5 proxy
- Akıllı tarama (engelin türünü bulur ve profil önerir), sağlık testi, sade Türkçe hata teşhisi
- Profiller: kaydet, içe/dışa aktar, Wi-Fi ağına göre otomatik profil
- Reklam ve izleyici engelleme, uygulama bazlı başlatma (Discord, tarayıcılar)
- Canlı hız ve gecikme grafiği, canlı log
- Arka plan seçeneği (Basic, Akıcı, Düz): Ayarlar sayfasından değişir
- 11 dil (varsayılan English, Ayarlar'dan değiştirilir): Türkçe, English, 中文, हिन्दी, Español, Français, العربية, বাংলা, Português, Русский, اردو

## Disk alanı (derleme kalıntıları)
`kur.bat` ile kendi derlediğinde Python 3.13 ve PyInstaller `%TEMP%\liberia_build` klasörüne birkaç GB'lık geçici dosya bırakabiliyordu; bu sürüm artık derleme bitince o klasörü kendisi siliyor. Daha önceki bir sürümle derlediysen (ya da başka bir Windows hesabında çalıştırdıysan), `%TEMP%` adresine (Çalıştır'a yaz) gidip `liberia_build` klasörünü elle silebilirsin; uygulamanın kendisine dokunmaz.

## Kurulum
**Hazır sürüm:** [Releases](../../releases) sayfasından `LiberiaDPI.exe` dosyasını indir ve çalıştır (yönetici izni ister).

**Kendin derle:** Bu klasörü indir, `kur.bat` dosyasına çift tıkla. Python 3.13'ü kendisi kurar, uygulamayı `Belgeler\LiberiaDPI` klasörüne derler ve Başlat menüsüne ekler.

## Nasıl çalışır?
Bilgisayarında yalnızca kendi cihazına (127.0.0.1) dinleyen bir proxy açar. Site adının bulunduğu ilk bağlantı mesajını parçalar, gerekirse sahte paketlerle engelleme sistemini şaşırtır (WinDivert tabanlı paket sürücüsü). Hiçbir veri toplamaz ve hiçbir yere göndermez; DNS sorguları yalnızca seçtiğin DNS sağlayıcısına gider. Hesap gerekmez.

## ⚠️ Uyarılar
- Bu araç **kendi bağlantını** yönetmek içindir. Kullanımın hukuki sorumluluğu sana aittir; bulunduğun yerin yasalarına uy.
- Paket sürücüsü, bazı **oyun hile koruma yazılımlarıyla** (FACEIT, Vanguard vb.) çakışabilir. Oyundan önce uygulamayı kapat.
- Her engel her yöntemle aşılamayabilir. Garanti verilmez.
- Yazılım "olduğu gibi" sunulur (MIT lisansı).

## Windows uyarıları ve dosyayı doğrulama
- Uygulama **imzasız** olduğu için Windows "bilinmeyen yayıncı" (SmartScreen) uyarısı gösterebilir. **Ek bilgi → Yine de çalıştır** ile devam edilir.
- Paket sürücüsü kullandığı için bazı antivirüsler **yanlış alarm** verebilir. Şüphen varsa dosyayı virustotal.com'a yükle ve kaynak kodu kendin derle (`kur.bat`).
- İndirdiğin dosyanın bozulmadığını doğrulamak için PowerShell'de `Get-FileHash LiberiaDPI.exe -Algorithm SHA256` çalıştır ve çıkan değeri Releases'taki `LiberiaDPI.exe.sha256` dosyasıyla karşılaştır.

## ❤ Bağış
LiberiaDPI tamamen ücretsizdir. Beğendiysen geliştirilmesine destek olabilirsin: uygulamadaki **Bağış** sayfasına bak ya da bu sayfanın üstündeki **Sponsor** düğmesini kullan. Bağış bağlantılarını `app/donate.json` dosyasına yazarak kendi sürümünde gösterebilirsin.

## Katkı
Hata bildirimi ve çeviri düzeltmeleri çok değerli. Ayrıntılar: [CONTRIBUTING.md](CONTRIBUTING.md). Güvenlik açığı için: [SECURITY.md](SECURITY.md). Çeviriler `app/liberia_dpi.pyw` içindeki `RAW` tablosunda.

## Teşekkür
[pydivert / WinDivert](https://github.com/ffalcinelli/pydivert), [pywebview](https://github.com/r0x0r/pywebview), [pystray](https://github.com/moses-palmer/pystray), [Pillow](https://python-pillow.org), [psutil](https://github.com/giampaolo/psutil). Lisans bildirimleri: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

## English
LiberiaDPI is a free, open-source Windows app that helps you get around **DPI-based website blocking** by your ISP. One click to start. It does not route your traffic through another country like a VPN, so speed stays close to normal.

**Features:** one-click start, tray mode, autostart, encrypted DNS (DoH/DoT/custom), local HTTP and SOCKS5 proxy, smart scan and health test, plain-language diagnosis, profiles (save, import/export, per-Wi-Fi), ad and tracker blocking, per-app launch, live speed graph and log, 11 languages.

**Install:** download `LiberiaDPI.exe` from [Releases](../../releases), or run `kur.bat` to build it yourself (it installs Python 3.13 automatically).

**Privacy:** no account, no telemetry, nothing is sent anywhere. DNS queries go only to the provider you choose.

**Warnings:** you are responsible for complying with your local laws. The packet driver may conflict with some game anti-cheat software, so close the app before playing. No guarantee that every block can be bypassed. Provided "as is" under the MIT license.

**Windows warnings:** the exe is unsigned, so SmartScreen may warn you (More info → Run anyway) and some antivirus tools may raise false alarms. Verify the download with `Get-FileHash LiberiaDPI.exe -Algorithm SHA256` against the `.sha256` file in Releases, or build it yourself with `kur.bat`.

**Donate:** the project is free. If you like it, see the **Donate** page in the app or the Sponsor button on this repository.
