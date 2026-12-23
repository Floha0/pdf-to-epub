# Scanned PDF → EPUB: work plan

## 1. Program flow (Python, command line)
1. **Preparation:** PDF pages are turned into images; the book's language (tr/en) is chosen.
2. **OCR:** GLM-OCR runs locally with Ollama; no key needed.
3. **Correction:** Each page's OCR text and image go to parallel Muse Ember 1.1 calls; structured output comes back (heading, paragraph, footnote, page number).
4. **Quality check, without AI:** Proportion of words not in the dictionary, text missing/added compared to the OCR, repetition, blank page. In Turkish, because of suffixes, Zemberek, which analyzes root/suffix, is tried instead of a plain list; in English, Hunspell.
5. **Reprocessing:** Only the pages that fail go again, at most 2 more times, with the problematic places indicated. A page that still does not pass falls into the "look by hand" report.
6. **Assembly, without AI:** Page headers/footers are dropped, hyphenated words and split paragraphs are joined, chapters and the table of contents are extracted. The EPUB is verified with EPUBCheck.

The result of every page is saved to disk; work left halfway resumes from where it left off. At the end of every book, a token and cost breakdown comes out.

## 2. Build order
1. Skeleton and data formats.
2. **OCR pilot:** 10 pages each from a Turkish and an English book. The model card does not list Turkish; if the result is bad, the plan is reconsidered.
3. OCR, correction client, quality check, EPUB, each with tests and a review.
4. End-to-end test with a fake API.
5. The key is connected, then a real 10-page trial, then the full book. That the API accepts images is also verified here.

## 3. API key
- The key is entered into the system keyring with `secret-tool store`; it is not written to the command history or the repository.
- The program reads it only at call time; it masks it in logs and errors. `.gitignore` and a pre-commit secret scan are added.

## Open points
- PDFs and outputs do not go into the repository.
- Page images go to Meta.
- Should step 3 be applied to all pages? Suggestion: yes, a dictionary cannot catch a skipped sentence or a wrong but valid word. Rough estimate for 300 pages: $0.20–0.50; to be measured in the pilot. Prices per 1M tokens: input $0.07, output $0.35, cache read $0.002.
