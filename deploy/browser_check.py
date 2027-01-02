"""Chromium RU/EN rendering and local QR. Only anonymous GETs to the given origin."""
import sys
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
import shutil

base = sys.argv[1] if len(sys.argv)>1 else 'https://aelprod.ru'
if base not in ('https://aelprod.ru','http://127.0.0.1:8000'):
    raise ValueError('unsupported origin')

with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which('google-chrome'))
    for lang, expected in [('ru','Ссылки и QR-коды'),('en','Links and QR codes')]:
        ctx = browser.new_context(locale='ru-RU', viewport={'width':390,'height':844},
                                  service_workers='block')
        def guard(route):
            r = route.request
            if r.method == 'GET' and r.url.startswith(base+'/') and (
                urlsplit(r.url).path == '/' or urlsplit(r.url).path.startswith('/assets/')):
                res=route.fetch(max_redirects=0)
                if 300<=res.status<400:
                    route.abort()
                else:
                    route.fulfill(response=res)
            else:
                route.abort()
        ctx.route('**/*', guard)
        page = ctx.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(type(e).__name__))
        r = page.goto(base+'/?lang='+lang, wait_until='load')
        if r.status != 200 or r.request.redirected_from:
            raise ValueError('HTTP or redirect error')
        page.locator('html[lang="'+lang+'"] #main-title').wait_for(timeout=6000)
        title = ' '.join(page.locator('#main-title').text_content().split())
        if title != expected:
            raise ValueError('title mismatch '+lang)
        page.fill('#link','https://example.org/test')
        page.click('#make-qr', timeout=4000)
        page.locator('#local-result:not([hidden])').wait_for(timeout=4000)
        if not (page.locator('#local-png').get_attribute('href') or '').startswith('data:image/png') or errors:
            raise ValueError('QR or page script failure')
        print('PASS:',lang,title,'QR PNG')
        ctx.close()
    browser.close()
