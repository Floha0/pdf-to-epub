# Web interface contract

Runs only on this computer (`127.0.0.1`). No new dependency: Python `http.server`, plain HTML + CSS, JS only as needed.
Code: `src/pdf2epub/web/` (`server.py`, `jobs.py`, `estimate.py`, `static/index.html`, `static/style.css`, `static/app.js`). Command: `pdf2epub-web`.

## Access
Every account on the computer can reach `127.0.0.1`, so a browser needs a secret.
- The secret is in `<work>/web/access-key` (mode 0600), made once and kept over restarts. `pdf2epub-web` prints `http://127.0.0.1:PORT/?key=SECRET`. To open the browser it writes `<work>/web/open.html` (mode 0600) and opens that file, so the secret is not in the arguments of any process.
- `GET /?key=` with the right secret answers 303 to `/` and sets the cookie `pdf2epub-PORT` (`HttpOnly`, `SameSite=Lax`, one year); the browser needs the link only once.
- Every other request needs the cookie. Without it `/` answers 403 with a small page that points to the terminal, everything else 403 with a JSON error. This comes after the `Host`, `X-Token` and `Origin` checks.
- A request with `Sec-Fetch-Site: cross-site` is refused (403), except opening the page itself. Every answer carries `Cross-Origin-Resource-Policy: same-origin`.
- A connection that sends nothing for 60 s is closed.
- To withdraw access, delete `access-key` and restart.

## Rules
- The API key is written from stdin to the system keyring with `secret-tool store`. It appears in no response, log, file, error message or URL; the interface knows only "saved / not saved".
- The `Host` header must be `127.0.0.1:PORT` or `localhost:PORT`. Every POST request requires an `X-Token` header (the `<meta name="token">` on the page), and if present `Origin` must also be the same address.
- Only one job runs at a time.
- Having a book in `local` mode reviewed with Ember sends its pages to Meta: it additionally requires confirmation (`confirm_upload`).

## Requests (JSON; error: `{"error": "Turkish message"}` + 4xx)
| Request | Body | Response |
|---|---|---|
| `GET /` , `/static/style.css`, `/static/app.js` | | file; the `{{TOKEN}}` in `index.html` is replaced |
| `GET /api/state` | | `{key_saved, ollama_ready, jobs: [Job]}` (newest to oldest) |
| `POST /api/key` | `{key}` | `{key_saved: true}` |
| `POST /api/key-delete` | `{}` | `{key_saved: false}` |
| `POST /api/upload?name=book.pdf` | raw PDF | `{id, name, pages, defaults: {title, author, epub_name, lang}}` |
| `POST /api/estimate` | `{id, mode, lang, pages}` | `Estimate` |
| `POST /api/start` | `{id, mode, lang, title, author, epub_name, pages, max_cost}` | `Job` |
| `GET /api/job?id=` | | `Job` |
| `POST /api/cancel` | `{id}` | `Job` |
| `GET /api/download?id=` | | EPUB file |
| `GET /api/report?id=&kind=extract` or `review` | | `text/plain` report (Markdown) |
| `POST /api/review-estimate` | `{id, sample}` | `Estimate` |
| `POST /api/review` | `{id, sample, max_cost, confirm_upload}` | `Job` |
| `GET /api/review-prompt` | | `{prompt}` (for the placeholder of another AI) |

`pages`: `""` (all) or `"1-10,15"`. `sample`: `0` (all pages) or the number of randomly chosen pages. `max_cost`: a number or `null`.

`Estimate`: `{pages, cached_pages, input, output, cache_read, cost, cost_low, cost_high, seconds, fresh_cost_low, fresh_cost_high, fresh_seconds, suggested_max_cost}` (`fresh_*`: if no page had been processed before; `suggested_max_cost`: three times the estimated cost, at least $0.10, `null` in `local` mode; the page fills the spending limit with it until the user changes the field)

`Job`: `{id, name, title, author, epub_name, mode, lang, created, extract: Run | null, review: Run | null}`

`Run`: `{status, done, total, elapsed, remaining, usage: {input, output, cache_read}, cost, error, result}`
- `status`: `running`, `cancelling`, `cancelled`, `failed`, `done`. `elapsed`, `remaining`: seconds (`remaining` is `null` if unknown).
- `extract.result`: `{pages, rechecked, words_checked, doubtful: [page], epub_path}`
- `review.result`: `{checked, clean, failed: [page], page_rate, word_rate, findings: [{page, wrong, printed, kind}]}` (`kind`: `word`, `missing`, `added`, `other` or `mark`; `mark` is only a dot/circumflex/punctuation difference and does not count into the rates)

## Correction list
It becomes visible by itself when the review finishes; it has no separate button. For approving findings one by one. **None of its requests go to Ember; it costs nothing.** Finding number `n` is the order in `review.result.findings` (starting from 0).

Fields added to each finding: `decision` (`null`, `"fixed"`, `"skipped"`), `replacement` (the text written into the EPUB if `"fixed"`, otherwise `null`), `places` (how many places it occurs in the page text; `0`: not found in a single paragraph, it cannot be corrected).

| Request | Body | Response |
|---|---|---|
| `GET /api/crop?id=&n=` | | JPEG: the word's line and surroundings |
| `GET /api/page?id=&page=` | | JPEG: the whole page |
| `POST /api/decide` | `{id, n, decision, replacement}` | `Job`; `decision: null` takes back the decision |
| `POST /api/rebuild` | `{id}` | `Job`; the EPUB is rewritten with the decisions (a few seconds) |

A correction changes every occurrence of `wrong` on its page, so findings of a job with the same `page` and `wrong` share one correction. `fixed` with a replacement is copied to all of them. `skipped` or `null` on one of them while another is still `fixed` changes only that finding's `decision`; the correction stays in the EPUB until none of them is `fixed`. While any job of the same book and mode is running, `decide` returns 409.

`epub_outdated` (bool) is added inside `Job`: `true` if a decision changed after the last EPUB.

## Find and replace

Find and replace in the whole book. No AI is involved and nothing costs money. The server itself suggests names whose suffix after the apostrophe is spelled in two ways (for example `Agnes’in` a few times and `Agnes’ın` many times); the user can also type any text and its replacement, like Ctrl+H in an editor. The EPUB itself changes only when the user presses the existing `EPUB'ı güncelle` button (`POST /api/rebuild`).

All routes below need the same token/host/origin checks as the other routes, and none works on a book without a finished conversion (400 `Önce kitabın dönüştürülmesi gerekir.`). While a job of this book is running, they return 409 with the existing decide busy text: `Bir iş çalışırken karar verilemez; bitmeden yeni iş başlatılamaz.`

| Request | Body | Response |
|---|---|---|
| `GET /api/replacements?id=` | | `List` |
| `GET /api/replace-crop?id=&page=&find=` | | JPEG: the first place of `find` on that page |
| `POST /api/replace-preview` | `{id, find}` | `{count, pages, samples}`; changes nothing |
| `POST /api/replace` | `{id, items: [{find, replace}]}` | `{job: Job, list: List}`; adds 1 to 2000 rules at once |
| `POST /api/replace-undo` | `{id, items: [{find, replace}]}` | `{job: Job, list: List}`; removes these rules; unknown ones are ignored |

`List`: `{suggestions: [Suggestion], rules: [Rule]}`

`Suggestion`: `{spellings: [{text, count, pages, samples}]}` — every spelling of one suffix of one name, the most frequent first; no majority is needed. The page shows a picture of the rarest spelling's first place, and the user chooses the right one (the most frequent is preselected). Suggestions are computed on the text with corrections and present rules applied, so a used suggestion disappears by itself.

`Rule`: `{find, replace, count}` — an active rule and how many places it changes. `count` comes from applying the rules to the text with only the corrections applied.

**A correction wins over a rule**, whichever was made first: a rule skips every match that overlaps text an accepted correction wrote, and changes all other places. Skipped places are not counted in `count`, in search results or in suggestions.

Search, preview, counts and suggestions use exactly the pages and blocks that go into this job's EPUB: the job's page selection, without blank and contents pages, running headers and page numbers. When a matched text contains an apostrophe character, every apostrophe in the replacement is written with that same character (the book uses `’`, users type `'`).

`pages`: sorted distinct PDF page numbers (all of them). `samples`: at most 3 `{page, before, match, after}` with about 40 characters of text on each side of the place. Matching is `corrections.find`: whole words, case-sensitive, any apostrophe/quote style and any white space.

`replace` trims both texts, validates all items before writing anything, refuses a rule whose `find` does not occur in the present text (`Aranan metin kitapta bulunamadı.`), and skips a rule that is already there with the same `find` and `replace`.

Error texts: `Aranacak metin gerekli.`, `Aranacak metin en fazla 200 karakter olabilir.`, `Yeni metin gerekli.` (an empty replacement is refused), `Yeni metin en fazla 200 karakter olabilir.`, `Metin denetim karakteri içeremez.`, `Aranan metin ile yeni metin aynı.`, `Aranan metin kitapta bulunamadı.`, `Değiştirme listesi geçersiz.`

The rules file is `replacements-{mode}.json` (`{"rules": [{"find", "replace"}]}`, order matters) in the book folder next to the corrections file. Like corrections, rules are shared by all jobs with the same book folder and mode: `epub_outdated` becomes `true` in each of them that has a finished conversion, and only when the file really changed. A finding's `places` is counted on the text without rules first, and on the text with rules only when that gives 0, so a rule never makes a finding impossible to correct.

## Rules for second runs (after a code review)
- **The result is not lost:** if a restarted `extract` or `review` is stopped or errors, the previous `result` stays inside the new `Run` (`result_kept: true`). The page shows a result not by `status` but by whether `result` is filled. While running, `result` is `null`.
- **A different mode or language is a new job:** if `/api/start` is called with a different `mode` or `lang` on a job whose `extract.result` is filled, the server opens a new job for the same PDF and returns it (`id` is different); the old job stays in the list. The page always switches to the returned `Job`.
- A successful re-conversion with the same settings does not delete the review; it deletes it only if the selected pages changed. In a re-review, the `skipped` decision of the same finding (`page`, `wrong`, `printed`) is carried over.
- **Corrections** are shared between jobs with the same PDF, language and mode: a decision given in one job is also written to the same finding (`page`, `wrong`) in the others, and `epub_outdated` becomes `true` in all of them. The order of decisions is preserved in the file.
- Additional `Job` fields: `page_count` (the PDF's page count), `pages` (as written, `""` is all), `max_cost` (from the last conversion; may be `null`), `unapplied: [{page, wrong}]` (corrections not found in the text in the last EPUB).
- Additional `Run` fields: `result_kept` (bool), `cached` (the number of pages ready at the start), `sample` (in review), `max_cost` (the limit of this run or `null`), `estimated_cost` (the estimate for this run when it started; `null` in old jobs), `projected_cost` (the whole run at the cost per page finished so far among those not ready at the start, pages that cost nothing included; `null` until a tenth of its pages, at least 3, is done, and when it is not running).
- **A continued run keeps counting:** when a stopped or failed run is started again with the same mode, language and pages (review: the same sample), `usage`, `cost`, `elapsed` and `projected_cost` include the earlier parts, `estimated_cost` stays the first estimate and `max_cost` covers the whole job. A limit less than 5 cents above the money already spent is refused (400); `suggested_max_cost` includes that money.
- `extract.result.total_cost`: the total for this book to date (reviews included); may not be present in old jobs.
- Error texts are in Turkish. If a job that needs a key is started when there is no key, it returns 400. Old token: 403 and "Sunucu yeniden başlatılmış; sayfayı yenileyin (F5)." (The server has restarted; refresh the page (F5).)
- Finding field `weak` (bool): the word in the EPUB is in the dictionary, the suggested one is not; the page shows these in a separate, collapsible group.

## Languages and themes
- The server speaks Turkish only. The page translates: `static/i18n.js` holds the English of the page's own texts and is loaded in `<head>` before the page is painted; `static/server-en.js` holds the English of the server's messages and reports. Reports on disk stay Turkish.
- The Turkish text is the key: `t("{n} sayfa", {n: 12})`. In HTML, `data-i18n` marks an element whose own text is a key, `data-i18n-attr="placeholder aria-label"` marks attributes.
- `serverTextEn(text)` and `reportTextEn(markdown)` return the English; an unknown text is returned unchanged.
- Choices are kept in `localStorage` (`pdf2epub-lang`: `tr` or `en`, default `tr`; `pdf2epub-theme`: `light` or `dark`, default the system's). `<html data-theme>` always holds the theme in force. The API key is never stored there.
- Switching either one changes the page in place: no reload, no lost input, no request that costs money.
