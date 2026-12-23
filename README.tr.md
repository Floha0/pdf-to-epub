# pdf2epub

[English](README.md) | **Türkçe**

Taranmış Türkçe ve İngilizce kitap PDF'lerini EPUB'a çevirir. Tek komutla, başında kimse olmadan çalışır.

1. Her sayfayı iki model birbirinden habersiz okur: yerelde GLM-OCR, API ile Muse Ember 1.1.
2. İki okuma ve sözlük yazılımla karşılaştırılır. Kararsız kalınan kelimeler görüntüyle Ember'a sorulur; sayfa yalnızca büyük bir sorun varsa baştan okunur.
3. Kapak ve resim sayfaları görüntü olarak eklenir; boş ve içindekiler sayfaları atlanır. Basılı sayfa numaralarından eksik veya çift tarama bulunur.
4. Paragraflar, bölümler ve içindekiler yapay zekasız birleştirilir.

Çözülemeyen sayfa işi durdurmaz; en iyi metin kullanılır ve sayfa rapora yazılır.

## Başlamadan önce

- Varsayılan modda (`both`) işlenen her sayfanın bir görüntüsü Meta'ya gönderilir. Ember ile kitap denetlenirken sayfaları yine gider; bu, `local` modda hazırlanan kitap için de geçerlidir. Yalnızca denetimsiz `local` modu her şeyi bilgisayarda tutar.
- Ember ücretlidir. Fiyatlar `src/pdf2epub/config.py` içinde yazılıdır. Gösterilen maliyetler tahmindir; asıl belirleyici olan Meta'nın faturasıdır.
- Yalnızca kopyalayıp üçüncü bir tarafa gönderebileceğiniz kitapları çevirin.
- Komut satırı ve diskteki raporlar Türkçedir. Web sayfasında İngilizce dil seçeneği vardır.

## Kurulum

Depoyu klonlayın ve klasöre girin:

```sh
git clone https://github.com/Floha0/pdf-to-epub.git && cd pdf-to-epub
```

Python 3.12 veya daha yeni bir sürüm ve şu paketler gerekir:

- Arch/CachyOS: `sudo pacman -S poppler hunspell hunspell-en_us libsecret ollama` (NVIDIA kartta `ollama` yerine `ollama-cuda`)
- Debian/Ubuntu: `sudo apt install poppler-utils hunspell hunspell-en-us libsecret-tools python3-venv`, Ollama için https://ollama.com/download

Yalnızca Arch/CachyOS üzerinde denendi.

Model indirmeden önce Ollama'nın çalışıyor olması gerekir (`sudo systemctl start ollama`). `--mode ember` için Ollama gerekmez.

Kullanıcılar için:

```sh
python3 -m venv .venv && .venv/bin/pip install .
ollama pull glm-ocr
```

Geliştiriciler için:

```sh
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
ollama pull glm-ocr
git config core.hooksPath .githooks   # anahtar ya da kitap dosyası içeren commit'leri engeller
```

Türkçe sözlük (LibreOffice). Alt kabuk, terminalin proje klasöründe kalmasını sağlar:

```sh
mkdir -p ~/.local/share/hunspell && ( cd ~/.local/share/hunspell && \
  curl -fLO https://raw.githubusercontent.com/LibreOffice/dictionaries/master/tr_TR/tr_TR.aff && \
  curl -fLO https://raw.githubusercontent.com/LibreOffice/dictionaries/master/tr_TR/tr_TR.dic )
```

## API anahtarı

Meta'nın Model API'sinin (api.meta.ai) anahtarı `both` ve `ember` modları için gerekir. Üç yoldan biriyle verilebilir:

- Sistem anahtarlığında. Bunun için çalışan bir anahtarlık servisi gerekir (GNOME Keyring ya da KWallet). Bu komut anahtarı ekranda göstermeden sorar:

  ```sh
  secret-tool store --label="pdf2epub ember" service pdf2epub account ember
  ```

- Web sayfasında (aşağıya bakın).
- Anahtarlık yoksa `PDF2EPUB_EMBER_KEY` ortam değişkeninde.

## Web arayüzü

```sh
.venv/bin/pdf2epub-web
```

Sayfa tarayıcıda erişim anahtarı içeren bir bağlantıyla açılır; aynı bağlantı terminalde de yazar. Tarayıcı anahtarı hatırlar, ilk seferden sonra `http://127.0.0.1:8765` yeter. Başka bir tarayıcıda yine bu bağlantı gerekir. Bağlantıyı paylaşmayın.

Sayfaya yalnızca bu bilgisayardan erişilir. Dil (Türkçe/İngilizce) ve tema (açık/koyu) değiştirilebilir. PDF seçme, ayarlar, maliyet ve süre tahmini, harcama sınırı (değiştirmezseniz tahminin 3 katı), canlı ilerleme ve maliyet, EPUB indirme ve Ember ile denetim buradadır. "Bul ve değiştir" bir kelimeyi bütün kitapta değiştirir ve farklı yazılmış isim eklerini listeler; yapay zeka kullanmaz, masrafsızdır. Yüklenen PDF'ler `books/pdf/`, EPUB'lar `books/epub/` içinde durur. Kapatmak için terminalde Ctrl+C.

## Kullanım

```sh
.venv/bin/pdf2epub kitap.pdf --lang tr --title "Kitap" --author "Yazar"
```

`kitap.pdf`, `books/pdf/` içinde aranır (tam yol da verilebilir); sonuç `books/epub/kitap.epub` olur.

| `--mode` | Okuyan | Sayfalar Meta'ya gider mi |
|---|---|---|
| `both` (varsayılan) | GLM-OCR + Ember | evet |
| `ember` | yalnız Ember | evet |
| `local` | yalnız GLM-OCR (Türkçede belirgin hata yapar) | hayır |

`--pages 1-10` deneme için, `--max-cost 0.50` harcama sınırı içindir. Süren istekler de hesaba katıldığı için program sınırın biraz altında durabilir.
Yarıda kalan iş aynı komutla kaldığı yerden sürer. Sayfalar, rapor ve token/maliyet dökümü `work/` altındadır.

## Testler

```sh
.venv/bin/python -m pytest
```

## Lisans

MIT. Ayrıntı için [LICENSE](LICENSE).
