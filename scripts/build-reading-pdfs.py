#!/usr/bin/env python3
"""Build the 6x9 trade-formatted reading PDFs for the open TVN works that have no cover:
The Hills Above Allentown (story), the After the Story companion study, and The Helmet.

Prose comes from archive.js (same text as the web reader). Typography matches
/workspace/ba-theme/chapter-typography-spec.md and The Way's reading PDF: 6x9 in,
Times New Roman 11/14, justified and hyphenated, 1.3em first-line indent, first paragraph
flush, heading dropped about a quarter of the way down, running head "d.b.j. / Title",
page numbers, no running head on the opening page.

The screenplay PDF is NOT built here (it keeps its own screenplay format; see
scripts/build-teleplay-pdf.py). The Way's PDF has its own build in the manuscript repo.

Needs: python-docx and LibreOffice (soffice) with the en-US hyphenation dictionary (LibreOffice hyphenates; no soft hyphens are inserted).  Usage: python3 scripts/build-reading-pdfs.py
"""
import json, os, re, subprocess, sys, tempfile, shutil
from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BYLINE = 'Douglxss Burley Johnson / d.b.j.'
FONT = 'Times New Roman'
BODY = Pt(11); LEADING = Pt(14); INDENT = Pt(14.3); HF = Pt(9)
DROP = Inches(1.9)   # 9 in page: heading about a quarter down

WORKS = [
    dict(id='tvn-the-hills-above-allentown', out='pdfs/tvn-01-the-hills-above-allentown.pdf', head='The Hills Above Allentown', kind='story'),
    dict(id='tvn-the-helmet-at-bake-oven-knob', out='pdfs/tvn-the-helmet-at-bake-oven-knob.pdf', head='The Helmet', kind='story'),
    dict(id='tvn-the-hills-above-allentown-study', out='pdfs/tvn-01-the-hills-above-allentown-study.pdf', head='After the Story', kind='article',
         companion=('A companion study to ', 'The Hills Above Allentown')),
]
ITALIC = ["A New Kind of Apologist: Adopting Fresh Strategies, Addressing the Latest Issues, Engaging the Culture",
          "I Don't Have Enough Faith to Be an Atheist", "Can Science Explain Everything?", "The Bible Handbook of Difficult Verses",
          "More Than a Carpenter", "A New Kind of Apologist", "Bible Handbook"]
ITAL_RE = re.compile('(' + '|'.join(re.escape(x) for x in ITALIC) + ')')
BRK = re.compile(r'^(?:(?:\*\s*){3,}|-{3,}|_{3,}|#|\u2042|~)$')
JS = r"""
const fs=require('fs');const src=fs.readFileSync(process.argv[1],'utf8');
const s=src.indexOf('const BOOKS = [');const i=src.indexOf('\n];',s);
eval(src.slice(s,i+3).replace('const BOOKS','globalThis.BOOKS'));
console.log(JSON.stringify(BOOKS.filter(b=>b.chapters&&process.argv.slice(2).includes(b.id)).map(b=>({id:b.id,title:b.title,chapters:b.chapters}))));
"""

def font(run, size, bold=False, italic=False):
    run.font.name = FONT; run.font.size = size; run.bold = bold; run.italic = italic
    rPr = run._r.get_or_add_rPr(); rf = rPr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts'); rPr.append(rf)
    for a in ('w:ascii', 'w:hAnsi', 'w:cs', 'w:eastAsia'): rf.set(qn(a), FONT)

def field(run):
    f1 = OxmlElement('w:fldChar'); f1.set(qn('w:fldCharType'), 'begin')
    it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = ' PAGE '
    f2 = OxmlElement('w:fldChar'); f2.set(qn('w:fldCharType'), 'end')
    run._r.append(f1); run._r.append(it); run._r.append(f2)

def clear(p):
    p.text = ''
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.SINGLE; pf.space_before = Pt(0); pf.space_after = Pt(0); pf.first_line_indent = Inches(0)

def hyph_settings(doc):
    st = doc.settings.element
    def ensure(tag, attrs=None):
        el = st.find(qn(tag))
        if el is None:
            el = OxmlElement(tag); st.append(el)
        for k, v in (attrs or {}).items(): el.set(qn(k), v)
    ensure('w:autoHyphenation'); ensure('w:doNotHyphenateCaps', {'w:val': 'false'})
    ensure('w:consecutiveHyphenLimit', {'w:val': '3'}); ensure('w:hyphenationZone', {'w:val': '360'})
    rPr = doc.styles['Normal'].element.find(qn('w:rPr'))
    if rPr is None:
        rPr = OxmlElement('w:rPr'); doc.styles['Normal'].element.append(rPr)
    lang = rPr.find(qn('w:lang'))
    if lang is None:
        lang = OxmlElement('w:lang'); rPr.append(lang)
    for a in ('w:val', 'w:eastAsia', 'w:bidi'): lang.set(qn(a), 'en-US')

def page_setup(sec):
    sec.page_width = Inches(6); sec.page_height = Inches(9)
    sec.left_margin = sec.right_margin = Inches(0.7)
    sec.top_margin = sec.bottom_margin = Inches(0.75)
    sec.header_distance = sec.footer_distance = Inches(0.4)

def headers(sec, head):
    sec.different_first_page_header_footer = True
    for part in (sec.header, sec.footer, sec.first_page_header, sec.first_page_footer): part.is_linked_to_previous = False
    clear(sec.first_page_header.paragraphs[0])
    fp = sec.first_page_footer.paragraphs[0]; clear(fp); fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run(); font(r, HF); field(r)
    hp = sec.header.paragraphs[0]; clear(hp); hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font(hp.add_run('d.b.j. / ' + head), HF)
    fp = sec.footer.paragraphs[0]; clear(fp); fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run(); font(r, HF); field(r)

def no_hyphen(p):
    el = OxmlElement('w:suppressAutoHyphens'); el.set(qn('w:val'), 'true'); p._p.get_or_add_pPr().append(el)

def keep_next(p):
    p._p.get_or_add_pPr().append(OxmlElement('w:keepNext'))

def add_runs(p, text, size, hyphen=True, italic_all=False, bold=False):
    parts = ITAL_RE.split(text) if ITAL_RE.search(text) else [text]
    for i, part in enumerate(parts):
        if not part: continue
        it = italic_all or (i % 2 == 1 and ITAL_RE.fullmatch(part) is not None)
        font(p.add_run(part), size, bold=bold, italic=it)

def para(doc, text, *, first=False, align='justify', size=BODY, before=Pt(0), after=Pt(0), hyphen=True,
         italic=False, bold=False, hanging=False, left=None, keep=False):
    p = doc.add_paragraph()
    p.alignment = {'justify': WD_ALIGN_PARAGRAPH.JUSTIFY, 'center': WD_ALIGN_PARAGRAPH.CENTER, 'left': WD_ALIGN_PARAGRAPH.LEFT}[align]
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = LEADING if size == BODY else Pt(size.pt * 1.3)
    pf.space_before = before; pf.space_after = after
    if hanging:
        pf.left_indent = INDENT; pf.first_line_indent = -INDENT
    else:
        pf.first_line_indent = Inches(0) if (first or align != 'justify') else INDENT
    if not hyphen: no_hyphen(p)
    if keep: keep_next(p)
    add_runs(p, text, size, hyphen=hyphen and align == 'justify', italic_all=italic, bold=bold)
    return p

def spacer(doc, height):
    """Chapter drop. LibreOffice ignores space-before on the first paragraph of a page, so use an exact-height empty paragraph."""
    p = doc.add_paragraph(); pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY; pf.line_spacing = height
    pf.space_before = Pt(0); pf.space_after = Pt(0); keep_next(p)
    font(p.add_run(''), Pt(1))

def blocks_of(label, text):
    bl = [b.strip() for b in re.split(r'\n\n+', text.strip()) if b.strip()]
    if bl and re.sub(r'\s+', ' ', bl[0]).lower() == label.lower(): bl.pop(0)
    return bl

def build(work, book, docx_path):
    doc = Document(); hyph_settings(doc)
    st = doc.styles['Normal']; st.font.name = FONT; st.font.size = BODY
    st.element.rPr.rFonts.set(qn('w:eastAsia'), FONT)
    pf = st.paragraph_format; pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY; pf.line_spacing = LEADING
    pf.space_before = Pt(0); pf.space_after = Pt(0)
    sec = doc.sections[0]; page_setup(sec); headers(sec, work['head'])
    chs = book['chapters']
    if work['kind'] == 'story':
        spacer(doc, DROP)
        para(doc, chs[0]['label'], align='center', size=Pt(14), hyphen=False, after=Pt(8), keep=True)
        para(doc, BYLINE, align='center', size=Pt(10), hyphen=False, after=Pt(26), keep=True)
        flush = True
        for b in blocks_of(chs[0]['label'], chs[0]['text']):
            if BRK.match(b):
                para(doc, '* * *', align='center', hyphen=False, before=Pt(14), after=Pt(14)); flush = True; continue
            para(doc, b, first=flush); flush = False
    else:
        spacer(doc, Inches(1.3))
        para(doc, book['title'], align='center', size=Pt(14), hyphen=False, after=Pt(8), bold=True, keep=True)
        para(doc, BYLINE, align='center', size=Pt(10), hyphen=False, after=Pt(4), keep=True)
        c0, c1 = work['companion']
        p = para(doc, c0, align='center', size=Pt(10), hyphen=False, after=Pt(10), keep=True)
        font(p.add_run(c1), Pt(10), italic=True)
        for n, ch in enumerate(chs):
            para(doc, ch['label'], align='center', size=Pt(12), hyphen=False, before=Pt(22 if n else 18), after=Pt(10), bold=True, keep=True)
            ref = ch['label'].strip().lower() == 'works cited'
            flush = True
            for b in blocks_of(ch['label'], ch['text']):
                if ref:
                    para(doc, b, align='left', hanging=True, hyphen=False, before=Pt(0), after=Pt(6))
                elif re.match(r'^\d+\.\s', b):
                    para(doc, b, align='left', first=True, after=Pt(6), hyphen=True); flush = False
                else:
                    para(doc, b, first=flush); flush = False
    cp = doc.core_properties; cp.author = 'Douglxss Burley Johnson'; cp.title = book['title']; cp.comments = ''
    doc.save(docx_path)

def main():
    books = {b['id']: b for b in json.loads(subprocess.check_output(['node', '-e', JS, os.path.join(ROOT, 'archive.js')] + [w['id'] for w in WORKS]))}
    tmp = tempfile.mkdtemp(prefix='ba-pdf-')
    for w in WORKS:
        base = os.path.join(tmp, os.path.basename(w['out']).replace('.pdf', '.docx'))
        build(w, books[w['id']], base)
        subprocess.run(['soffice', '--headless', '--convert-to', 'pdf', '--outdir', tmp, base], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.copyfile(base.replace('.docx', '.pdf'), os.path.join(ROOT, w['out']))
        print('built', w['out'])
    shutil.rmtree(tmp, ignore_errors=True)

if __name__ == '__main__':
    main()
