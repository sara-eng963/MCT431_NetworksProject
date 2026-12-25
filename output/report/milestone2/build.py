"""Build the report: HTML, then PDF with Edge. The second pass fills in the page numbers of the contents."""
import re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE), *sys.argv[1:2]]
import pymupdf as fitz
from playwright.sync_api import sync_playwright
import content, diagrams
OUT = HERE.parent / 'MCT431_Milestone2_Report.pdf'
num, toc, body, n = {}, [], [], dict(s=0, h=0, f=0, t=0)
app = False
PAGE = {'summary', 'checklist', 'system', 'production', 'results', 'wire', 'bonus', 'appendix'}
def S(k, t):
    global app
    if k == 'appendix': app = True; lab = 'A'; t = t.replace('Appendix: ', '').capitalize()
    else: n['s'] += 1; lab = str(n['s'])
    n['h'] = 0; num['sec:' + k] = lab; toc.append((1, lab, t, 'sec-' + k))
    body.append(f'<h1 id="sec-{k}"{' class="page"' if k in PAGE else ''}><span>{lab}</span>{t}</h1>')
def H(k, t, ul=None, ol=None, pre=None):
    if t:
        n['h'] += 1; lab = f"{n['s']}.{n['h']}"; num['sec:' + k] = lab; toc.append((2, lab, t, 'sec-' + k)); body.append(f'<h2 id="sec-{k}"><span>{lab}</span>{t}</h2>')
    for tag, v in (('ul', ul), ('ol', ol)):
        if v: body.append(f'<{tag}>' + ''.join(f'<li>{x}</li>' for x in v) + f'</{tag}>')
    if pre: body.append(f'<pre>{pre}</pre>')
def P(t): body.append(f'<p>{t}</p>')
def F(k, html, cap):
    n['f'] += 1; num['fig:' + k] = f"Figure {n['f']}"; body.append(f'<figure id="fig-{k}"><div class="plate">{html}</div><figcaption><b>Figure {n["f"]}.</b> {cap}</figcaption></figure>')
def T(k, head, rows, cap, w=None, cls=''):
    n['t'] += 1; num['tab:' + k] = f"Table {n['t']}"; cols = '<colgroup>' + ''.join(f'<col style="width:{x}%">' for x in w) + '</colgroup>' if w else ''
    short = 'keep' if len(rows) <= 13 else ''
    body.append(f'<div class="table {short}" id="tab-{k}"><div class="cap"><b>Table {n["t"]}.</b> {cap}</div><table class="{cls}">{cols}<thead><tr>' + ''.join(f'<th>{x}</th>' for x in head) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{x}</td>' for x in r) + '</tr>' for r in rows) + '</tbody></table></div>')
content.write(S, F, T, P, H)
def ref(m):
    kind, key = m[1].split(':'); return f'<a href="#{kind}-{key}">{num[m[1]]}</a>'
main = re.sub(r'\{((?:sec|fig|tab):[\w-]+)\}', ref, '\n'.join(body))
TEAM = [('Sara Ahmed Abdelrahman', '23P0307'), ('Omar Mohamed El-Abd', '23P0037'), ('Ali Wael Ali', '23P0324'), ('Malak Ahmed Hassan', '23P0130'), ('Kareem Ahmed Salah Aldeen', '23P0162')]
CSS = '''
@font-face{font-family:Barlow;font-weight:400;src:url(fonts/barlow-400.ttf)}@font-face{font-family:Barlow;font-weight:500;src:url(fonts/barlow-500.ttf)}@font-face{font-family:Barlow;font-weight:600;src:url(fonts/barlow-600.ttf)}@font-face{font-family:'Barlow Condensed';font-weight:600;src:url(fonts/barlow-condensed-600.ttf)}
@page{size:A4;margin:19mm 18mm 20mm;background:#f8fbf7;@bottom-left{content:"MCT431 Milestone 2, Team 13";font:400 8.5pt Barlow;color:#4b645f}@bottom-right{content:counter(page);font:600 11pt 'Barlow Condensed';color:#245049}}
@page cover{margin:0;background:#245049;@bottom-left{content:none}@bottom-right{content:none}}
*{box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}body{margin:0;font:400 10.3pt/1.5 Barlow;color:#17312d}a{color:inherit;text-decoration:none}b{font-weight:600}
p{margin:0 0 9pt;orphans:3;widows:3}ul,ol{margin:0 0 10pt;padding-left:17pt}li{margin-bottom:4pt}li::marker{color:#245049;font-weight:600}
h1{font:600 25pt/1.1 'Barlow Condensed';margin:0 0 13pt;padding-bottom:7pt;border-bottom:2pt solid #245049;break-after:avoid}h1.page{break-before:page}h1:not(.page){margin-top:26pt}h1 span{display:inline-block;min-width:30pt;padding-right:8pt;color:#2f8f4e}
h2{font:600 15.5pt/1.2 'Barlow Condensed';margin:17pt 0 6pt;break-after:avoid}h2 span{display:inline-block;padding-right:8pt;color:#2f8f4e}
figure{margin:9pt 0 13pt;break-inside:avoid}.plate{border:.8pt solid #c3d3c8;border-radius:5pt;padding:8pt;background:#fff}.plate:has(.ws),.plate:has(.ui){padding:0;overflow:hidden}.plate>*{display:block;width:100%}.ui{object-fit:cover;object-position:top}
.dia{font-family:Barlow}figcaption,.cap{font-size:9pt;line-height:1.4;color:#4b645f}figcaption{margin-top:5pt}figcaption b,.cap b{color:#17312d}.cap{margin-bottom:4pt;break-after:avoid}
.table{margin:9pt 0 14pt}.keep{break-inside:avoid}table{width:100%;border-collapse:collapse;font-size:9.2pt;line-height:1.35}th{background:#245049;color:#fff;font-weight:500;text-align:left;padding:4.5pt 6pt}td{padding:4pt 6pt;border-bottom:.6pt solid #c3d3c8;vertical-align:top;overflow-wrap:anywhere}tr{break-inside:avoid}tbody tr:nth-child(even){background:#eef4ee}td:first-child{font-weight:500}
.num td:not(:first-child),.num th:not(:first-child){text-align:right;font-variant-numeric:tabular-nums}.num th{vertical-align:bottom;line-height:1.2}.wide td:first-child{white-space:nowrap}.small{font-size:7.7pt}.small td,.small th{padding:2.6pt 3pt}.small td:nth-child(3),.small th:nth-child(3){text-align:left}
code{font:400 .92em Consolas,monospace;overflow-wrap:anywhere}pre{font:400 8pt/1.55 Consolas,monospace;background:#17312d;color:#e6eee6;padding:9pt 11pt;border-radius:5pt;white-space:pre-wrap;overflow-wrap:anywhere;break-inside:avoid;margin:0 0 10pt}
.cover{page:cover;height:296.6mm;position:relative;overflow:hidden;background:repeating-linear-gradient(#245049 0 11.6mm,#1b403a 11.6mm 12.2mm,#2f6159 12.2mm 12.6mm);break-after:page}
.cover .floor{position:absolute;left:0;top:126mm;width:100%}.cover .hz{position:absolute;left:0;right:0;bottom:0;height:9mm;background:repeating-linear-gradient(-45deg,#f2b70c 0 7mm,#173733 7mm 14mm)}
.card{position:absolute;left:18mm;right:18mm;top:22mm;background:#f8fbf7;border-radius:3mm;padding:12mm 13mm 11mm}.card .c{font-size:12.5pt;color:#4b645f}.card .t{font:600 45pt/1.02 'Barlow Condensed';margin:4mm 0 4mm}.card .m{font-size:14.5pt;line-height:1.4}
.team{position:absolute;left:18mm;right:18mm;bottom:22mm;color:#fff}.team h3{font:600 20pt 'Barlow Condensed';margin:0 0 2.5mm}.team div{display:flex;justify-content:space-between;font-size:13pt;padding:1.75mm 0;border-top:.3mm solid #7f9691;background:#245049}.team div span:last-child{font-weight:500;font-variant-numeric:tabular-nums}
.toc h1{margin-top:0;margin-bottom:6pt}.toc a{display:flex;align-items:baseline;gap:6pt}.toc .l1{font:600 13pt 'Barlow Condensed';margin-top:3.6pt;line-height:1.1}.toc .l2{font-size:9.2pt;line-height:1.3;padding-left:20pt;color:#4b645f}.toc a span:nth-child(1){min-width:20pt;color:#2f8f4e}.toc i{flex:1;border-bottom:.6pt dotted #7f9691}
'''
def html(pages):
    cover = f'''<section class="cover"><div class="card"><div class="c">MCT431 Industrial Networks, Fall 2026</div><div class="t">Production and Inspection Network</div><div class="m">Project report, Milestone 2 and bonus features<br>24 December 2026</div></div>{diagrams.cover_line()}<div class="team"><h3>Team 13</h3>{''.join(f'<div><span>{a}</span><span>{b}</span></div>' for a, b in TEAM)}</div><div class="hz"></div></section>'''
    contents = '<section class="toc"><h1>Contents</h1>' + ''.join(f'<a class="l{l}" href="#{i}"><span>{a}</span><span>{t}</span><i></i><span>{pages.get(i, "")}</span></a>' for l, a, t, i in toc) + '</section>'
    return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>MCT431 Milestone 2 report, Team 13</title><style>{CSS}</style></head><body>{cover}{contents}<main>{main}</main></body></html>'
with sync_playwright() as p:
    b = p.chromium.launch(channel='msedge'); g = b.new_page(); f = HERE / 'report.html'; pages = {}
    for _ in range(2):
        f.write_text(html(pages), encoding='utf-8'); g.goto(f.as_uri()); g.evaluate('document.fonts.ready')
        bad = g.evaluate("[...document.images].filter(i=>!i.naturalWidth).map(i=>i.src)"); assert not bad, bad
        g.pdf(path=str(OUT), prefer_css_page_size=True, print_background=True, outline=True, tagged=True)
        d = fitz.open(OUT); names = d.resolve_names(); pages = {i: names[i]['page'] + 1 for *_, i in toc if i in names}
    b.close()
print(len(d), 'pages', OUT.stat().st_size // 1024, 'KB', n, 'missing', [i for *_, i in toc if i not in pages])
