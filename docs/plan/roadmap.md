# Future work

The user's requests (2026-12-23). Not started yet.

## 1. A self-improving system
- The simplest form is a **word pool**: words and spellings (proper names, old spellings) that are not in the dictionary but occur in the book.
- Ideas:
  - Only words verified from the image should go into the pool; otherwise OCR errors would be learned as "correct".
  - A book-specific pool and a general pool should be separate; a word verified in several books should pass to the general one.
  - GLM-OCR's frequent mistakes (e.g. "ğ → g") should be counted; the selection of doubtful words should be adjusted accordingly.
  - Words the user corrects by hand should be recorded as the most reliable source.

## 2. A simple front end
- Lightweight; HTML + CSS, JS only where needed.
- It will run only locally, it will not be published (perhaps in the future).
- Ideas: PDF selection, mode and language setting, progress, cost; on a doubtful page, show the image and the text side by side and allow correction.

## 3. An additional ember agent that checks page order (if needed)
- Its task: take the printed numbers and kinds of all pages in a single request and find missing or duplicated scans.
- For now code does this (`numbering.py`: PDF page − printed number must stay constant).
- When it is needed: books where the code says "the numbers are irregular" (two-page scans, numbering that restarts).
- Estimated cost: about $0.002 per book.
