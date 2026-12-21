"""Offline real-browser smoke using ONLY synthetic fixtures."""
from pathlib import Path
import sys,tempfile,os
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app'))
from builder import build_export,load_output,set_hero
from fixtures import make_export

with tempfile.TemporaryDirectory() as temp:
    root=Path(temp);html=build_export(make_export(root/'example.zip'),root/'result',progress=lambda _:None)
    data=load_output(html.parent);ride=next(a for a in data['activities'] if a['id']=='1001')
    set_hero(html.parent,[{'activityId':'1001','src':ride['photos'][0]['src']}])
    with sync_playwright() as p:
        opts={'headless':True}
        if os.name=='nt':opts['channel']='msedge'
        browser=p.chromium.launch(**opts)
        context=browser.new_context(offline=True,viewport={'width':1360,'height':1000})
        page=context.new_page();errors=[];remote=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('request',lambda r:remote.append(r.url) if r.url.startswith(('http:','https:')) else None)
        page.goto(html.as_uri())
        expect(page.locator('#personal-header img')).to_have_count(1)
        page.locator('#personal-header img').evaluate('el=>el.decode()')
        assert page.locator('#kpi-count').get_attribute('data-value')=='2'
        assert float(page.locator('#kpi-km').get_attribute('data-value'))==3.25
        assert 'Example' in page.locator('h1').inner_text()
        page.locator('#personal-header button').click()
        expect(page.locator('#detail')).to_be_visible()
        expect(page.locator('#detail-map .leaflet-overlay-pane path').first).to_be_attached()
        assert page.locator('#detail-title').inner_text()=='Example <ride>'
        assert page.locator('#detail-title script').count()==0
        page.locator('#detail-gallery button').click()
        expect(page.locator('#photo-viewer')).to_be_visible()
        page.locator('#photo-viewer img').evaluate('el=>el.decode()')
        page.keyboard.press('Escape')
        expect(page.locator('#photo-viewer')).not_to_be_visible()
        expect(page.locator('#detail')).to_be_visible()
        page.locator('#close-detail').click()
        page.locator('#personal-header button').click()
        expect(page.locator('#detail-map .leaflet-overlay-pane path').first).to_be_attached()
        page.set_viewport_size({'width':390,'height':844})
        assert page.locator('#detail').evaluate('el=>el.scrollWidth<=el.clientWidth+1')
        page.locator('#close-detail').click()
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.locator('#sport').select_option(label='Virtuální jízda')
        assert page.locator('#kpi-count').get_attribute('data-value')=='1'
        page.locator('#activity-table tbody tr').first.click()
        expect(page.locator('#detail')).to_be_visible()
        assert page.locator('#detail-map').count()==0
        assert not errors,errors
        assert not remote,remote
        browser.close()
print('PASS: synthetic export, photo choice, offline stats, GPS, gallery, dialogs, mobile; zero external requests')
