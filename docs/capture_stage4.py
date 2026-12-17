"""Capture real UI states against a live local HTTP server (synthetic data only)."""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error
from pathlib import Path
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[1]
out=root/'docs/stage4-screenshots';out.mkdir(exist_ok=True)
base='http://127.0.0.1:8768'
# Ephemeral demonstration credential, not persisted in the repository or screenshots.
token='capture-'+__import__('secrets').token_urlsafe(24)
with tempfile.TemporaryDirectory() as d:
    p=subprocess.Popen([sys.executable,'-m','coworking.app','--port','8768','--data-dir',d,'--offline-demo'],cwd=root,env={**os.environ,'NORTHSTAR_ADMIN_TOKEN':token},stdout=subprocess.DEVNULL)
    try:
        for _ in range(80):
            try: urllib.request.urlopen(base+'/');break
            except OSError: time.sleep(.1)
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox'])
            def bridge(path,options=None):
                options=options or {}; data=options.get('body')
                req=urllib.request.Request(base+path,data=data.encode() if data else None,headers=options.get('headers',{}),method=options.get('method','GET'))
                try:
                    with urllib.request.urlopen(req) as r:return {'ok':True,'body':json.load(r)}
                except urllib.error.HTTPError as e:return {'ok':False,'body':json.load(e)}
            def page_for(path):
                page=browser.new_page(viewport={'width':1360,'height':1050},device_scale_factor=1)
                # Exact server HTML; bridge actual HTTP requests where browser localhost navigation is restricted.
                page.expose_function('liveFetch',bridge)
                html=urllib.request.urlopen(base+path).read().decode()
                html=html.replace('<script>','<script>window.fetch=async(path,options)=>{const r=await window.liveFetch(path,options);return {ok:r.ok,json:async()=>r.body}};</script><script>',1)
                page.set_content(html);return page
            user=page_for('/');admin=page_for('/admin')
            user.wait_for_function("document.querySelectorAll('#room option').length===3")
            user.get_by_role('button',name='Is parking free?').click();user.get_by_text('12 free parking spaces',exact=False).wait_for()
            day=dt.date.today()+dt.timedelta(days=1)
            if day.weekday()==6:day+=dt.timedelta(days=1)
            def submit(room,start,end):
                user.select_option('#room',room);user.fill('#day',day.isoformat());user.fill('#start',start);user.fill('#end',end);user.click('#quote');user.get_by_text('Available ·',exact=False).wait_for();user.fill('#name','Demo Guest');user.fill('#email','demo@example.com');user.fill('#car','DEMO 123');user.click('#confirm');user.get_by_text('Request pending ·',exact=False).wait_for()
            submit('horizon','10:00','12:00');user.screenshot(path=str(out/'01-pending.png'),full_page=True)
            admin.fill('#token',token);admin.click('#refresh');admin.get_by_role('button',name='Approve',exact=True).wait_for();admin.screenshot(path=str(out/'02-admin-inbox.png'),full_page=True)
            admin.get_by_role('button',name='Approve',exact=True).click();admin.get_by_text('MCP storage: stored',exact=False).wait_for();admin.screenshot(path=str(out/'03-admin-approved.png'),full_page=True)
            user.click('#status');user.get_by_text('Approved — reservation confirmed.',exact=False).first.wait_for();user.screenshot(path=str(out/'04-customer-approved.png'),full_page=True);
            file=Path(d)/'private/confirmed_reservations.txt'; assert file.exists();
            evidence=browser.new_page(viewport={'width':1360,'height':520}); import html; evidence.set_content('<html><body style="background:#112e2a;color:#e0f1e8;font:20px monospace;padding:40px"><h2>Local storage inspection</h2><p>private/confirmed_reservations.txt</p><pre style="white-space:pre-wrap;background:#22433b;padding:24px">'+html.escape(file.read_text())+'</pre><p>Actual UTF-8 output · synthetic guest · 1 stored record</p></body></html>');evidence.screenshot(path=str(out/'06-private-file.png')); evidence.close()
            submit('summit','12:00','14:00');admin.click('#refresh');admin.get_by_role('button',name='Refuse',exact=True).wait_for();admin.get_by_role('button',name='Refuse',exact=True).click();admin.get_by_text('Decision recorded: REFUSED',exact=False).wait_for();user.click('#status');user.get_by_text('Refused — no reservation was made.',exact=False).first.wait_for();user.screenshot(path=str(out/'05-customer-refused.png'),full_page=True)
            assert len(file.read_text().splitlines())==1; browser.close();print('Captured 5 live UI screenshots and 1 actual file inspection.')
    finally:p.terminate();p.wait()
