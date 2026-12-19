# Yayın rehberi

1. `app/liberia_dpi.pyw` içinde `VERSION` değerini yükselt, `GITHUB_REPO = "kullanici/LiberiaDPI"` olarak doldur.
2. `app/donate.json` dosyasını doldur (hazır değilse boş bırak, sayfa "henüz eklenmedi" der).
3. `CHANGELOG.md` dosyasına yeni sürümü yaz.
4. Temiz bir Windows'ta `kur.bat` ile kur ve aç: Discord, tepsi menüsü, kapatma ve açma çalışıyor mu bak.
5. GitHub'da **Actions → Build exe → Run workflow** ile derlemenin geçtiğini doğrula.
6. Etiket ver: `git tag v1.2.0-beta1 && git push --tags` (içinde `-` olan etiket otomatik Pre-release olur). Kararlıysa `v1.2.0`.
7. Releases sayfasındaki `LiberiaDPI.exe` dosyasını virustotal.com'a yükle, sonucu yayın notuna ekle.
8. `LiberiaDPI.exe.sha256` dosyasının yayında olduğunu kontrol et.

Not: `releases/latest` Pre-release'leri saymaz; güncelleme bildirimi sadece kararlı sürümler için çıkar.
