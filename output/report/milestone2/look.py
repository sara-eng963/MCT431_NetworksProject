"""Render one or more SVG/HTML files to PNG for checking: look.py out.png file..."""
import sys, pathlib
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(channel='msedge'); g = b.new_page(viewport=dict(width=1000, height=700), device_scale_factor=1.3)
    here = pathlib.Path(__file__).parent
    g.goto(here.as_uri() + '/fonts/'); f = here / '_look.html'
    f.write_text('<body style="margin:10px;background:#f8fbf7">' + ''.join(f'<img src="img/{n}" style="width:100%;display:block;margin-bottom:22px">' for n in sys.argv[2:]), encoding='utf-8')
    g.goto(f.as_uri()); g.screenshot(path=sys.argv[1], full_page=True); b.close(); f.unlink()
