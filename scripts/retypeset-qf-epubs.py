#!/usr/bin/env python3
"""Re-typeset the Quantum Frontier EPUBs (First Water, Perimeter Sample) to the house
trade-book spec (/workspace/ba-theme/chapter-typography-spec.md), keeping the existing
cover, metadata and package, and taking the prose from archive.js so the EPUB and the
web reader never drift.

Usage: python3 scripts/retypeset-qf-epubs.py            (rewrites epub/*.epub in place)
Then:  java -jar epubcheck.jar epub/first-water.epub    (must be clean)
Not used for The Way (that EPUB has its own build in the manuscript repo).
"""
import json, re, subprocess, sys, zipfile, io, html, os, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BYLINE = 'Douglxss Burley Johnson / d.b.j.'
WORKS = {'qf-first-water': 'epub/first-water.epub', 'qf-perimeter-sample': 'epub/perimeter-sample.epub', 'qf-living-water': 'epub/living-water.epub'}

JS = r"""
const fs=require('fs');const src=fs.readFileSync(process.argv[1],'utf8');
const s=src.indexOf('const BOOKS = [');const i=src.indexOf('\n];',s);
eval(src.slice(s,i+3).replace('const BOOKS','globalThis.BOOKS'));
console.log(JSON.stringify(BOOKS.filter(b=>b.chapters&&process.argv.slice(2).includes(b.id)).map(b=>({id:b.id,title:b.title,chapters:b.chapters}))));
"""
CSS = """@charset "utf-8";
/* Trade typography, Kindle-safe: no body font-family, no px font sizes, no text color. */
body {
  margin: 0 5%;
  padding-top: 0.01em;
  line-height: 1.45;
  text-align: justify;
  hyphens: auto;
  -webkit-hyphens: auto;
  adobe-hyphenate: auto;
}
h1 {
  font-weight: normal;
  font-size: 1.25em;
  text-align: center;
  text-indent: 0;
  margin: 8em 0 1.6em;
  margin-top: 30%;
  page-break-before: always;
  break-before: page;
  page-break-after: avoid;
  break-after: avoid;
  hyphens: none;
  -webkit-hyphens: none;
  adobe-hyphenate: none;
}
p {
  margin: 0;
  text-indent: 1.3em;
  text-align: justify;
  hyphens: auto;
  -webkit-hyphens: auto;
  adobe-hyphenate: auto;
  orphans: 2;
  widows: 2;
}
p.first { text-indent: 0; }
p.brk {
  text-indent: 0;
  text-align: center;
  margin: 1.1em 0;
  hyphens: none;
  -webkit-hyphens: none;
  adobe-hyphenate: none;
}
div.title { text-align: center; margin-top: 28%; }
div.title p, div.title h1 { text-indent: 0; text-align: center; margin: 0; page-break-before: auto; break-before: auto; }
div.title p.series { font-size: 0.8em; letter-spacing: 0.2em; margin-bottom: 2em; }
div.title h1 { font-size: 1.4em; letter-spacing: 0.12em; margin-bottom: 1.2em; }
div.title p.by { margin: 0.4em 0; }
body.cover { margin: 0; padding: 0; text-align: center; }
div.cv { margin: 0; padding: 0; height: 100%; text-align: center; }
div.cv img { height: 100%; max-width: 100%; }
nav#toc ol { line-height: 1.7; }
"""
BRK = re.compile(r'^(?:(?:\*\s*){3,}|-{3,}|_{3,}|#|\u2042|~)$')

def esc(s):
    return html.escape(s, quote=False).replace("'", '&#x27;')

def chapter_xhtml(label, text):
    blocks = [b.strip() for b in re.split(r'\n\n+', text.strip()) if b.strip()]
    if blocks and re.sub(r'\s+', ' ', blocks[0]).lower() == label.lower():
        blocks.pop(0)  # heading is set once
    out, flush = [], True
    for b in blocks:
        if BRK.match(b):
            out.append('<p class="brk">* * *</p>'); flush = True; continue
        out.append('<p%s>%s</p>' % (' class="first"' if flush else '', esc(b).replace('\n', '<br/>')))
        flush = False
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="en" lang="en">\n'
            '<head><meta charset="utf-8"/><title>%s</title><link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
            '<body>\n<section epub:type="chapter" id="ch1"><h1>%s</h1>\n%s\n</section>\n</body>\n</html>\n'
            % (esc(label), esc(label), '\n'.join(out)))

def main():
    books = json.loads(subprocess.check_output(['node', '-e', JS, os.path.join(ROOT, 'archive.js')] + list(WORKS)))
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    for b in books:
        path = os.path.join(ROOT, WORKS[b['id']])
        zin = zipfile.ZipFile(path)
        files = {n: zin.read(n) for n in zin.namelist()}
        order = zin.namelist()
        ch = b['chapters'][0]
        files['OEBPS/c1.xhtml'] = chapter_xhtml(ch['label'], ch['text']).encode('utf8')
        files['OEBPS/style.css'] = CSS.encode('utf8')
        t = files['OEBPS/title.xhtml'].decode('utf8')
        t = re.sub(r'<p>Douglxss Burley Johnson</p>', '<p class="by">%s</p>' % BYLINE, t)
        files['OEBPS/title.xhtml'] = t.encode('utf8')
        # the table of contents starts at Chapter One (cover and title page stay in the spine and landmarks)
        nav = files['OEBPS/nav.xhtml'].decode('utf8')
        nav = re.sub(r'<li><a href="cover\.xhtml">Cover</a></li><li><a href="title\.xhtml">[^<]*</a></li>', '', nav)
        files['OEBPS/nav.xhtml'] = nav.encode('utf8')
        opf = files['OEBPS/content.opf'].decode('utf8')
        opf = re.sub(r'(<meta property="dcterms:modified">)[^<]*', r'\g<1>' + now, opf)
        files['OEBPS/content.opf'] = opf.encode('utf8')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as zout:
            zout.writestr(zipfile.ZipInfo('mimetype'), files['mimetype'], zipfile.ZIP_STORED)
            for n in order:
                if n == 'mimetype': continue
                zout.writestr(n, files[n], zipfile.ZIP_DEFLATED)
        open(path, 'wb').write(buf.getvalue())
        print('rewrote', WORKS[b['id']], len(buf.getvalue()))

if __name__ == '__main__':
    main()
