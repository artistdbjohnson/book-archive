#!/usr/bin/env python3
"""Build the screenplay PDF for The Hills Above Allentown in standard screenplay format
(it is NOT trade-set): US Letter, Courier 12/12, margins left 1.5in / right 1in / top and bottom 1in,
sluglines in caps and bold, action flush left, character cues centered-ish (2.2in in), dialogue 1.0in in
and 3.5in wide, parentheticals 1.6in in, transitions flush right, page number top right from page 2
as "2.", unnumbered title page. Text comes from archive.js (same as the web reader).

Needs: reportlab. Usage: python3 scripts/build-teleplay-pdf.py
"""
import json, os, subprocess, textwrap
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_DIR = '/usr/share/fonts/truetype/liberation'
pdfmetrics.registerFont(TTFont('Mono', FONT_DIR + '/LiberationMono-Regular.ttf'))   # metric-compatible with Courier, embedded
pdfmetrics.registerFont(TTFont('Mono-Bold', FONT_DIR + '/LiberationMono-Bold.ttf'))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'pdfs/tvn-01-the-hills-above-allentown-teleplay.pdf')
BYLINE = 'Douglxss Burley Johnson / d.b.j.'
BOOK_ID = 'tvn-the-hills-above-allentown-screenplay'

JS = r"""
const fs=require('fs');const src=fs.readFileSync(process.argv[1],'utf8');
const s=src.indexOf('const BOOKS = [');const i=src.indexOf('\n];',s);
eval(src.slice(s,i+3).replace('const BOOKS','globalThis.BOOKS'));
const a=src.indexOf('const SLUG_RE'), z=src.indexOf('function pushListenBlock');
eval(src.slice(a,z).replace('const SLUG_RE','globalThis.SLUG_RE').replace(/function (\w+)\(/g,'globalThis.$1=function $1('));
const b=BOOKS.find(x=>x.id===process.argv[2]);
console.log(JSON.stringify({title:b.title,series:b.series,units:b.chapters.flatMap(c=>screenplayUnits(String(c.text||'').trim()))}));
"""
CH = 7.2          # Courier 12pt character width
LH = 12.0
LEFT, RIGHT, TOP, BOT = 108.0, 72.0, 72.0, 72.0
WIDTH = 60        # chars: 6.0in
LINES = int((792 - TOP - BOT) / LH)   # 54
X = dict(action=0, slug=0, cue=158, dialogue=72, paren=115, trans=0)
W = dict(action=60, slug=60, cue=36, dialogue=35, paren=25, trans=60)

def wrap(text, width):
    out = []
    for raw in text.split('\n'):
        out += textwrap.wrap(raw, width, break_long_words=False) or ['']
    return out

def blocks(units):
    bl = []
    for i, u in enumerate(units):
        k, t = u['kind'], u['text'].strip()
        if k == 'slug': t = t.upper()
        if k == 'cue': t = t.upper() if t == t.upper() else t
        lines = wrap(t, W[k])
        keep = k in ('slug', 'cue', 'paren')
        before = 0 if (k in ('paren', 'dialogue')) else 1
        bl.append(dict(kind=k, lines=lines, before=before, keep=keep))
    return bl

def main():
    data = json.loads(subprocess.check_output(['node', '-e', JS, os.path.join(ROOT, 'archive.js'), BOOK_ID]))
    bl = blocks(data['units'])
    c = canvas.Canvas(OUT, pagesize=letter)
    c.setTitle(data['title'] + ' (teleplay)'); c.setAuthor('Douglxss Burley Johnson')
    # title page (unnumbered)
    c.setFont('Mono', 12)
    cx = 612 / 2
    y = 792 - 3.2 * 72
    for txt, f in [((data['series'] or '').upper(), 'Mono'), ('', 'Mono'), (data['title'].upper(), 'Mono-Bold'), ('', 'Mono'), ('written by', 'Mono'), (BYLINE, 'Mono')]:
        c.setFont(f, 12); c.drawCentredString(cx, y, txt); y -= LH * 1.5
    c.showPage()
    page = 2; used = 0
    def header():
        c.setFont('Mono', 12); c.drawRightString(612 - RIGHT, 792 - 0.55 * 72, '%d.' % page)
    header()
    def emit(b, lines, first_on_page):
        nonlocal used, page
        before = 0 if first_on_page else b['before']
        used += before
        for ln in lines:
            y = 792 - TOP - (used + 1) * LH + 3
            c.setFont('Mono-Bold' if b['kind'] == 'slug' else ('Mono' if False else 'Mono'), 12)
            x = LEFT + X[b['kind']] if b['kind'] != 'trans' else (612 - RIGHT - len(ln) * CH)
            c.drawString(x, y, ln); used += 1
    def newpage():
        nonlocal used, page
        c.showPage(); page += 1; used = 0; header()
    i = 0
    while i < len(bl):
        b = bl[i]
        # group: a cue stays with its paren/first dialogue; a slug stays with the next block's first lines
        need = b['before'] + len(b['lines'])
        group_need = need
        if b['keep'] and i + 1 < len(bl):
            nx = bl[i + 1]
            group_need += min(len(nx['lines']), 2 if nx['kind'] in ('action', 'dialogue') else len(nx['lines']))
            if nx['keep'] and i + 2 < len(bl):
                group_need += min(len(bl[i + 2]['lines']), 2)
        first = used == 0
        if used + group_need > LINES and not first:
            newpage(); first = True
        remaining = LINES - used - (0 if first else b['before'])
        if len(b['lines']) <= remaining:
            emit(b, b['lines'], first)
        elif b['kind'] in ('action', 'dialogue') and remaining >= 4 and len(b['lines']) - remaining >= 2:
            emit(b, b['lines'][:remaining], first); newpage()
            rest = dict(b, lines=b['lines'][remaining:], before=0); emit(rest, rest['lines'], True)
        elif b['kind'] in ('action', 'dialogue') and remaining >= 3 and len(b['lines']) - (remaining - 1) >= 2:
            k = remaining - 1
            emit(b, b['lines'][:k], first); newpage()
            rest = dict(b, lines=b['lines'][k:], before=0); emit(rest, rest['lines'], True)
        else:
            newpage(); emit(b, b['lines'], True)
        i += 1
    c.showPage(); c.save()
    print('built', os.path.relpath(OUT, ROOT), 'pages', page)

if __name__ == '__main__':
    main()
