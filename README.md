# pdf2epub

**English** | [Türkçe](README.tr.md)

Converts scanned Turkish and English book PDFs to EPUB. One command does the whole book, unattended.

1. Two models read every page independently of each other: GLM-OCR locally, Muse Ember 1.1 via the API.
2. The two readings and the dictionary are compared in software. For words that stay in doubt, Ember is asked again with the page image; a whole page is read again only if something major is wrong.
3. Cover and picture pages are added as images; blank and table-of-contents pages are skipped. The printed page numbers reveal missing or duplicated scans.
4. Paragraphs, chapters and the table of contents are put together without AI.

A page that cannot be resolved does not stop the run: the best text is used and the page is listed in the report.

## Before you start

- In the default mode (`both`) a picture of every processed page is sent to Meta. Reviewing a book with Ember sends its pages too, also for a book made in `local` mode. Only `local` mode without review keeps everything on the computer.
- Ember is paid. Prices are written in `src/pdf2epub/config.py`. The costs shown are estimates; Meta's bill is the one that counts.
- Convert only books that you may copy and send to a third party.
- The command line and the reports on disk are in Turkish. The web page has an English switch.

## Installation

Clone the repository and enter it:

```sh
git clone https://github.com/Floha0/pdf-to-epub.git && cd pdf-to-epub
```

You need Python 3.12 or newer and these packages:

- Arch/CachyOS: `sudo pacman -S poppler hunspell hunspell-en_us libsecret ollama` (use `ollama-cuda` instead of `ollama` for an NVIDIA card)
- Debian/Ubuntu: `sudo apt install poppler-utils hunspell hunspell-en-us libsecret-tools python3-venv`, and Ollama from https://ollama.com/download

Only Arch/CachyOS has been tested.

Ollama must be running before the model is downloaded (`sudo systemctl start ollama`). It is not needed for `--mode ember`.

For users:

```sh
python3 -m venv .venv && .venv/bin/pip install .
ollama pull glm-ocr
```

For developers:

```sh
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
ollama pull glm-ocr
git config core.hooksPath .githooks   # blocks commits that contain a key or a book file
```

Turkish dictionary (LibreOffice). The subshell keeps the terminal in the project folder:

```sh
mkdir -p ~/.local/share/hunspell && ( cd ~/.local/share/hunspell && \
  curl -fLO https://raw.githubusercontent.com/LibreOffice/dictionaries/master/tr_TR/tr_TR.aff && \
  curl -fLO https://raw.githubusercontent.com/LibreOffice/dictionaries/master/tr_TR/tr_TR.dic )
```

## API key

A key for Meta's Model API (api.meta.ai) is needed for `both` and `ember`. It can be given in one of three ways:

- In the system keyring, which needs a running keyring service such as GNOME Keyring or KWallet. This command asks for it without showing it on the screen:

  ```sh
  secret-tool store --label="pdf2epub ember" service pdf2epub account ember
  ```

- On the web page (see below).
- Without a keyring, in the environment variable `PDF2EPUB_EMBER_KEY`.

## Web interface

```sh
.venv/bin/pdf2epub-web
```

It opens in the browser through a link with an access key, which the terminal prints as well. The browser remembers the key, so after the first time `http://127.0.0.1:8765` is enough; another browser needs the link. Do not share the link.

The page can only be reached from this computer, and it can be switched between Turkish and English and between a light and a dark theme. Here you choose a PDF and the settings, see the estimated cost and time, set a spending limit (three times the estimate unless you change it), follow the progress and the cost, download the EPUB and have it reviewed by Ember. "Find and replace" changes a word in the whole book and lists name suffixes that are spelled in different ways; it uses no AI and costs nothing. Uploaded PDFs are kept in `books/pdf/`, EPUBs in `books/epub/`. Press Ctrl+C in the terminal to stop it.

## Usage

```sh
.venv/bin/pdf2epub book.pdf --lang tr --title "Book" --author "Author"
```

`book.pdf` is looked up in `books/pdf/` (a full path works too); the result is `books/epub/book.epub`.

| `--mode` | Reader | Do pages go to Meta? |
|---|---|---|
| `both` (default) | GLM-OCR + Ember | yes |
| `ember` | Ember only | yes |
| `local` | GLM-OCR only (noticeably more errors in Turkish) | no |

Use `--pages 1-10` for a trial and `--max-cost 0.50` to limit spending. Requests in progress count too, so the program may stop a little below the limit.
The same command resumes an interrupted run. Pages, the report and the token and cost breakdown are under `work/`.

## Tests

```sh
.venv/bin/python -m pytest
```

## License

MIT. See [LICENSE](LICENSE).
