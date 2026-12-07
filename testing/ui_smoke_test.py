"""Opens every GeoGuard screen in a headless browser and reports app errors."""
import json, os, pathlib
from playwright.sync_api import sync_playwright
U = os.environ.get('GEOGUARD_UI_URL', 'http://127.0.0.1:5173').rstrip('/')
B = os.environ.get('GEOGUARD_URL', 'http://127.0.0.1:8000').rstrip('/')
OUT = pathlib.Path(__file__).resolve().parent / 'results'
res=[]
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':1440,'height':900})
    errs=[]
    pg.on('pageerror',lambda e: errs.append('pageerror: '+str(e)[:160]))
    pg.on('console',lambda m: errs.append('console: '+m.text[:160]) if m.type=='error' else None)
    pg.goto(U); pg.wait_for_timeout(1500)
    res.append(('Landing page', pg.locator('body').inner_text()[:60].replace('\n',' ')))
    for t in ['Log in','Login','Sign in','Sign In']:
        if pg.get_by_role('button',name=t).count(): pg.get_by_role('button',name=t).first.click(); break
    pg.wait_for_timeout(800)
    pg.fill('input[placeholder="Enter your username"]','admin'); pg.fill('input[type=password]','admin123'); pg.click('button[type=submit]'); pg.wait_for_timeout(2500)
    for tab in ['Live Map','Driver','Geofences','Bystander Alerts','Incidents','Admin']:
        n0=len(errs); btn=pg.get_by_role('button',name=tab).first
        btn.click(); pg.wait_for_timeout(1800)
        txt=pg.locator('main').inner_text() if pg.locator('main').count() else pg.locator('body').inner_text()
        new=[e for e in errs[n0:] if 'tile' not in e.lower() and 'arcgis' not in e.lower() and 'cartocdn' not in e.lower() and 'openstreetmap' not in e.lower() and 'ERR_' not in e]
        res.append((tab, f"rendered {len(txt)} chars; app errors: {len(new)}" + (f" {new[:2]}" if new else '')))
    pg2=b.new_page(); pg2.goto(B + '/alert/'); pg2.wait_for_timeout(1500)
    res.append(('Public alert page', pg2.locator('body').inner_text()[:80].replace('\n',' ')))
    b.close()
for r in res: print(' | '.join(r))
OUT.mkdir(exist_ok=True)
json.dump(res, open(OUT / 'ui_results.json', 'w'), indent=1)
