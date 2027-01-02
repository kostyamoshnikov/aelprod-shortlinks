"""Read-only public verification, or isolated test of the exact assembled ZIP."""
import argparse
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from urllib.request import build_opener, HTTPRedirectHandler, Request

DOMAIN = 'https://aelprod.ru'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def public(path):
    with build_opener(NoRedirect).open(Request(DOMAIN + path, headers={
            'Cache-Control':'no-cache', 'Accept-Encoding':'identity'}), timeout=20) as r:
        return r.status, r.headers, r.read(16 * 1024 * 1024 + 1)


def require(ok, label):
    if not ok:
        raise ValueError(label)


def verify(get, bundle):
    rev = bundle.read('REVISION').decode().strip()
    require(re.fullmatch('[a-f0-9]{40}', rev), 'invalid SHA')
    home = bundle.read('templates/home.html').decode()
    [apk] = re.findall(r'href="/(assets/AELITA-Links-[\d.]+\.apk)"', home)

    def check(path):
        status, headers, body = get(path)
        require(status == 200 and not headers.get('set-cookie'), f'{path}: HTTP {status} or cookie')
        return headers, body

    def health():
        h, data = check('/healthz')
        require(data == b'ok' and 'no-store' in h.get('cache-control',''), 'health failed')
        require(h.get('x-aelprod-revision') == rev, 'live revision differs or is missing')
    health()
    for path in ('/', '/?lang=en', '/links/', '/qr/', '/telegram/', '/utm/'):
        h, body = check(path)
        require('text/html' in h.get('content-type','') and b'/assets/links.js' in body,
                'wrong HTML '+path)
        if path == '/utm/':
            require(b'id="utm-form"' in body, path)
        else:
            require(('href="/'+apk+'"').encode() in body and b'id="make-qr"' in body, path)
    for name in ['mobile-sw.js','assetlinks.json','locale-ru-en.js','page-reader.js',
                 'developer-credit.js','developer-credit.css','links.js','app.webmanifest','utm.js','service.css','qrcode.js',apk[7:]]:
        path = {'mobile-sw.js':'/mobile-sw.js',
                'assetlinks.json':'/.well-known/assetlinks.json'}.get(name, '/assets/'+name)
        h, data = check(path)
        require(data == bundle.read('assets/'+name), 'bytes differ '+path)
        if path.endswith('.apk'):
            require(h.get('content-type')=='application/vnd.android.package-archive' and
                    h.get('content-disposition') == f'attachment; filename="{name}"', 'APK headers')
    health()
    print('MATCH', rev, apk)


def local(archive):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with zipfile.ZipFile(archive) as z:
            z.extractall(root)
        # New interpreter: imports must come from the extracted release.
        env = {k:v for k,v in os.environ.items() if not k.startswith(('AEL','PYTHON'))}
        env.update(AELSHORT_DATABASE=str(root/'fixture.sqlite3'), AELSHORT_SQLITE_JOURNAL_MODE='DELETE')
        subprocess.run([sys.executable,'-I',__file__,'--fixture',str(archive.resolve())],
                       cwd=root, env=env, check=True)


def fixture(bundle):
    sys.path.insert(0, str(Path.cwd()))
    import base64
    import cloud_function as cf
    import service
    from urllib.parse import urlsplit
    os.environ['AELSHORT_ADMIN_TOKEN']=os.urandom(24).hex()
    os.environ['AELSHORT_DATA_KEY']=base64.urlsafe_b64encode(os.urandom(32)).decode()
    os.environ.pop('AELPROD_MODE',None)
    cfg=service.configuration()
    db=cfg['db']
    require(db == Path.cwd()/'fixture.sqlite3' and not db.exists(),'temporary DB only')
    service.initialize(cfg)
    class Memory:
        raw=db.read_bytes()
        v=1
        writes=0
        def load(self): return self.v,self.raw
        def store(self,v,old,new):
            require(old==self.raw and v==self.v,'stale write')
            self.writes+=1
            self.v+=1
            self.raw=new
    cf.STORE=mem=Memory()
    def get(path,method='GET',body=''):
        u=urlsplit(path)
        res=cf.handler(dict(rawPath=u.path,rawQueryString=u.query,body=body,
              headers={'host':'aelprod.ru','origin':DOMAIN,'content-type':'application/x-www-form-urlencoded'},
              requestContext={'http':{'method':method}}),None)
        return res['statusCode'],res['headers'],(base64.b64decode(res['body']) if res.get('isBase64Encoded') else res['body'].encode())
    verify(get,bundle)
    def stale(path):
        status,h,b=get(path)
        h.pop('x-aelprod-revision',None)
        return status,h,b
    try:
        verify(stale,bundle)
    except ValueError as exc:
        require('revision' in str(exc),'wrong failure')
    else:
        raise ValueError('unmarked deployment accepted')
    require(get('/api/shorten','POST','link=https://example.org/')[0]==503,'preview writable')
    test=cf.execute({'aelprod_check_v20':True})
    require(test.get('verified') and test.get('isolated_write') and test['reader_pages']==12,'audit failed')
    require(not mem.writes,'audit wrote to store')
    mem.v=0
    require(get('/healthz')[0]==503,'empty store accepted')
    mem.v=1
    os.environ['AELPROD_MODE']='serve'
    require(get('/healthz')[0]==200 and mem.writes==0,'health wrote to store')
    status,h,_=get('/api/shorten','POST','link=https://example.org/qa')
    require(status==303 and mem.writes==1,'test write')
    route='/'+h['location'].split('?')[0].split('/')[-1]
    status,h,_=get(route,'HEAD')
    require(status==302 and h['location']=='https://example.org/qa' and mem.writes==1,'redirect')
    require(get('/admin/clicks.csv')[0]==401,'private report')
    print('PASS preview, audit, revision rejection, blank DB, synthetic write, HEAD and private report')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--live', action='store_true')
    group.add_argument('--gateway', action='store_true')
    group.add_argument('--fixture', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    digest = hashlib.sha256(args.archive.read_bytes()).hexdigest()
    require((args.archive.parent/'SHA256SUMS').read_text() == digest+'  aelprod.zip\n', 'archive hash mismatch')
    if args.gateway:
        host=os.environ['AELPROD_GATEWAY_HOST']
        require(re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)*\.apigw\.yandexcloud\.net',host),'gateway host')
        DOMAIN='https://'+host
    if args.live or args.gateway or args.fixture:
        with zipfile.ZipFile(args.archive) as z:
            (verify(public,z) if not args.fixture else fixture(z))
    else:
        local(args.archive)
