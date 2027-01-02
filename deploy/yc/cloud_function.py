"""AELPROD 2.1 RU/EN · Yandex Cloud Functions, API Gateway payload v2."""
import asyncio
import re
import hashlib
import base64
import key_wrap
import logging
import os
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import unquote,urlencode
import service
import ydb_state

ROOT=Path(__file__).resolve().parent
REV=(ROOT/'REVISION').read_text('ascii').strip()
if not re.fullmatch('[a-f0-9]{40}', REV):
    raise RuntimeError('Invalid source revision')
LOCK=threading.RLock()
STORE=None
LAST_PRUNE=0
GATEWAY=os.getenv('AELPROD_GATEWAY_HOST','')
DOMAIN='aelprod.ru'
os.environ['AELSHORT_ORIGIN']='https://'+DOMAIN
os.environ['AELSHORT_SQLITE_JOURNAL_MODE']='DELETE'

def unpack_event(event):
    http=(event.get('requestContext') or {}).get('http') or {}
    path=event.get('rawPath') or event.get('path') or http.get('path') or '/'
    method=(http.get('method') or event.get('httpMethod') or 'GET').upper()
    headers={k.lower():str(v) for k,v in (event.get('headers') or {}).items() if v is not None}
    if event.get('cookies'):
        headers['cookie']='; '.join(event['cookies'])
    if 'rawQueryString' in event:
        query=event['rawQueryString'] or ''
    else:
        query=urlencode(event.get('multiValueQueryStringParameters') or event.get('queryStringParameters') or {},doseq=True)
    hostname=headers.get('host','').lower().removesuffix(':443')
    if not hostname or hostname not in (GATEWAY,DOMAIN):
        hostname=DOMAIN
    headers['host']=hostname
    data=event.get('body') or ''
    data=base64.b64decode(data,validate=True) if event.get('isBase64Encoded') else data.encode('utf-8')
    headers['content-length']=str(len(data))
    scope={'type':'http','asgi':{'version':'3.0','spec_version':'2.4'},'http_version':'1.1','method':method,
           'scheme':'https','path':unquote(path),'raw_path':path.encode(),'root_path':'',
           'query_string':query.encode(),'server':(hostname,443),'client':('127.0.0.1',0),
           'headers':[(h.encode('latin1'),v.encode('latin1')) for h,v in headers.items()
                      if h not in ('transfer-encoding','connection')]}
    return scope,data

async def invoke(scope,data):
    delivered=False
    out=[]
    cookies=[]
    resp={'headers':{}}
    async def receive():
        nonlocal delivered
        if not delivered:
            delivered=True
            return {'type':'http.request','body':data,'more_body':False}
        await asyncio.Event().wait()
    async def send(msg):
        if msg['type']=='http.response.start':
            resp['statusCode']=msg['status']
            for name,val in msg['headers']:
                name=name.decode('latin1').lower()
                if name=='set-cookie':
                    cookies.append(val.decode('latin1'))
                elif name not in {'content-length','connection','transfer-encoding'}:
                    resp['headers'][name]=val.decode('latin1')
        elif msg['type']=='http.response.body':
            out.append(msg.get('body',b''))
    await service.app(scope,receive,send)
    body=b'' if scope['method']=='HEAD' else b''.join(out)
    if cookies:
        resp['cookies']=cookies
    ct=resp['headers'].get('content-type','')
    binary=not (ct.startswith(('text/','application/json','application/javascript','image/svg+xml')) or not body)
    resp['isBase64Encoded']=binary
    resp['body']=base64.b64encode(body).decode() if binary else body.decode('utf-8')
    if scope['path']=='/healthz':
        resp['headers']['x-aelprod-revision']=REV
        resp['headers']['cache-control']='no-store'
    return resp

def error(status,text):
    return {'statusCode':status,'headers':{'content-type':'text/plain; charset=utf-8','cache-control':'no-store'},'body':text}

def open_store():
    global STORE
    if STORE is None:
        db=ydb_state.Storage(None)
        key=key_wrap.recover(db.transport(),os.environ['AELSHORT_WRAPPED_KEY'])
        os.environ['AELSHORT_DATA_KEY']=base64.urlsafe_b64encode(key).decode()
        db.key=key
        STORE=db
    return STORE

def snapshot_id(c):
    # Private audit of all tables, not the SQLite header, which changes with each checkpoint.
    return hashlib.sha256('\n'.join(c.iterdump()).encode()).hexdigest()

def summary(cfg):
    with service.database(cfg) as c:
        if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or c.execute('PRAGMA foreign_key_check').fetchall():
            raise ValueError('bad database')
        rows=c.execute('SELECT * FROM links').fetchall()
        checks=0
        for row in rows:
            target=service.approved_destination(service.stored_destination(cfg,row))
            for code in (row['code'],row['short_code']):
                if not code:
                    continue
                ev={'rawPath':'/'+code,'requestContext':{'http':{'method':'HEAD'}},'headers':{'host':DOMAIN}}
                result=asyncio.run(invoke(*unpack_event(ev)))
                if row['active']:
                    if result['statusCode']!=302 or result['headers'].get('location')!=service.RedirectResponse(target).headers['location']:
                        raise RuntimeError('redirect mismatch')
                elif result['statusCode']!=410:
                    raise RuntimeError('inactive link')
                checks+=1
        return {'snapshot':snapshot_id(c),'links':len(rows),'routes':checks,'clicks':c.execute('select coalesce(sum(total),0) from daily_clicks').fetchone()[0],
                'days_by_link':c.execute('select count(*) from daily_clicks').fetchone()[0],
                'books':c.execute('select count(*) from personal_books').fetchone()[0],
                'admin':bool(cfg['auth']),'crew':bool(service.issuer(cfg))}

def test_release(cfg):
    """Use ONLY the audit's disposable local copy. No store or external HTTP calls."""
    def call(path, method="GET", body="", query=""):
        event = {"rawPath": path, "rawQueryString": query,
                 "headers": {"host": DOMAIN, "origin": "https://" + DOMAIN,
                             "content-type": "application/x-www-form-urlencoded"},
                 "body": body, "requestContext": {"http": {"method": method}}}
        return asyncio.run(invoke(*unpack_event(event)))
    pages = 0
    for path in ("/", "/me/", "/links/", "/telegram/", "/qr/", "/utm/"):
        for lang in ("ru", "en"):
            r = call(path, query="lang="+lang)
            if r["statusCode"] != 200 or r["body"].count("/assets/page-reader.js") != 1:
                raise RuntimeError("reader template")
            pages += 1
    script = call("/assets/page-reader.js")
    if script["statusCode"] != 200 or "speechSynthesis" not in script["body"]:
        raise RuntimeError("reader asset")
    if "page-reader.js" not in call("/mobile-sw.js")["body"]:
        raise RuntimeError("reader PWA")
    if call("/admin/login")["statusCode"] != 200 or call("/healthz")["statusCode"] != 200:
        raise RuntimeError("login or health")
    with tempfile.TemporaryDirectory(prefix="links-qa-") as work:
        sandbox = dict(cfg, db=Path(work)/"qa.sqlite3")
        service.initialize(sandbox)
        try:
            service.app.state.config = sandbox
            target = "https://example.org/links-qa"
            post = call("/api/shorten", "POST", urlencode({"link":target}))
            if post["statusCode"] != 303:
                raise RuntimeError("sandbox write")
            code = post["headers"]["location"].split("?")[0].split("/")[-1]
            response = call("/" + code, "HEAD")
            if response["statusCode"] != 302 or response["headers"]["location"] != target:
                raise RuntimeError("sandbox redirect")
        finally:
            service.app.state.config = cfg
    return {"reader_pages": pages, "isolated_write": True, "release": "2.1.2"}


def execute(event):
    global LAST_PRUNE
    # Maintenance is available to direct, IAM-authenticated function calls only.
    # An HTTP request to API Gateway always has requestContext and its own body.
    audit=(event=={'aelprod_check_v20':True})
    scope,data=unpack_event(event)
    cfg=service.configuration()
    service.app.state.config=cfg
    if not audit and scope['method'] in ('GET','HEAD') and (scope['path'] in service.PUBLIC_PAGES or scope['path'] in ('/mobile-sw.js','/.well-known/assetlinks.json','/me/','/privacy','/api/book') or scope['path'].startswith('/assets/')):
        return asyncio.run(invoke(scope,data))
    store=open_store()
    for attempt in range(5):
        ver,raw=store.load()
        with tempfile.TemporaryDirectory(prefix='aelprod-') as td:
            cfg['db']=p=Path(td)/'links.sqlite3'
            if not ver:
                return error(503,'Сервис готовится к запуску.')
            p.write_bytes(raw)
            if audit:
                service.configure_crypto(cfg)
                result=summary(cfg)
                result.update(test_release(cfg))
                checked,after=store.load()
                if after!=raw or checked!=ver:
                    continue
                return dict(result,verified=True,revision=checked,source=REV,
                            writable=os.getenv('AELPROD_MODE')=='serve')
            # Probes and HEAD must leave even the first cold start read-only.
            if scope['method']=='HEAD' or (scope['path']=='/healthz' and scope['method']=='GET'):
                service.configure_crypto(cfg)
                return asyncio.run(invoke(scope,data))
            if os.getenv('AELPROD_MODE')!='serve':
                return error(503,'Preview only')
            due=time.time()-LAST_PRUNE>3600
            if due:
                service.initialize(cfg)
            else:
                service.configure_crypto(cfg)
            result=asyncio.run(invoke(scope,data))
            final=p.read_bytes()
            if not ver or final!=raw:
                try:
                    store.store(ver,raw if ver else b'',final)
                except ydb_state.Collision:
                    continue
            if due:
                LAST_PRUNE=time.time()
            return result
    return error(503,'Повторите запрос через несколько секунд.')

def handler(event,context):
    with LOCK:
        try:
            return execute(event)
        except Exception as exc:
            # Never log incoming URLs, headers, body, tokens or YDB response data.
            logging.error('AELPROD backend error: %s',type(exc).__name__)
            if event=={'aelprod_check_v20':True}:
                import traceback
                return {'verified':False,'error':type(exc).__name__,
                        'location':[f.name+':'+str(f.lineno) for f in traceback.extract_tb(exc.__traceback__) if Path(f.filename).parent==ROOT]}
            return error(503,'Сервис временно недоступен.')
