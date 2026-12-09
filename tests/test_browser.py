"""End-to-end Chromium tests with an isolated SQLite file and two browser identities."""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
from unittest.mock import patch
from encounter_fixture import encounter_fixture
try:
    from playwright.sync_api import sync_playwright,expect
except ImportError:
    sync_playwright=None

@unittest.skipUnless(sync_playwright,'Install requirements-test.lock to run browser scenarios')
class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw=sync_playwright().start()
        try:
            cls.chrome=cls.pw.chromium.launch(executable_path=os.environ.get('BTT_CHROMIUM') or (None if Path(cls.pw.chromium.executable_path).is_file() else shutil.which('chromium')),headless=True,args=['--no-sandbox'])
        except Exception as ex:
            cls.pw.stop()
            if os.environ.get('BTT_REQUIRE_BROWSER')=='1':raise
            raise unittest.SkipTest('Chromium could not launch. Install it with python -m playwright install chromium, or set BTT_CHROMIUM.') from ex
        cls.temp=tempfile.TemporaryDirectory();cls.old=server.DB
        server.DB=Path(cls.temp.name)/'browser.sqlite';server.init()
        cls.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
        cls.url=f'http://127.0.0.1:{cls.http.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.chrome.close();cls.pw.stop();cls.http.shutdown();cls.http.server_close();cls.thread.join();server.DB=cls.old;cls.temp.cleanup()
    def setUp(self):
        self.ctx=self.chrome.new_context(viewport={'width':1440,'height':920});self.p=self.ctx.new_page();self.errors=[];self.p.on('pageerror',lambda ex:self.errors.append(str(ex)))
        if self._testMethodName in ('test_A01_A02_A13_A19_gestures_and_sync','test_A30_walkthrough'):
            with patch.object(server,'initial',encounter_fixture):
                self.p.goto(self.url);expect(self.p.get_by_role('heading',name='Briarwatch Ruins')).to_be_visible()
        else:
            self.p.goto(self.url);expect(self.p.get_by_role('heading',name='Briarwatch Ruins')).to_be_visible()
    def tearDown(self):
        self.ctx.close();self.assertEqual(self.errors,[])
    def state(self):
        return self.p.request.get(self.url+'/api/state').json()
    def button(self,name):
        return self.p.get_by_role('button',name=name,exact=True).last
    def token(self,name):
        return self.p.locator('.token[aria-label="'+name+'"]')
    def test_A01_A02_A13_A19_gestures_and_sync(self):
        p=self.p;other=self.ctx.new_page();other.goto(self.url)
        mara=self.token('Mara Voss');mage=self.token('Ilyan Ash')
        mara.hover();p.keyboard.press('t');expect(p.locator('.map-bottom')).to_contain_text('1 targeted')
        mage.hover();p.keyboard.press('Shift+t');expect(p.locator('.map-bottom')).to_contain_text('2 targeted')
        mara.hover();p.keyboard.press('Shift+t');expect(p.locator('.map-bottom')).to_contain_text('1 targeted')
        mara.click();expect(self.button('Token HUD')).to_be_visible()
        self.button('Token HUD').click();self.button('prone').click();expect(p.locator('#modal-body .chip.on')).to_contain_text('prone')
        self.button('Close dialog').click();p.locator('#chat-input').fill('t');self.assertEqual(len(self.state()['targets']),1)
        mara.dblclick(modifiers=['Shift']);expect(p.locator('#modal-title')).to_have_text('Mara Voss');self.button('Close dialog').click()
        mara.dblclick();expect(p.locator('#modal-title')).to_have_text('Token settings');p.locator('input[name="size"]').fill('2');self.button('Save changes').click();expect(p.locator('dialog')).not_to_be_visible()
        old=mara.bounding_box();p.mouse.move(old['x']+old['width']/2,old['y']+old['height']/2);p.mouse.down();p.mouse.move(old['x']+old['width']/2+55,old['y']+old['height']/2+15,steps=8);p.mouse.up()
        p.wait_for_timeout(500);p.reload();expect(p.locator('.token[aria-label="Mara Voss"]')).to_be_visible()
        expect(other.locator('.token[aria-label="Mara Voss"]')).to_have_attribute('title','Mara Voss · prone')
        t=next(t for t in self.state()['tokens'].values() if t['label']=='Mara Voss');self.assertEqual(t['size'],2);self.assertNotEqual(t['x'],52.5)
    def test_A27_A29_invite_dice_journal(self):
        p=self.p
        self.button('Invite players').click();p.get_by_label('Player name').fill('Rose');self.button('Create invite').click()
        link=p.locator('#invlink').input_value();self.button('Close dialog').click()
        guest=self.chrome.new_context();self.addCleanup(guest.close);g=guest.new_page();g.goto(link);g.get_by_label('Your name').fill('Rose');g.get_by_role('button',name='Join table').click();expect(g.locator('h1')).to_have_text('Briarwatch Ruins')
        self.button('Roll dice').click();p.get_by_label('Expression').fill('2d6+3');p.get_by_label('Roll label').fill('Open roll');p.locator('#editform button[type=submit]').click()
        expect(g.locator('.log')).to_contain_text('Open roll')
        self.button('Journals').click();self.button('New entry').click();p.get_by_label('Title',exact=True).fill('Scout dispatch');p.get_by_label('Text ·',exact=False).fill('Hold the northern bridge.');p.locator('select[name=aud]').select_option('Selected players');p.get_by_label('Rose').check();self.button('Save changes').click();self.button('Show to recipients').click()
        expect(g.locator('#modal-title')).to_have_text('Scout dispatch');self.button('Edit entry').click();p.locator('select[name=aud]').select_option('Private');self.button('Save changes').click()
        state=g.request.get(self.url+'/api/state').json();self.assertFalse(any(j['title']=='Scout dispatch' for j in state['journals'].values()))
    def test_A30_walkthrough(self):
        p=self.p;m=self.token('Ilyan Ash')
        self.button('Begin encounter').click();expect(self.button('Next turn')).to_be_visible()
        m.click();self.button('Actions').click();p.locator('.item').filter(has_text='Ember Circle').get_by_role('button').click()
        enemy=self.token('Ruin Sentinel');r=enemy.bounding_box();p.mouse.click(r['x']+r['width']/2,r['y']+r['height']/2)
        self.button('Review').click();self.button('Confirm cast').click();expect(p.locator('dialog')).not_to_be_visible()
        self.assertEqual(len(self.state()['areas']),1)
        self.button('Table settings').click();self.button('Action history and undo').click();self.button('Undo latest compatible action').click();p.get_by_label('Reason for reversal').fill('Return to before the spell');self.button('Undo transaction').click();expect(p.locator('dialog')).not_to_be_visible()
        self.assertEqual(len(self.state()['areas']),0);p.reload();expect(self.button('Next turn')).to_be_visible()
    def test_A18_A14_build_dialog(self):
        p=self.p;self.button('Actors').click();self.button('Create character').click()
        p.get_by_label('Character name').fill('Orin');self.button('Choose grants').click()
        expect(p.locator('.btt-build select').first).to_be_visible()
        self.button('Close dialog').click();self.button('Compendium').click();expect(p.locator('#modal-body')).to_contain_text('SRD')
    def test_screenshot_for_handoff(self):
        if os.environ.get('BTT_SCREENSHOT'):
            self.p.locator('.world').wait_for();self.p.wait_for_function("document.querySelector('.world').offsetWidth>0")
            self.p.screenshot(path=os.environ['BTT_SCREENSHOT'])
