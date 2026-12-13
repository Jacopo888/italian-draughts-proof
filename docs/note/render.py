#!/usr/bin/env python3
"""Renders the technical note docs/note/italian-draughts-is-a-draw.md to PDF (A4).

    python docs/note/render.py [--chrome PATH] [--tmpdir DIR] [--keep-html]

Markdown -> standalone HTML with markdown-it-py (pure Python: `pip install markdown-it-py`),
then printed to PDF by headless Chrome or Chromium, with a fresh temporary profile
(--user-data-dir) that is deleted afterwards; then PyMuPDF (`pip install pymupdf`) stamps the page numbers and writes "source-sha256 <SHA-256 of the
Markdown source, CR LF -> LF>" in the PDF keywords; tools/pubblica/fai_pubblico.py publishes the PDF only
if that digest matches the Markdown file of the commit. Output: italian-draughts-is-a-draw.pdf next to the source.
"""
import argparse
import hashlib
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile

from markdown_it import MarkdownIt

QUI = os.path.dirname(os.path.abspath(__file__))
NOME = 'italian-draughts-is-a-draw'
CHROME = [
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
]

CSS = """
@page { size: A4; margin: 18mm 19mm 20mm 19mm; }
html { font-size: 9.6pt; }
body { font-family: Cambria, "Latin Modern Roman", Georgia, "Times New Roman", serif; line-height: 1.325;
       color: #000; background: #fff; margin: 0; text-align: justify; hyphens: auto; }
h1 { font-size: 15pt; line-height: 1.2; text-align: center; margin: 0 0 6pt 0; font-weight: bold; }
h1 + p { text-align: center; margin: 0 0 10pt 0; }
h2 { font-size: 11pt; margin: 11pt 0 3pt 0; break-after: avoid; }
p { margin: 0 0 5pt 0; }
ul, ol { margin: 0 0 5pt 0; padding-left: 15pt; }
li { margin: 0 0 2.5pt 0; }
blockquote { margin: 0 0 9pt 0; padding: 6pt 9pt; border: 0.6pt solid #000; }
blockquote p { margin: 0; }
code { font-family: Consolas, "DejaVu Sans Mono", monospace; font-size: 0.86em; overflow-wrap: anywhere; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 7pt 0; font-size: 8.6pt; line-height: 1.25;
        text-align: left; break-inside: avoid; }
th, td { border-top: 0.4pt solid #000; border-bottom: 0.4pt solid #000; padding: 2pt 4pt; vertical-align: top; }
th { font-weight: bold; }
td code { font-size: 0.9em; white-space: nowrap; }
a { color: #000; text-decoration: none; }
"""


def html_di(md_text):
    md = MarkdownIt('commonmark', {'typographer': False}).enable('table')
    corpo = md.render(md_text)
    titolo = md_text.split('\n', 1)[0].lstrip('# ').strip()
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">\n<title>%s</title>\n<style>%s</style>\n'
            '</head><body>\n%s</body></html>\n' % (html.escape(titolo), CSS, corpo))


def trova_chrome(scelto):
    for c in ([scelto] if scelto else []) + CHROME:
        if c and os.path.exists(c):
            return c
    for n in ('google-chrome', 'chromium', 'chromium-browser', 'chrome'):
        if shutil.which(n):
            return shutil.which(n)
    sys.exit('render.py: Chrome/Chromium not found; pass --chrome PATH')


def numera(pdf, impronta, autore):
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            sys.exit('render.py: PyMuPDF is needed (pip install pymupdf)')
    doc = fitz.open(pdf)
    meta = dict(doc.metadata)
    meta.update(author=autore, keywords='source-sha256 ' + impronta, creator='docs/note/render.py')
    doc.set_metadata({k: v for k, v in meta.items() if k in ('title', 'author', 'subject', 'keywords', 'creator',
                                                            'producer', 'creationDate', 'modDate')})
    n = doc.page_count
    for i, pagina in enumerate(doc, 1):
        r = pagina.rect
        testo = '%d / %d' % (i, n)
        w = fitz.get_text_length(testo, fontname='tiro', fontsize=8.5)
        pagina.insert_text(((r.width - w) / 2, r.height - 9 * 72 / 25.4), testo, fontname='tiro', fontsize=8.5)
    tmp = pdf + '.tmp'
    doc.save(tmp, garbage=3, deflate=True)
    doc.close()
    os.replace(tmp, pdf)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--chrome', help='path of the Chrome/Chromium executable')
    ap.add_argument('--tmpdir', help='folder for temporary files (default: the system temporary folder)')
    ap.add_argument('--keep-html', action='store_true', help='also write the intermediate HTML next to the PDF')
    a = ap.parse_args()
    with open(os.path.join(QUI, NOME + '.md'), 'rb') as f:
        sorgente = f.read().replace(b'\r\n', b'\n')
    impronta = hashlib.sha256(sorgente).hexdigest()
    pagina = html_di(sorgente.decode('utf-8'))
    pdf = os.path.join(QUI, NOME + '.pdf')
    chrome = trova_chrome(a.chrome)
    tmp = tempfile.mkdtemp(prefix='nota-', dir=a.tmpdir)
    try:
        h = os.path.join(tmp, NOME + '.html')
        with open(h, 'w', encoding='utf-8', newline='\n') as f:
            f.write(pagina)
        if a.keep_html:
            shutil.copy(h, os.path.join(QUI, NOME + '.html'))
        out = os.path.join(tmp, NOME + '.pdf')
        cmd = [chrome, '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
               '--disable-extensions', '--user-data-dir=' + os.path.join(tmp, 'profilo'),
               '--no-pdf-header-footer', '--print-to-pdf=' + out, 'file:///' + h.replace(os.sep, '/').lstrip('/')]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
        if not os.path.exists(out):
            sys.exit('render.py: Chrome wrote no PDF')
        shutil.copy(out, pdf)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    m = re.search(r'^\*\*([^*]+)\*\*', sorgente.decode('utf-8'), re.M)       # the author line of the note
    numera(pdf, impronta, m.group(1) if m else '')
    print('written', pdf, '(source-sha256 %s)' % impronta)


if __name__ == '__main__':
    main()
