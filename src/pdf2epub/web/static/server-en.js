(() => {
  "use strict";
  const exact = new Map([
      ["İstek işlenemedi.", "The request could not be processed."],
      ["Geçersiz Host başlığı.", "Invalid Host header."],
      ["Sunucu yeniden başlatılmış; sayfayı yenileyin (F5).", "The server has been restarted; reload the page (F5)."],
      ["Geçersiz Origin başlığı.", "Invalid Origin header."],
      ["Başka bir siteden gelen istek kabul edilmez.", "Requests from another site are not accepted."],
      ["Bu tarayıcının erişim izni yok; sayfayı terminalde yazan bağlantıyla açın.", "This browser has no access; open the page with the link printed in the terminal."],
      ["İstek gövdesi gerekli.", "Request body is required."],
      ["İstek gövdesi boyutu geçersiz.", "Invalid request body size."],
      ["İstek gövdesi çok büyük.", "Request body is too large."],
      ["İstek gövdesi eksik.", "Request body is incomplete."],
      ["İstek gövdesi geçerli JSON değil.", "Request body is not valid JSON."],
      ["İstek gövdesi bir JSON nesnesi olmalı.", "Request body must be a JSON object."],
      ["Sayfa bulunamadı.", "Page not found."],
      ["Kitap bulunamadı.", "Book not found."],
      ["Dosya bulunamadı.", "File not found."],
      ["Beklenmeyen hata.", "Unexpected error."],
      ["Dosya adı gerekli.", "File name is required."],
      ["İçerik uzunluğu gerekli.", "Content length is required."],
      ["İçerik uzunluğu geçersiz.", "Invalid content length."],
      ["PDF çok büyük (en fazla 2 GB).", "PDF is too large (at most 2 GB)."],
      ["Yükleme eksik kaldı.", "Upload incomplete; upload the file again."],
      ["Sunucu kapandığı için yarıda kaldı; yeniden başlatınca kaldığı yerden sürer.", "Interrupted because the server stopped; resume to continue where it left off."],
      ["API anahtarı kayıtlı değil; sayfanın üstündeki alandan kaydedin.", "API key is not saved; save it in the field at the top of the page."],
      ["Harcama sınırına ulaşıldı. Biten sayfalar kayıtlı; devam ederseniz kaldığı yerden sürer.", "Spending limit reached. Finished pages are saved; resume to continue where it left off."],
      ["EPUB adı gerekli.", "EPUB name is required."],
      ["EPUB adı boş olamaz.", "EPUB name cannot be empty."],
      ["EPUB adı en fazla 120 karakter olabilir.", "EPUB name can be at most 120 characters."],
      ["EPUB adı yol ayracı veya denetim karakteri içeremez.", "EPUB name cannot contain a path separator or control character."],
      ["EPUB adı nokta ile başlayamaz.", "EPUB name cannot start with a dot."],
      ["Mod both, ember veya local olmalı.", "Mode must be both, ember or local."],
      ["Dil tr veya en olmalı.", "Language must be tr or en."],
      ["Başlık gerekli.", "Title is required."],
      ["Başlık en fazla 300 karakter olabilir.", "Title can be at most 300 characters."],
      ["Yazar adı metin olmalı.", "Author name must be text."],
      ["Harcama sınırı sayı veya null olmalı.", "Spending limit must be a number or null."],
      ["Harcama sınırı sıfırdan büyük olmalı.", "Spending limit must be greater than zero."],
      ["Örneklem sayfa sayısı olmalı.", "Sample must be a number of pages."],
      ["Örneklem sayısı 0 veya pozitif bir tam sayı olmalı.", "Sample must be 0 or a positive integer."],
      ["Sayfalar geçersiz.", "Invalid pages."],
      ["Sayfalar metin olmalı (örnek: \"1-10,15\").", "Pages must be text (example: \"1-10,15\")."],
      ["En az bir sayfa seçin.", "Select at least one page."],
      ["API anahtarı gerekli.", "API key is required."],
      ["API anahtarı geçersiz.", "Invalid API key."],
      ["API anahtarı boş olamaz.", "API key cannot be empty."],
      ["API anahtarı çok uzun.", "API key is too long."],
      ["API anahtarı geçersiz karakterler içeriyor.", "API key contains invalid characters."],
      ["API anahtarı sistem anahtarlığına kaydedilemedi.", "API key could not be saved to the system keyring."],
      ["API anahtarı sistem anahtarlığından silinemedi.", "API key could not be deleted from the system keyring."],
      ["Yüklenen dosya bir PDF değil.", "Uploaded file is not a PDF."],
      ["PDF'in sayfa sayısı okunamadı.", "Could not read the PDF page count."],
      ["Başka bir iş çalışıyor; bitmeden yeni iş başlatılamaz.", "Another job is running; a new job cannot start until it finishes."],
      ["Yerel modda çıkarılan sayfalar Ember ile denetlenirse Meta'ya gönderilir; devam etmek için gönderimi onaylayın.", "Pages extracted in local mode are sent to Meta if reviewed with Ember; confirm the upload to continue."],
      ["Önce kitabın dönüştürülmesi gerekir.", "Convert the book first."],
      ["Bulgu numarası geçersiz.", "Invalid finding number."],
      ["Bulgu numarası gerekli.", "Finding number is required."],
      ["Sayfa numarası geçersiz.", "Invalid page number."],
      ["Sayfa numarası gerekli.", "Page number is required."],
      ["Bulgu bulunamadı.", "Finding not found."],
      ["Bir iş çalışırken karar verilemez; bitmeden yeni iş başlatılamaz.", "You cannot decide while a job is running; a new job cannot start until it finishes."],
      ["Karar vermek için önce denetimin bitmesi gerekir.", "The review must finish first before you can decide."],
      ["Karar fixed, skipped veya null olmalı.", "Decision must be fixed, skipped or null."],
      ["Düzeltme metni gerekli.", "Correction text is required."],
      ["Düzeltme metni boş olamaz.", "Correction text cannot be empty."],
      ["Düzeltme metni en fazla 500 karakter olabilir.", "Correction text can be at most 500 characters."],
      ["Düzeltme metni denetim karakteri içeremez.", "Correction text cannot contain control characters."],
      ["Bu bulgu sayfa metninde bulunamadığı için düzeltilemez.", "This finding cannot be corrected because it was not found in the page text."],
      ["Sayfa sayısı okunamadı.", "Could not read the page count."],
      ["Kırpılacak bulgu bulunamadı.", "There is no finding to show."],
      ["Rapor türü extract veya review olmalı.", "Report kind must be extract or review."],
      ["Rapor bulunamadı.", "Report not found."],
      ["EPUB bulunamadı.", "EPUB not found."],
      ["Aranacak metin gerekli.", "Search text is required."],
      ["Aranacak metin en fazla 200 karakter olabilir.", "Search text can be at most 200 characters."],
      ["Yeni metin gerekli.", "Replacement text is required."],
      ["Yeni metin en fazla 200 karakter olabilir.", "Replacement text can be at most 200 characters."],
      ["Metin denetim karakteri içeremez.", "Text cannot contain control characters."],
      ["Aranan metin ile yeni metin aynı.", "Search text and replacement text are the same."],
      ["Aranan metin kitapta bulunamadı.", "Search text was not found in the book."],
      ["Değiştirme listesi geçersiz.", "Invalid replacement list."],
      ["Denetlenecek bitmiş sayfa bulunamadı; önce kitabın dönüştürülmesi gerekir.", "No finished page to review was found; convert the book first."]
    ]);
  const labels = new Map([
      ["Dosya adı", "File name"],
      ["EPUB adı", "EPUB name"],
      ["Başlık", "Title"],
      ["API anahtarı", "API key"],
      ["Düzeltme metni", "Correction text"],
      ["İstek gövdesi", "Request body"],
      ["İstek gövdesi boyutu", "Request body size"],
      ["İçerik uzunluğu", "Content length"],
      ["Bulgu numarası", "Finding number"],
      ["Sayfa numarası", "Page number"]
    ]);
  const reviewOpening = "Aşağıdaki denetim istemini, denetlenecek sayfaların görüntüleri ve metinleriyle birlikte başka bir yapay zekâya verebilirsiniz.";
  const reviewOpeningEn = "You can give the review prompt below to another AI together with the images and texts of the pages to be checked.";
  const reviewClosing = "Eklentiler: Her sayfa için sayfa görüntüsünü ve o sayfanın metnini ekleyin.";
  const reviewClosingEn = "Attachments: for every page, add its image and its text.";
  const patterns = [
    [/^Harcama sınırı, bu iş için şimdiye kadar harcanandan \(\$([\d.]+)\) en az 5 sent yüksek olmalı\.$/, (m) => "The spending limit must be at least 5 cents above what this job has cost so far ($" + m[1] + ")."],
    [/^Kitapta (\d+) sayfa var; (\d+)\. sayfa aralık dışında\.$/, (m) => "The book has " + m[1] + " pages; page " + m[2] + " is out of range."],
    [/^geçersiz sayfa aralığı: ([\s\S]*) \(örnek: 1-10,15\)$/, (m) => "Invalid page range: " + m[1] + " (example: 1-10,15)"],
    [/^Ember isteği kabul etmedi \(anahtar veya bakiye sorunu olabilir\)\. Ayrıntı: ([\s\S]*)$/, (m) => "Ember request was not accepted (the key or balance may be the problem). Details: " + serverTextEn(m[1])],
    [/^Ember hatası: ([\s\S]*)$/, (m) => "Ember error: " + serverTextEn(m[1])],
    [/^GLM-OCR çalışmadı\. Ollama açık mı\? Ayrıntı: ([\s\S]*)$/, (m) => "GLM-OCR failed. Is Ollama running? Details: " + serverTextEn(m[1])],
    [/^Sayfa görüntüsü üretilemedi: ([\s\S]*)$/, (m) => "Could not render page image: " + serverTextEn(m[1])],
    [/^Hiçbir sayfa okunamadı\. Ayrıntı: ([\s\S]*)$/, (m) => "No page could be read. Details: " + serverTextEn(m[1])],
    [/^Beklenmeyen hata: ([\s\S]*)$/, (m) => "Unexpected error: " + serverTextEn(m[1])],
    [/^(\d+) sayfa eksik; önce kitabı yeniden dönüştürün\.$/, (m) => m[1] + (m[1] === "1" ? " page is missing; convert the book again first." : " pages are missing; convert the book again first.")],
    [/^(.+) gerekli\.$/, (m) => (labels.get(m[1]) || m[1]) + " is required."],
    [/^(.+) geçersiz\.$/, (m) => (labels.get(m[1]) || m[1]) + " is invalid."]
  ];
  function serverTextEn(text) {
    if (typeof text !== "string") {
      return text;
    }
    if (exact.has(text)) {
      return exact.get(text);
    }
    let out = text;
    let changed = false;
    if (out.startsWith(reviewOpening)) {
      out = reviewOpeningEn + out.slice(reviewOpening.length);
      changed = true;
    }
    if (out.endsWith(reviewClosing)) {
      out = out.slice(0, out.length - reviewClosing.length) + reviewClosingEn;
      changed = true;
    }
    if (changed) {
      return out;
    }
    for (const pair of patterns) {
      const m = pair[0].exec(text);
      if (m) {
        return pair[1](m);
      }
    }
    return text;
  }
  const reportExact = new Map([
      ["## Token kullanımı ve tahmini maliyet", "## Token usage and estimated cost"],
      ["## Sayfa numaraları", "## Page numbers"],
      ["## Özel sayfalar", "## Special pages"],
      ["## Kodla düzeltilen yazımlar", "## Spelling fixed by code"],
      ["## Şüpheli sayfalar", "## Doubtful pages"],
      ["## Özet", "## Summary"],
      ["## Bulunan olası hatalar", "## Possible errors found"],
      ["## Nokta ve şapka farkları", "## Dot and circumflex differences"],
      ["## Hatasız sayfalar", "## Clean pages"],
      ["## Denetlenemeyen sayfalar", "## Pages that could not be checked"],
      ["Hata bulunmadı.", "No errors found."],
      ["Yok.", "None."],
      ["| PDF sayfası | EPUB'daki | Basılı olan | Tür |", "| PDF page | In the EPUB | Ember's suggestion | Kind |"],
      ["Bu denetimi de bir yapay zekâ yaptı; bulunanlar olası hatalardır ve sayfa görüntüsüyle karşılaştırılarak bakılmalıdır.", "An AI also did this review; the findings are possible errors and should be checked against the page image."]
    ]);
  const numberingExact = new Map([
      ["Sayfa numarası bulunamadı; eksik sayfa kontrolü yapılamadı.", "No page numbers found; the missing-page check could not be done."],
      ["Sayfa numaraları düzensiz (iki sayfalı tarama olabilir); eksik sayfa kontrolü yapılamadı.", "Page numbers are irregular (the scan may have two pages side by side); the missing-page check could not be done."],
      ["Numaralarda atlama yok.", "No jumps in the page numbers."]
    ]);
  const specialKinds = new Map([
      ["kapak (görüntü)", "cover (image)"],
      ["iç kapak", "title page"],
      ["künye", "copyright page"],
      ["içindekiler", "contents"],
      ["dizin", "index"],
      ["resim (görüntü)", "picture (image)"],
      ["boş (atlandı)", "blank (skipped)"]
    ]);
  const reviewKinds = new Map([
      ["kelime", "word"],
      ["eksik", "missing"],
      ["fazla", "added"],
      ["diğer", "other"],
      ["nokta/şapka", "dot/circumflex"]
    ]);
  function numberingLine(text) {
    let m = /^Basılı 1\. sayfa, PDF'in (\d+)\. sayfası\.$/.exec(text);
    if (m) {
      return "Printed page 1 is PDF page " + m[1] + ".";
    }
    m = /^\*\*PDF (\d+) ile (\d+) arasında (\d+) basılı sayfa eksik görünüyor\.\*\*$/.exec(text);
    if (m) {
      return "**Between PDF pages " + m[1] + " and " + m[2] + ", " + (m[3] === "1" ? "1 printed page appears" : m[3] + " printed pages appear") + " to be missing.**";
    }
    m = /^PDF (\d+) ile (\d+) arasında (\d+) fazla sayfa var: çift tarama veya numarasız sayfa\.$/.exec(text);
    if (m) {
      return "Between PDF pages " + m[1] + " and " + m[2] + (m[3] === "1" ? " there is 1 extra page" : " there are " + m[3] + " extra pages") + ": a double scan or an unnumbered page.";
    }
    m = /^\*\*PDF (\d+) çevresine bakın:\*\* okunan numara “([^”]*)”; ([\s\S]+?) olabilir ya da numara yanlış okunmuştur\.$/.exec(text);
    if (m) {
      let what = /^(\d+) sayfa eksik$/.exec(m[3]);
      let whatEn = null;
      if (what) {
        whatEn = what[1] === "1" ? "1 missing page" : what[1] + " missing pages";
      } else {
        what = /^(\d+) fazla sayfa$/.exec(m[3]);
        if (what) {
          whatEn = what[1] === "1" ? "1 extra page" : what[1] + " extra pages";
        }
      }
      if (whatEn === null) {
        return null;
      }
      return "**Check around PDF page " + m[1] + ":** the number read is “" + m[2] + "”; there may be " + whatEn + " or the number was misread.";
    }
    m = /^Uymadığı için yok sayılan numaralar: ([\s\S]*)$/.exec(text);
    if (m) {
      return "Numbers ignored because they do not fit: " + m[1];
    }
    return null;
  }
  function tableCells(line) {
    const cells = [];
    let cell = "";
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (ch === "\\" && i + 1 < line.length && line[i + 1] === "|") {
        cell += ch + line[i + 1];
        i += 1;
        continue;
      }
      if (ch === "|") {
        cells.push(cell);
        cell = "";
        continue;
      }
      cell += ch;
    }
    cells.push(cell);
    return cells;
  }
  function tableRow(line) {
    const cells = tableCells(line);
    if (cells.length !== 6 || cells[0] !== "" || cells[5] !== "") {
      return null;
    }
    const kind = cells[4].trim();
    if (!reviewKinds.has(kind)) {
      return null;
    }
    return "|" + cells[1] + "|" + cells[2] + "|" + cells[3] + "| " + reviewKinds.get(kind) + " |";
  }
  const reportPatterns = [
    [/^# Denetim raporu: ([\s\S]*)$/, (m) => "# Review report: " + m[1]],
    [/^- Mod: ([^;]+); dil: ([^;]+); sayfa: (\d+)$/, (m) => "- Mode: " + m[1] + "; language: " + m[2] + "; pages: " + m[3]],
    [/^- Baştan okunan sayfa: (\d+)$/, (m) => "- Pages re-read: " + m[1]],
    [/^- Görüntüden tek tek kontrol edilen kelime: (\d+)$/, (m) => "- Words checked one by one against the image: " + m[1]],
    [/^- Elle bakılması iyi olacak sayfa: (\d+)$/, (m) => "- Pages worth checking by hand: " + m[1]],
    [/^1M token fiyatı: input \$([^,]+), output \$([^,]+), cache okuma \$(\S+)$/, (m) => "1M token price: input $" + m[1] + ", output $" + m[2] + ", cache read $" + m[3]],
    [/^- (Bu çalıştırma|Bu kitap, toplam): input (\d[\d,]*), output (\d[\d,]*), cache okuma (\d[\d,]*), tahmini \$([0-9.]+)$/, (m) => "- " + (m[1] === "Bu çalıştırma" ? "This run" : "This book, total") + ": input " + m[2] + ", output " + m[3] + ", cache read " + m[4] + ", estimated $" + m[5]],
    [/^- input (\d[\d,]*), output (\d[\d,]*), cache okuma (\d[\d,]*), tahmini \$([0-9.]+)$/, (m) => "- input " + m[1] + ", output " + m[2] + ", cache read " + m[3] + ", estimated $" + m[4]],
    [/^- ([^:]+): PDF ([0-9]+(?:, [0-9]+)*)$/, (m) => specialKinds.has(m[1]) ? "- " + specialKinds.get(m[1]) + ": PDF " + m[2] : m[0]],
    [/^- PDF sayfası (\d+) \(`([^`]*)`\)$/, (m) => "- PDF page " + m[1] + " (`" + m[2] + "`)"],
    [/^- PDF sayfası (\d+): ([\s\S]*)$/, (m) => "- PDF page " + m[1] + ": " + m[2]],
    [/^- denetleyen: ([\s\S]*)$/, (m) => "- reviewer: " + m[1]],
    [/^- denetlenen sayfa: (\d+)$/, (m) => "- pages checked: " + m[1]],
    [/^- hatasız sayfa: (\d+)$/, (m) => "- clean pages: " + m[1]],
    [/^- başarı oranı \(sayfa\): %(\d+),(\d+)$/, (m) => "- success rate (page): " + m[1] + "." + m[2] + "%"],
    [/^- tahmini kelime doğruluğu: %(\d+),(\d+)$/, (m) => "- estimated word accuracy: " + m[1] + "." + m[2] + "%"],
    [/^- bulunan olası hata: (\d+)$/, (m) => "- possible errors found: " + m[1]],
    [/^- nokta\/şapka farkı \(orana katılmaz\): (\d+)$/, (m) => "- dot/circumflex differences (not counted in the rates): " + m[1]],
    [/^- denetlenemeyen sayfa: (\d+)$/, (m) => "- pages that could not be checked: " + m[1]]
  ];
  function reportLine(line) {
    if (reportExact.has(line)) {
      return reportExact.get(line);
    }
    if (line.startsWith("- ")) {
      const rest = line.slice(2);
      if (numberingExact.has(rest)) {
        return "- " + numberingExact.get(rest);
      }
      const numbered = numberingLine(rest);
      if (numbered !== null) {
        return "- " + numbered;
      }
    } else {
      if (numberingExact.has(line)) {
        return numberingExact.get(line);
      }
      const numbered = numberingLine(line);
      if (numbered !== null) {
        return numbered;
      }
    }
    if (line.startsWith("|")) {
      const row = tableRow(line);
      return row === null ? line : row;
    }
    for (const pair of reportPatterns) {
      const m = pair[0].exec(line);
      if (m) {
        return pair[1](m);
      }
    }
    return line;
  }
  function reportTextEn(markdown) {
    if (typeof markdown !== "string") {
      return markdown;
    }
    return markdown.split("\n").map(reportLine).join("\n");
  }
  globalThis.serverTextEn = serverTextEn;
  globalThis.reportTextEn = reportTextEn;
})();
