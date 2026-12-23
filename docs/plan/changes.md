# Plan changes (v1 → v2, 2026-12-23)

Each item can be reverted on its own. The whole of v1: `v1-initial-plan.md`.

1. **What is given to Ember**
   - v1: The GLM-OCR text and the image both go to Ember, and Ember corrects it.
   - v2: Ember reads the image independently, GLM-OCR is the second reader, pages that diverge go to an arbitration round.
   - Why: The risk of Ember copying OCR errors is reduced, and the comparison also catches skipped text.
   - To revert: add the GLM text to the first Ember request.
2. **Zemberek**
   - v1: Zemberek root/suffix analysis for Turkish.
   - v2: none; comparison of the two readings and Hunspell.
   - To revert: replace the dictionary step in the quality check with Zemberek.
3. **The program runs on its own**
   - v1: not specified.
   - v2: it needs only GLM-OCR and/or Ember.
4. **Setting for sending to Meta**
   - v1: there was none.
   - v2: `both` / `ember` / `local` modes; in `local` mode no data leaves the machine.
5. **When the key is connected**
   - v1: at the very end, after the pilot.
   - v2: after the fake API tests, before the pilot.

# Changes after the pilot (v2 → v2.1, 2026-12-23)

30 pages: \*\*\* (tr), \*\*\* (tr, with footnotes), \*\*\* (en).

1. **Word check instead of an arbitration round**
   - v2: when the readings diverge, Ember rewrites the whole page.
   - v2.1: if GLM's word is not in the dictionary, Ember's stays; the remaining doubtful words are asked about in a single short request, with a high-resolution image. Reading from the start only for major problems such as missing text or repetition.
   - Why: in Turkish almost every page was being re-read from the start, and very little was being corrected.
   - To revert: `Thresholds.min_agreement` = 0.97 and remove the `_settle_words` call.
2. **Ember thinking setting:** reading `low`, check `medium` (`config.py`). The default setting hit the response limit on dense pages.
3. **Resolution:** 200 → 300 dpi; reading goes with at most a 2000-pixel side, word check with 3000 pixels.
4. **The default mode stayed `both`.** `local` makes about 7% word errors in Turkish; it should be used only if pages are not to go outside.

# Page kinds and number check (v2.1 → v2.2, 2026-12-23)

1. **Page kind:** while reading, Ember also writes the kind (`page_kind`). Covers and pictures enter the EPUB as images, blank and table-of-contents pages are skipped, the title page and imprint page do not start a chapter.
   - Safety: the text of a page read with more than 40 words always remains. The table of contents is skipped only if it has its heading or is the continuation of such a page.
   - Measurement: on 60 manually labeled pages Ember was right on 57; on the 3 wrong ones the text was preserved.
   - Rejected options: Jev (a second key and company), Qwen3.5-4B (would run next to GLM, not expected to be better).
   - To revert: remove the `_apply_kinds` call.
2. **Kind in `local` mode:** the rules in `kinds.py` (ink proportion, background color, word count).
3. **Page number check:** `numbering.py`, without AI; missing and duplicated scans are written into the report.
4. **Ember review (10 findings):** 8 were fixed, 2 were deliberately left:
   - Words being asked again on a page read from the start: a second check with a sharper image, not counted as an error.
   - Idempotency key for a request resent on timeout: not verified that the API supports it. Such a request may be charged twice and recorded once.

# Spelling corrections, web interface and review (v2.2 → v2.3, 2026-12-23)

1. **Correction by code (`textfix.py`, without AI):** in a word not in the dictionary, `l`/`I`/`1` (in Turkish `ı`) are changed; it is accepted only if exactly one candidate is in the dictionary. Spaced-out names (`K e m a l`) are joined. Corrections are written into the report.
2. **Subheading level:** if a numbered subheading was mistakenly counted as a chapter, it is taken to the level of its neighbors.
3. **Page image:** the image of an unreadable (`[…]`) page, or a page more than 65% of whose words are not in the dictionary, is added below the text.
4. **Deliberately not done:** additionally asking about places where GLM's `ı/i` error hid an Ember letter error (~$0.03–0.05 per book).
5. **Web interface:** `pdf2epub-web`, its contract is `web.md`.
6. **Review (`review.py`):** Ember compares finished pages with the image, and only reports. Dot/circumflex/punctuation differences do not count into the rate.
   - Measurement, same 20 pages: `medium` $0.040, `low` $0.025; in both, 3 of the 4 letter differences were correct. Therefore `review_effort = "low"`.
7. **The `ı/i` correction only on pages GLM read** (`local` mode or a page Ember could not read): in the \*\*\* book it corrected 312 words in the GLM text and spoiled 7. It is not applied to pages Ember read; there many of the 17 changes would have been wrong (`Tarık` → `Tarik`).
   - Circumflex (`a/â`) was not added: 1 corrected, 84 spoiled (`İslâm` → `İslam`). The `O` inside a number now becomes `0` (`19O5`).
8. **Correction list and second-use rules** (15 findings in a code review): if a re-review or conversion is left halfway, the previous result stays, jobs for the same PDF share corrections, an unreadable page is stored in `partial-<mode>/`, the language is chosen from the PDF's text. Details: `web.md`, "Rules for second runs".
   - Ember's suggestions that turn a word in the dictionary into one not in the dictionary go into the "Muhtemelen yanlış öneriler" (probably wrong suggestions) group. 4 of 19 suggestions in the \*\*\* book.

# Audit before publication (v2.3 → v2.4, 2026-12-23)

Four reviews (publication, security, book processing, web page) and the fixes that came out of them.

1. **No silent loss of text (`assemble.py`):** digits count when titles are compared ("Bölüm 1", "Bölüm 2"); footnotes, dialogue and front pages are never taken for running headers; an Ember paragraph is dropped only if some page reported it as its header or footer. Sentences are not joined over a missing page, and an unread page leaves a note in the book.
2. **Large differences between the readings (`quality.py`):** a stretch of more than 8 words that the other reading has nowhere starts a second look (`replaced_text`). On the two finished books (388 pages) it flags no page, so it costs nothing extra there.
3. **Numbers and spaced letters (`textfix.py`):** a letter becomes a digit only between digits or in a year; fewer than 4 spaced letters are joined only if the dictionary knows the word.
4. **`local` mode:** chapter numbers at the top of a page and pages with only a roman number stay; "- " lines are dialogue unless they clearly form a list.
5. **Money:** a renamed PDF keeps its folder; repeated requests ask the spending limit again; every paid answer is recorded; a job that had a limit is never continued without one.
6. **Corrections and rules:** an accepted correction wins over a find-and-replace rule; findings with the same page and word share one decision.
7. **Web access:** the page needs an access key, kept by the browser (`web.md`, "Access").
8. **Deliberately not done:** a correction still changes every occurrence of the word on its page; the page says so before the decision.
