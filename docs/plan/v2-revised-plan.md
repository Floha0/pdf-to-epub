# Scanned PDF → EPUB: work plan (v2)

The first plan is in `docs/plan/v1-initial-plan.md`, the differences and the way back are in `docs/plan/changes.md`.

## 1. Program flow (Python, single command)
1. **Preparation:** PDF pages are turned into images; language tr/en.
2. **Two independent readings:** GLM-OCR locally, Muse Ember 1.1 via the API reads the same image. Ember does not see the GLM text.
3. **Automatic quality check:** The two readings are compared; divergence, missing/extra text, repetition and Hunspell check flag the page.
4. **Arbitration round:** Only flagged pages go again to Ember with both texts and the image (at most 2 times).
5. **Remaining problems:** The program does not stop; it uses the best text and writes the page into the report.
6. **Assembly, without AI:** Headers/footers, hyphenation, split paragraphs, chapters, EPUB.

## 2. Working modes
- `both` (default): GLM-OCR + Ember. `ember`: Ember only. `local`: GLM-OCR only; **no page goes to Meta.**
- Sending to Meta is turned off with a single setting; when it is off, the client is never even created.
- Every page is saved to disk, work resumes from where it left off; at the end a token and cost breakdown comes out.

## 3. Build order
1. Skeleton and data formats.
2. OCR clients, quality check, assembly/EPUB; then a review.
3. End-to-end test with a fake API.
4. The key is connected (`secret-tool`; it does not go into the repository).
5. Pilot: the three modes are compared on 10 pages each in Turkish and English; the default mode and thresholds are finalized accordingly.
6. Full book.
