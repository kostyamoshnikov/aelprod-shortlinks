from pathlib import Path
import os,sys,tempfile,socket,subprocess,time,urllib.request,json
from playwright.sync_api import sync_playwright,expect
from qr import decode
def main(root,td):
 s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close()
 origin='http://127.0.0.1:'+str(port)
 env={k:v for k,v in os.environ.items() if not k.startswith('AELSHORT')}
 env.update(AELSHORT_ORIGIN=origin,AELSHORT_DATABASE=td+'/test.db',AELSHORT_ADMIN_TOKEN='ab'*24)
 srv=subprocess.Popen([sys.executable,'-m','uvicorn','service:app','--port',str(port),'--no-access-log','--log-level','error'],cwd=root,env=env)
 try:
  for i in range(100):
   try: urllib.request.urlopen(origin+'/healthz');break
   except Exception:time.sleep(.1)
  with sync_playwright() as p:
   b=p.chromium.launch(executable_path=os.getenv('CHROMIUM'),args=['--disable-gpu'])
   c=b.new_context(locale='ru-RU',viewport={'width':390,'height':840},is_mobile=True,has_touch=True)
   c.set_default_timeout(5500)
   c.route('https://telegram.org/**',lambda r:r.fulfill(body="window.Telegram={WebApp:{initData:'fake',ready(){window.ok=true},expand(){},isVersionAtLeast(){return false},openLink(){}}}",content_type='application/javascript'))
   t=c.new_page();errors=[]
   t.on('pageerror',lambda e:errors.append(str(e)))
   t.on('console',lambda m:print('console',m.text[:155]) if m.type=='error' and 'Failed to load' not in m.text else None)
   def check(lang='en'):
    expect(t.locator('html')).to_have_attribute('lang',lang)
    assert t.evaluate('document.documentElement.scrollWidth<=innerWidth+1'), t.url
    assert not errors,errors
    if lang=='en':
     ru=t.evaluate("""document.body.innerText.split('\\n').filter(x=>/[а-яё]/i.test(x))""")
     assert not ru,ru[:3]
   def generate(url):
    t.click('#make-qr')
    expect(t.locator('#local-value')).to_have_value(url)
    with t.expect_download() as d:t.click('#local-png')
    d.value.save_as(td+'/qr.png')
    assert decode(td+'/qr.png')==url
   t.goto(origin+'/?lang=en')
   t.evaluate("navigator.serviceWorker.ready.then(()=>true)");t.reload();assert t.evaluate("!!navigator.serviceWorker.controller")
   print('SW active')
   check()
   if os.getenv('SHOTS'):t.screenshot(path='mobile.png',full_page=True)
   t.fill('#link','https://example.org/show');t.check('#add-tags');t.fill('#campaign-name','premiere 2027')
   destination='https://example.org/show?utm_source=telegram&utm_medium=social&utm_campaign=premiere_2027'
   generate(destination);check()
   t.click('#submit-link')
   t.wait_for_url('**/check/*')
   check()
   assert destination in t.content().replace('&amp;','&'),t.url
   code=t.input_value('#public-short-url').split('/')[-1]
   t.click('.qr')
   with t.expect_download() as d:t.click('#qr-download')
   d.value.save_as(td+'/short.png')
   assert decode(td+'/short.png')==origin+'/'+code
   print('PASS combined UTM → short code → QR, independent decoding')
   t.goto(origin+'/me/?add='+code)
   check()
   t.click('#shorten')
   for _ in range(60):
    if t.evaluate("localStorage.getItem('aelprod.private.1')?.includes('"+code+"')"):break
    t.wait_for_timeout(80)
   else:raise AssertionError('save failed')
   saved=t.evaluate("localStorage.getItem('aelprod.private.1')")
   t.reload();check()
   assert saved==t.evaluate("localStorage.getItem('aelprod.private.1')")
   print('PASS personal collection in original storage after reopen')
   for path in ['/admin/login','/privacy','/links/','/qr/','/telegram/','/telegram.html','/utm/','/me/','/']:
    t.goto(origin+path);check()
    if 'telegram' in path:assert t.evaluate('window.ok')
   t.set_viewport_size({'width':1280,'height':850});t.goto(origin+'/?lang=ru');check('ru')
   if os.getenv('SHOTS'):t.screenshot(path='desktop.png')
   t.click('#ae-locale');check();t.reload();check()
   print('PASS RU/EN, persistence, Telegram mock, legacy endpoints')
   t.set_viewport_size({'width':320,'height':690})
   c.set_offline(True)
   for path in ['/','/links/?lang=en','/qr/?lang=ru','/telegram/?lang=en','/telegram.html?lang=ru','/utm/?lang=en']:
    r=t.goto(origin+path)
    assert r.from_service_worker and r.status==200
    check('ru' if '=ru' in path else 'en')
    if 'utm' in path:
     t.fill('#utm-base','https://example.org/show');t.click('[data-channel=telegram]');t.fill('#utm_campaign','premiere_2027');generate(destination)
    else:
     t.fill('#link','example.org/show');generate('https://example.org/show')
   keys= t.evaluate("""async()=>{const c=await caches.open('pwa-links-20');return (await c.keys()).map(k=>new URL(k.url).pathname)}""")
   assert all(k in ['/','/telegram/','/utm/','/qr/'] or k.startswith('/assets/') for k in keys)
   assert t.evaluate("localStorage.getItem('aelprod.private.1')")==saved
   print('PASS 6 offline pages, QR PNG, UTM, no API/check/book/redirect in cache',len(keys))
   b.close()
 finally:srv.terminate();srv.wait()
with tempfile.TemporaryDirectory() as td:main(Path(sys.argv[1]).resolve(),td)
