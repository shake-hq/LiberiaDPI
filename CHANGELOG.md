# Değişiklik günlüğü / Changelog

## 1.2.1
- Varsayılan dil artık **İngilizce** (ilk açılışta); Türkçe dahil 11 dil Ayarlar'dan seçilebilir. Önceden Türkçe seçmiş kullanıcıların ayarı korunur
- Eksik çeviriler tamamlandı (renk paleti ve arka plan adları, teşhis mesajları, uygulama bulunamadı uyarısı)

## 1.2.0
- Uygulamada sürüm numarası (Ayarlar'ın altında) ve GitHub Releases'a bakan güncelleme bildirimi (kendiliğinden indirmez; `GITHUB_REPO` ayarlanınca açılır)
- Önsürümler: `v1.2.0-beta1` gibi etiketler Releases'ta otomatik "Pre-release" işaretlenir
- README'ye Windows uyarıları ve SHA256 doğrulama bölümü, `RELEASING.md` yayın rehberi
- `FUNDING.yml` içindeki örnek hesap kapatıldı

## 1.1.0
- Ayarlar'a renk paleti seçenekleri: Aurora (varsayılan), Mor Gece, Yeşil Orman, Gün Batımı, Mono
- Ayarlar'da veri klasörünü açma, hata kaydını temizleme ve arayüz önbelleğini temizleme düğmeleri
- `kur.bat` artık derleme sonrası `%TEMP%\liberia_build` kalıntısını kendisi siliyor (birkaç GB'a kadar yer kaplıyordu)
- Sistem tepsisi: sol tık pencereyi açar/gizler; sağ tıkta özel menü her seferinde açılır
- Arka plan animasyonu hafifletildi; pencere gizliyken durur
- Bağış sayfası: sürekli kırmızı animasyon
- Ayarlar'a arka plan seçeneği: Basic (varsayılan), Akıcı, Düz
- GitHub: otomatik derleme (Actions), gizlilik ve güvenlik belgeleri

## 1.0.0
- İlk sürüm
