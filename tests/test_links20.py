import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from starlette.testclient import TestClient
from service import app, database, SHORT_DOMAIN, save_link

class Links20(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {
            'AELSHORT_DATABASE':str(Path(root)/'db'), 'AELSHORT_ORIGIN':SHORT_DOMAIN,
            'AELSHORT_SQLITE_JOURNAL_MODE':'DELETE'}))
        self.client=self.enterContext(TestClient(app,base_url=SHORT_DOMAIN,follow_redirects=False))
        self.cfg=app.state.config

    def test_old_codes_and_aliases_win(self):
        with database(self.cfg) as db:
            db.execute("INSERT INTO links(code,short_code,destination,campaign,channel,placement,created_at) VALUES ('links','qr','https://example.org/old','','site','','2026-12-01')")
            db.execute("INSERT INTO links(code,destination,campaign,channel,placement,created_at,active) VALUES ('telegram','https://example.org/off','','site','','2026-12-01',0)")
        for code in ['links','qr']:
            self.assertEqual(self.client.get('/'+code+'/?lang=en').status_code,200)
            self.assertEqual(self.client.head('/'+code).status_code,302)
            r=self.client.get('/'+code,headers={'user-agent':'Mozilla/5.0'})
            self.assertEqual(r.headers['location'],'https://example.org/old')
            self.assertEqual(r.headers['cache-control'],'no-store')
        self.assertEqual(self.client.get('/telegram').status_code,410)
        with database(self.cfg) as db:
            self.assertEqual(tuple(db.execute('SELECT code,total FROM daily_clicks').fetchone()),('links',2))

    def test_new_codes(self):
        for code in ('telegram','qr','links','me','код','a/b','utm','код2'):
            with self.assertRaises(ValueError):
                save_link(self.cfg,dict(code=code,destination='https://example.org/',channel='site',kind='external'))
        for code in ('telegram','qr','links','me'):
            self.assertEqual(self.client.get('/'+code).headers['location'],'/'+code+'/')

    def test_privacy(self):
        for path in ['/me/','/admin/login','/api/book','/check/code','/?token=test','/telegram/?tgWebAppData=demo','/assets/links.js?x=1']:
            self.assertEqual(self.client.get(path).headers['cache-control'],'no-store',path)
        self.assertEqual(self.client.get('/',headers={'authorization':'Bearer test'}).headers['cache-control'],'no-store')
        for path in ['/','/links/','/qr/','/utm/','/telegram/','/telegram.html']:
            r=self.client.get(path)
            self.assertEqual(r.status_code,200)
            self.assertIn('public',r.headers['cache-control'])
            self.assertIn('links.js',r.text)
        self.assertEqual(self.client.get('/assets/Links-TWA-2.0.apk').headers['content-type'],'application/vnd.android.package-archive')
