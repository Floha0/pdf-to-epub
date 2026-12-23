"use strict";

(function () {
const EN = {
"Dil": "Language",
"Tema": "Theme",
"Açık tema": "Light theme",
"Koyu tema": "Dark theme",
"Taranmış kitap PDF'lerini EPUB'a dönüştürür.": "Converts scanned book PDFs to EPUB.",
"API anahtarı kayıtlı": "API key saved",
"Değiştir": "Change",
"Anahtar bu bilgisayarın sistem anahtarlığında saklanır, sayfada bir daha gösterilmez.": "The key is stored in this computer's system keyring and is never shown on the page again.",
"API anahtarı": "API key",
"Kaydet": "Save",
"Sil": "Delete",
"1. PDF seç": "1. Select PDF",
"PDF seç": "Select PDF",
"PDF dosyasını buraya bırakın": "Drop the PDF file here",
"veya bilgisayarınızdan seçin": "or choose from your computer",
"Dosya seç": "Choose file",
"Yükleme ilerlemesi": "Upload progress",
"Önceki kitaplar": "Previous books",
"Henüz kitap yok.": "No books yet.",
"Aç": "Open",
"2. Ayarlar": "2. Settings",
"Mod": "Mode",
"GLM-OCR + Ember": "GLM-OCR + Ember",
"önerilen": "recommended",
"Sayfa görüntüleri Meta'ya gönderilir.": "Page images are sent to Meta.",
"Yalnız Ember": "Ember only",
"Yalnız GLM-OCR": "GLM-OCR only",
"Hiçbir sayfa bilgisayardan çıkmaz, Türkçede daha çok hata yapar": "No page leaves the computer; makes more mistakes in Turkish",
"Türkçe": "Turkish",
"İngilizce": "English",
"Başlık": "Title",
"Yazar": "Author",
"EPUB dosya adı": "EPUB file name",
"Gelişmiş": "Advanced",
"Sayfalar": "Pages",
"boş = hepsi": "empty = all",
"Harcama sınırı ($)": "Spending limit ($)",
"Sınır yok": "No limit",
"Tahminin 3 katı önerilir. Sınıra ulaşılırsa iş durur, biten sayfalar kalır. Durdurup devam ettiğiniz işte önceki harcama da sayılır. Boş bırakırsanız sınır olmaz.": "Three times the estimate is suggested. At the limit the job stops and finished pages are kept. If you stop and resume a job, what it has cost before counts too. Leave empty for no limit.",
"Tahmin": "Estimate",
"Tahmini maliyet": "Estimated cost",
"Süre": "Duration",
"Input token": "Input tokens",
"Output token": "Output tokens",
"Cache okuma token": "Cache read tokens",
"API anahtarı kaydet": "Save API key",
"Dönüştür": "Convert",
"3. İlerleme": "3. Progress",
"Dönüştürme ilerlemesi": "Conversion progress",
"Durum:": "Status:",
"Geçen süre": "Elapsed time",
"Tahmini kalan süre": "Estimated remaining time",
"Maliyet": "Cost",
"Başlamadan önceki tahmin: {cost}": "Estimate before the start: {cost}",
"Bu gidişle toplam: {cost}": "Total at this rate: {cost}",
"Bu gidişle toplam: sayfaların 1/10'u bitince görünür": "Total at this rate: shown once 1/10 of the pages are done",
"Bu gidişle iş bitmeden sınıra ulaşılır.": "At this rate the limit is reached before the job is done.",
"sınır {cost}": "limit {cost}",
"sınır yok": "no limit",
"Sınıra yaklaşıldı.": "Close to the limit.",
"Tahmin aşıldı.": "Above the estimate.",
"Tahmin hazır olmadan başlanamaz; birazdan yeniden deneyin veya bir harcama sınırı yazın.": "The estimate is not ready yet; try again in a moment or enter a spending limit.",
"Biten sayfalar kayıtlı, yalnızca kalanlar işlenir.": "Finished pages are saved; only the remaining ones are processed.",
"Devam et": "Resume",
"Devam et (yeni sınır {cost})": "Resume (new limit {cost})",
"Durdur": "Stop",
"4. Sonuç": "4. Result",
"EPUB'ı indir": "Download EPUB",
"Yeni çalıştırma tamamlanmadı; önceki sonuç gösteriliyor.": "The new run did not finish; the previous result is shown.",
"Sayfa sayısı": "Page count",
"Baştan okunan": "Read again in full",
"Kontrol edilen kelime": "Words checked",
"Şüpheli sayfalar": "Doubtful pages",
"Dönüştürme maliyeti": "Conversion cost",
"Kitap toplamı (denetim dahil)": "Book total (including review)",
"Denetle": "Review",
"Raporu aç": "Open report",
"5. Denetim": "5. Review",
"Yeniden denetle": "Review again",
"Denetleyen": "Reviewer",
"Ember": "Ember",
"Başka yapay zeka (yakında)": "Another AI (soon)",
"Kapsam": "Scope",
"Bütün sayfalar": "All pages",
"Rastgele 20 sayfa": "Random 20 pages",
"Rastgele 10 sayfa": "Random 10 pages",
"Bu kitap yerel modda oluşturuldu. Denetim, sayfa görüntülerini Meta'ya gönderir.": "This book was created in local mode. Review sends page images to Meta.",
"Sayfaların Meta'ya gönderilmesini onaylıyorum": "I confirm that the pages will be sent to Meta",
"Denetimi başlat": "Start review",
"Denetim için API anahtarı gerekli. Önce anahtarınızı kaydedin.": "An API key is required for review. Save your key first.",
"Bu seçenek yakında kullanılabilecek. Şimdilik istemi kopyalayıp başka bir yapay zekaya verebilirsiniz.": "This option will be available soon. For now, copy the prompt and give it to another AI.",
"Komut istemi": "Prompt",
"Kopyala": "Copy",
"Denetim ilerlemesi": "Review progress",
"Denetim sonucu": "Review result",
"Denetlenen sayfa": "Pages reviewed",
"Hatasız sayfa": "Error-free pages",
"Başarı oranı (sayfa)": "Success rate (pages)",
"Kelime doğruluğu": "Word accuracy",
"Olası hata": "Possible errors",
"Denetlenemeyen sayfalar:": "Pages that could not be reviewed:",
"Düzeltme listesi": "Corrections",
"Düzeltmek ve EPUB'ı güncellemek masrafsızdır; Ember'a yeni istek gitmez.": "Fixing and updating the EPUB costs nothing; no new request goes to Ember.",
"Görüntüde ne basılı olduğuna bakın. Ember'ın bulgularının yaklaşık yarısı yanlış olabilir.": "Look at what is printed in the image. About half of Ember's findings may be wrong.",
"Klavye: karttayken D düzeltir, G geçer; metin kutusunda Enter düzeltir.": "Keyboard: while on a card, D fixes and G skips; in a text box, Enter fixes.",
"EPUB'daki kelime sözlükte var, Ember'ın önerdiği yok. Bakmadan geçebilirsiniz.": "The word in the EPUB is in the dictionary, Ember's suggestion is not. You can skip it without looking.",
"Tablo olarak göster": "Show as table",
"Denetim bulguları": "Review findings",
"PDF sayfası": "PDF page",
"EPUB'daki": "In the EPUB",
"Ember'ın önerisi": "Ember's suggestion",
"Tür": "Type",
"Denetleyen de bir yapay zeka; bulguları sayfa görüntüsüyle karşılaştırın.": "The reviewer is also an AI; compare the findings with the page image.",
"Bu sayfa için JavaScript gerekli.": "This page needs JavaScript.",
"{n} sn": "{n} s",
"{m} dk {s} sn": "{m} min {s} s",
"{h} sa {m} dk": "{h} h {m} min",
"{m} dk": "{m} min",
"çalışıyor": "running",
"durduruluyor": "stopping",
"durduruldu": "stopped",
"hata": "error",
"bitti": "finished",
"Sunucuya ulaşılamıyor": "Cannot reach the server",
"İstek başarısız oldu.": "The request failed.",
"İsimsiz kitap": "Untitled book",
"API anahtarı kayıtlı değil": "API key not saved",
"Ollama hazır": "Ollama ready",
"Ollama hazır değil": "Ollama not ready",
"Henüz dosya seçilmedi": "No file selected yet",
"{name} · {pages} sayfa": "{name} · {pages} pages",
"{mode} · {lang}": "{mode} · {lang}",
"Henüz başlamadı": "Not started yet",
"Bitti · {pages} sayfa · {duration} · {cost}": "Finished · {pages} pages · {duration} · {cost}",
"Başarısız · {done} / {total} sayfa": "Failed · {done} / {total} pages",
"Durduruldu · {done} / {total} sayfa": "Stopped · {done} / {total} pages",
"Çalışıyor · {done} / {total} sayfa": "Running · {done} / {total} pages",
"EPUB hazır": "EPUB ready",
"Henüz hazır değil": "Not ready yet",
"Henüz denetlenmedi": "Not reviewed yet",
"{clean} / {checked} sayfa hatasız · {errors} olası hata": "{clean} / {checked} pages error-free · {errors} possible errors",
"Başarısız": "Failed",
"Durduruldu": "Stopped",
"{n} düzeltme metinde bulunamadığı için işlenmedi: sayfa {pages}": "Not applied because the text was not found: {n} (pages: {pages})",
"EPUB güncellendi": "EPUB updated",
"Kararlar EPUB'a işlenmedi": "Your decisions are not in the EPUB yet",
"EPUB'ı güncelle": "Update EPUB",
"Güncelleniyor…": "Updating…",
"Başka yapay zeka": "Another AI",
"Rastgele {n} sayfa": "Random {n} pages",
"{reviewer} · {scope}": "{reviewer} · {scope}",
"Hesaplanıyor…": "Calculating…",
"{pages} sayfa": "{pages} pages",
"{pages} sayfa seçili (kitap {book} sayfa)": "{pages} pages selected (book {book} pages)",
"Ek masraf yok: {pages} sayfanın tamamı bu modda daha önce işlendi.": "No extra cost: all {pages} pages were already processed in this mode.",
"İlk kez işlenseydi: Ücretsiz, yaklaşık {duration}.": "If processed for the first time: Free, about {duration}.",
"İlk kez işlenseydi: {low} – {high}, yaklaşık {duration}.": "If processed for the first time: {low} – {high}, about {duration}.",
"Ücretsiz": "Free",
"{cached} / {pages} sayfa daha önce işlendi, onlar için ödeme yok.": "{cached} / {pages} pages were already processed; there is no charge for them.",
"Bu mod için API anahtarı gerekli. Önce anahtarınızı kaydedin.": "An API key is required for this mode. Save your key first.",
"GLM-OCR için Ollama hazır değil.": "Ollama is not ready for GLM-OCR.",
"{done} / {total} sayfa": "{done} / {total} pages",
"Yok": "None",
"ek masraf yok": "no extra cost",
"kelime": "word",
"eksik": "missing",
"fazla": "extra",
"diğer": "other",
"nokta/şapka": "dot/circumflex",
"düzeltildi": "fixed",
"geçildi": "skipped",
"Sayfa {page}: {wrong} → {correct} · {state}": "Page {page}: {wrong} → {correct} · {state}",
"Geri al": "Undo",
"Sayfa {page}": "Page {page}",
"Sayfa {page}'den kesit": "Crop from page {page}",
"EPUB'da:": "In the EPUB:",
"Ember'ın önerisi (değiştirebilirsiniz):": "Ember's suggestion (you can edit it):",
"Bu sayfada {n} yerde geçiyor, hepsi değişir": "It occurs in {n} places on this page; all of them will change",
"Metinde tek parça bulunamadı": "Not found as a single piece in the text",
"Düzelt": "Fix",
"Geç": "Skip",
"Öneri kutusu boş olamaz.": "The suggestion box cannot be empty.",
"{looked} / {total} bakıldı": "{looked} / {total} looked at",
"{n} nokta/şapka farkı daha bulundu; bunlar oranlara katılmaz, listenin sonundadır.": "{n} more dot/circumflex differences were found; these do not count into the rates and are at the end of the list.",
"Muhtemelen yanlış öneriler ({n})": "Probably wrong suggestions ({n})",
"Nokta ve şapka farkları ({n})": "Dot and circumflex differences ({n})",
"Dönüştürme başarısız oldu.": "Conversion failed.",
"Denetim başarısız oldu.": "Review failed.",
"Lütfen bir PDF dosyası seçin.": "Please select a PDF file.",
"Yükleme başarısız oldu.": "Upload failed.",
"Yükleme durduruldu.": "Upload stopped.",
"{name} yüklendi. Ayarlarını yapmak için “Aç” düğmesine basın.": "{name} is uploaded. Press “Open” to set it up.",
"Yeni harcama sınırı belli değil; birazdan yeniden deneyin veya bir harcama sınırı yazın.": "The new spending limit is not known; try again shortly or type a limit.",
"API anahtarı girin.": "Enter the API key.",
"API anahtarı kaydedildi.": "API key saved.",
"API anahtarı silindi.": "API key deleted.",
"Harcama sınırını kontrol edin.": "Check the spending limit.",
"Devam etmek için onay kutusunu işaretleyin.": "Tick the confirmation box to continue.",
"Komut istemi kopyalandı.": "Prompt copied.",
"Komut istemi kopyalanamadı.": "The prompt could not be copied.",
"Yükleniyor…": "Loading…",
"Rapor alınamadı.": "The report could not be fetched.",
"Çalışan iş: {title} · {done} / {total}": "Running job: {title} · {done} / {total}",
"Bul ve değiştir": "Find and replace",
"Kod ile yapılır, masrafsızdır; Ember'a istek gitmez. EPUB, siz \"EPUB'ı güncelle\" deyince değişir.": "This is done by code, at no cost; no request goes to Ember. The EPUB changes only when you press \"Update EPUB\".",
"İsim ekleri": "Name suffixes",
"Aynı ismin aynı eki farklı yazılmış. Fotoğrafta basılı olana bakıp doğrusunu seçin; çok geçen yazım seçili gelir.": "The same suffix of the same name is spelled in different ways. Look at the picture of the printed page and choose the right one; the more frequent spelling is preselected.",
"Farklı yazılmış isim eki bulunamadı.": "No differently written name suffixes found.",
"Yerleri göster": "Show places",
"Doğru yazım hangisi?": "Which spelling is right?",
"{n} yeri “{text}” yap": "Change {n} places to “{text}”",
"Metin bul": "Find text",
"Bul": "Find",
"Yeni metin": "New text",
"Büyük/küçük harfe duyarlıdır ve yalnızca tam kelimeleri bulur.": "Case-sensitive and finds whole words only.",
"Ara": "Search",
"Hepsini değiştir": "Replace all",
"Hepsini değiştir ({n} yer)": "Replace all ({n} places)",
"{n} yerde bulundu": "Found in {n} places",
"Kitapta bulunamadı.": "Not found in the book.",
"Yapılan değiştirmeler": "Changes made",
"{n} yer": "{n} places",
"{n} öneri": "{n} suggestions",
"{n} değiştirme etkin": "{n} replacements active"
};

function readStored(key) {
  try {
    return window.localStorage.getItem(key);
  } catch (err) {
    return null;
  }
}

function storeValue(key, value) {
  try {
    window.localStorage.setItem(key, value);
  } catch (err) {
    return;
  }
}

const storedLang = readStored("pdf2epub-lang");
let currentLang = storedLang === "en" ? "en" : "tr";
const storedTheme = readStored("pdf2epub-theme");
let themeChosen = storedTheme === "light" || storedTheme === "dark";
let currentTheme = themeChosen ? storedTheme : (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

function collapse(text) {
  return String(text).replace(/\s+/g, " ").trim();
}

function t(text, params) {
  let result = String(text);
  if (currentLang === "en" && Object.prototype.hasOwnProperty.call(EN, result)) {
    result = EN[result];
  }
  if (params) {
    result = result.replace(/\{(\w+)\}/g, function (match, name) {
      return params[name] !== undefined ? String(params[name]) : match;
    });
  }
  return result;
}

function getLang() {
  return currentLang;
}

function updatePressed() {
  document.querySelectorAll("[data-lang-value]").forEach(function (button) {
    button.setAttribute("aria-pressed", button.getAttribute("data-lang-value") === currentLang ? "true" : "false");
  });
  document.querySelectorAll("[data-theme-value]").forEach(function (button) {
    button.setAttribute("aria-pressed", button.getAttribute("data-theme-value") === currentTheme ? "true" : "false");
  });
}

function applyTheme(theme) {
  currentTheme = theme;
  document.documentElement.dataset.theme = theme;
  updatePressed();
}

function setTheme(theme) {
  if (theme !== "light" && theme !== "dark") {
    return;
  }
  themeChosen = true;
  storeValue("pdf2epub-theme", theme);
  applyTheme(theme);
}

const pageTexts = new WeakMap();
const pageAttrs = new WeakMap();

function translatePage(root) {
  const base = root || document;
  if (!base.querySelectorAll) {
    return;
  }
  base.querySelectorAll("[data-i18n]").forEach(function (el) {
    if (!pageTexts.has(el)) {
      pageTexts.set(el, collapse(el.textContent));
    }
    el.textContent = t(pageTexts.get(el));
  });
  base.querySelectorAll("[data-i18n-attr]").forEach(function (el) {
    let originals = pageAttrs.get(el);
    if (!originals) {
      originals = {};
      pageAttrs.set(el, originals);
    }
    String(el.getAttribute("data-i18n-attr")).split(/\s+/).forEach(function (name) {
      if (!name) {
        return;
      }
      if (!(name in originals)) {
        originals[name] = el.getAttribute(name) || "";
      }
      el.setAttribute(name, t(originals[name]));
    });
  });
}

function setLang(lang) {
  if (lang !== "tr" && lang !== "en") {
    return;
  }
  currentLang = lang;
  storeValue("pdf2epub-lang", lang);
  document.documentElement.lang = lang;
  document.documentElement.dataset.lang = lang;
  updatePressed();
  translatePage(document);
  document.dispatchEvent(new CustomEvent("i18n:change", { detail: { lang: lang } }));
}

document.documentElement.dataset.theme = currentTheme;
document.documentElement.dataset.lang = currentLang;
document.documentElement.lang = currentLang;

if (window.matchMedia) {
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  const onMedia = function (event) {
    if (!themeChosen) {
      applyTheme(event.matches ? "dark" : "light");
    }
  };
  if (media.addEventListener) {
    media.addEventListener("change", onMedia);
  } else if (media.addListener) {
    media.addListener(onMedia);
  }
}

document.addEventListener("DOMContentLoaded", updatePressed);

window.t = t;
window.getLang = getLang;
window.setLang = setLang;
window.setTheme = setTheme;
window.translatePage = translatePage;
window.EN = EN;
})();
