# Website Auditor | Uygulamalı başlangıç rehberi

İlayda, bu proje senin SEO tecrübenle Python geliştirme hedefini birleştiren genel amaçlı bir örnektir. İlk kod ve testler yapay zekâ desteğiyle hazırlandı. Kodun mantığını kendi başına anlatabilecek ve bir özellik ekleyebilecek noktaya geldikten sonra portföyünde paylaşman en güçlü yaklaşım olur.

## 1. Gerçekten çalıştır

ZIP'i çıkar, VS Code'da `website-auditor` klasörünü aç. Terminalden:

```powershell
py -3 --version
py -3 -m website_auditor --fixture-dir fixtures/demo --output my-demo-output
py -3 -m unittest discover -s tests -v
```

`python` veya `python3` çalışıyorsa `py -3` yerine onu kullan. İlave paket gerekmez. `my-demo-output/audit.html` dosyasını çift tıklayarak tarayıcıda açabilirsin. **Bu demo çevrimdışıdır.** Kurgusal Atlas Demo Studio sayfasında 12 bulgu verir; gerçek bir firmaya ait sonuç değildir. `my-demo-output/audit.json` makine tarafından okunabilen sonuç, `audit.md` ise metin formatıdır.

Gerçekten denetlemeye yetkili olduğun herkese açık bir sayfada:

```powershell
py -3 -m website_auditor https://www.example.com/ --output my-audit
```

Bu komut sadece verilen sayfayı ve aynı sitedeki varsayılan robots/sitemap dosyalarını kontrol eder. Kullanıcı adı/şifre, özel ağ adresi, localhost, URL sorgu parametreleri kabul edilmez. Engellenen bir sayfaya yeniden tekrar istek atmaz. Yerel geliştirmede gerçek bir sunucuya bağlanmadan `--fixture-dir` kullan. Varsayılan olarak mevcut raporların üzerine yazılmaz; kendi oluşturduğun raporları bilinçli olarak değiştirmek için `--overwrite` ekle veya yeni çıktı klasörü seç. Çıktı için sana ait, sembolik bağlantısız, hardlink ve atomik dosya değiştirme destekleyen yerel bir klasör kullan. CLI inceleme işçisi DNS, TLS ve ayrıştırma dahil toplam 60 saniyede durdurulur (`--overall-timeout` ile 5–120 saniye). Süre aşımı sitenin hatalı olduğu anlamına gelmez. Raporlardan özel URL yolları ve sunucu başlıklarındaki özel parametreler varsayılan olarak gizlenir; `--include-url-paths` ile tam yolu içeren rapor yalnızca özel kullanıma uygundur. Paylaşmadan önce alan adını ve kalan bulguları da kontrol et.

## 2. Akışı anlamak

- `__main__.py`: Argümanları `argparse` ile alır. URL ile offline fixture'ın aynı anda kullanılmasını engeller; çıkış kodu üretir.
- `fetch.py`: `Response` dataclass'ı HTTP durumunu, MIME türünü, gövdeyi, zamanlamayı ve hata durumunu saklar. URL/DNS doğrular; yalnızca kontrol edilmiş genel IP adresine GET isteği yapar. Yerel örnek için hiçbir ağ bağlantısı kurmaz.
- `analysis.py`: `HTMLParser` açılan/kapanan etiketleri okur. H1–H6 sayaçları, görsel alt metinleri, meta etiketleri, bağlantı adayları; robots.txt satırları ve XML sitemap yapısını değerlendirir. Örneğin `if missing_alt:` gerçek HTML öğesi sayısından bir bulgu üretir. `if counts['h1'] != 1:` ise yalnızca bir inceleme önerisi oluşturur.
- `audit.py`: Üç yanıtın sonuçlarını tek bir sözlükte toplar. Bir test başarısız olduğunda ölçülmeyen şeyi uydurmaz; örnek/seçili canlı modunu kayda geçirir.
- `report.py`: Aynı sözlüğü JSON, Markdown ve HTML'e dönüştürür. Bu ayrım sayesinde yeni rapor formatı eklediğinde test kurallarını değiştirmek zorunda kalmazsın.
- `tests/`: Python standart kütüphanesindeki `unittest` ile offline ve mock testleri. Gerçek terminal komutu ayrı subprocess içinde de test edildi. İlk geliştirme sonunda Python 3.12.16 üzerinde 27 test geçti; GitHub CI durumu için deponun Actions bölümünü kontrol et. Canlı ağ yolu bağımsız entegrasyon testi yapılmadı.

## 3. İlk kendi geliştirme görevini yap

1. `fixtures/demo/index.html` dosyasını aç. Bir adet `<meta name="description" content="...">` ekle. Offline komutu yeni bir çıktı klasörüyle (veya kendi raporlarında `--overwrite` ekleyerek) tekrar çalıştır. Hangi bulgu değişti?
2. Bir görsele eksik `alt` ekle, dekoratif görseli olduğu gibi bırak. JSON içindeki `metrics.page` değerlerini karşılaştır.
3. `analysis.py` dosyasındaki `SAMPLE_MARKERS` listesine `test content` gibi yeni bir örnek ifade ekle. Fixture'a aynı ifadeyi yerleştir ve yeni bulgunun kanıtına bak.
4. Bir test yaz: `test_analysis.py` içinde HTML örneğine canonical ekle. `CANONICAL_MISSING` bulgusunun olmadığını doğrula. Testleri yeniden çalıştır.

Yapacağın değişiklikler gerçek portföy katkın olur; kodu körü körüne sahiplenmek yerine neyi değiştirdiğini ve nedenini öğrenebilirsin.

## 4. Mülakatta açıklayabileceğin noktalar

**Neden bir URL listesi üzerinde dolaşmıyor?** İzinsiz site taramasını önlemek ve kapsamı açık tutmak için yalnızca ana sayfa, robots ve sitemap varsayılan adreslerini inceliyor; linkleri takip etmiyor.

**H1 sayısı çoksa SEO hatası mı?** Hayır. Kaynakta kaç H1 olduğu bir gözlem, başlık düzeninin uygunluğu ise tasarım ve anlam üzerinden değerlendirilmesi gereken bir inceleme konusu.

**Erişilebilirlik testi yaptın mı?** Tam WCAG testi değil. `alt` ve başlık düzeni gibi statik göstergeleri inceliyor. Klavye, kontrast, ekran okuyucu ve dinamik DOM için ayrı çalışma gerekir.

**Yapay zekâdan nasıl yararlandın?** Başlangıç kodu ve testleri AI desteğiyle hazırlanmış bir öğrenme projesidir. Kendi yaptığın doğrulanabilir değişiklikleri, testlerini ve teknik kararlarını açıkça anlat.

**Bir sonraki sürümde ne eklenebilir?** Kapsama alınmış ve izinli iki sayfanın JSON sonuçlarını karşılaştırma, konfigüre edilebilir kurallar veya yalnızca yetkili siteler için tarayıcı temelli doğrulama.
