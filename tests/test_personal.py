"""Regression tests for the encrypted collection and optional CREW bridge."""
import base64
import os
import re
import unittest
from concurrent.futures import ThreadPoolExecutor
import test_service as helpers
from service import app, database, SHORT_DOMAIN

class BookTest(unittest.TestCase):
    setUp = helpers.ServiceTest.setUp
    anonymous = helpers.ServiceTest.anonymous
    nominate = helpers.ServiceTest.nominate
    login = helpers.ServiceTest.login
    proof = helpers.ServiceTest.proof
    decision = helpers.ServiceTest.decision
    decide = helpers.ServiceTest.decide
    first = 'b'*64
    second = 'c'*64

    def send(self, action, account=None, origin=SHORT_DOMAIN, **more):
        return self.client.post('/api/book', json={'action':action, 'proof':account or self.first, **more}, headers={'Origin':origin})

    def create(self, account=None):
        data=base64.b64encode(os.urandom(96)).decode()
        self.assertEqual(self.send('create',account,data=data).status_code,201)
        return data

    def staff_request(self, client, action, fake=False):
        result=client.get('/analytics/book')
        self.assertEqual(result.status_code,200)
        csrf=re.search(r'name="csrf" value="([^"]+)',result.text)[1]
        return client.post('/analytics/book', data={'csrf':'x' if fake else csrf,'action':action},headers={'Origin':SHORT_DOMAIN})

    def pin(self, client):
        return re.search(r'<strong class="numeric">([A-Z2-9]{12})</strong>',self.staff_request(client,'pin').text)[1]

    def test_book_and_no_employee_rights(self):
        self.assertIn('book.js',self.client.get('/me/').text)
        self.assertIn('/me/',self.client.get('/').text)
        self.assertTrue(self.client.get('/api/book').json()['crew'])
        self.create()
        self.assertFalse(self.send('staff').json()['linked'])
        self.assertEqual(self.send('stage',code='public').status_code,403)
        self.assertEqual(self.send('pair',pin='A'*12).status_code,403)
        for url in ('/analytics/','/admin/clicks.csv','/analytics/book'):
            self.assertEqual(self.client.get(url,auth=self.auth).status_code,401)
        self.assertEqual(self.staff_request(self.owner,'pin',True).status_code,403)
        self.assertEqual(self.send('read',origin='https://example.org').status_code,403)

    def test_limits_and_payload(self):
        self.assertEqual(self.send('read',account='x').status_code,401)
        self.assertEqual(self.send(['read']).status_code,400)
        for d in ('url','A'*49,'=/=='+('X'*80),None,['not valid']):
            self.assertEqual(self.send('create',data=d).status_code,400)
        self.assertEqual(self.send('create',data='x'*394000).status_code,413)
        self.assertEqual(self.send('delete',revision=True).status_code,400)
        self.assertEqual(self.send('read',other='unexpected').status_code,400)
        self.assertEqual(self.client.post('/api/book',content=b'text',headers={'Origin':SHORT_DOMAIN}).status_code,415)

    def test_versions_and_isolation(self):
        data=self.create()
        self.assertEqual(self.send('read',self.second).status_code,404)
        self.assertEqual(self.send('create',data=data).status_code,409)
        other=self.create(self.second)
        self.assertEqual(self.send('read').json(),dict(revision=1,data=data))
        self.assertEqual(self.send('read',self.second).json()['data'],other)
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses=list(pool.map(lambda value:self.send('write',revision=1,data=value).status_code,[data,other]))
        self.assertEqual(sorted(statuses),[200,409])
        self.assertEqual(self.send('delete',revision=1).status_code,409)
        self.assertTrue(self.send('delete',revision=2).json()['deleted'])
        self.assertEqual(self.send('read').status_code,404)
        self.assertEqual(self.send('read',self.second).status_code,200)

    def test_pairing_is_one_time_and_expiring(self):
        self.create()
        self.create(self.second)
        old=self.pin(self.owner)
        new=self.pin(self.owner)
        self.assertEqual(self.send('pair',pin=old).status_code,403)
        with database(app.state.config) as c:
            c.execute('UPDATE book_codes SET expires=0')
        self.assertEqual(self.send('pair',pin=new).status_code,403)
        pin=self.pin(self.owner)
        self.assertTrue(self.send('pair',pin=pin).json()['linked'])
        self.assertEqual(self.send('pair',self.second,pin=pin).status_code,403)
        self.assertFalse(self.send('staff',self.second).json()['linked'])
        self.assertEqual(self.client.get('/analytics/').status_code,401)
        self.assertFalse(self.send('unlink').json()['linked'])
        self.assertEqual(self.send('pair',pin=pin).status_code,403)
        self.assertTrue(self.send('pair',pin=self.pin(self.owner)).json()['linked'])
        self.staff_request(self.owner,'unlink')
        self.assertFalse(self.send('staff').json()['linked'])

    def test_crew_revoke_and_private_draft(self):
        self.create()
        self.nominate(202)
        viewer=self.anonymous()
        self.assertEqual(self.login(viewer,202).status_code,403)
        self.assertEqual(self.decide(self.decision('allow','all')).status_code,303)
        self.assertEqual(self.login(viewer,202).status_code,303)
        self.assertTrue(self.send('pair',pin=self.pin(viewer)).json()['linked'])
        self.assertEqual(self.send('stage',code='unknown').status_code,404)
        target='https://example.org/tour'
        answer=self.client.post('/api/shorten',data={'link':target},headers={'Origin':SHORT_DOMAIN})
        code=answer.headers['location'].split('?')[0].split('/')[-1]
        self.assertTrue(self.send('stage',code=code).json()['staged'])
        self.assertIn('/admin/?from='+code,viewer.get('/analytics/book').text)
        self.assertNotIn('?from='+code,self.owner.get('/analytics/book').text)
        self.assertEqual(viewer.get('/admin/?from='+code).headers['location'],'/admin/login?from='+code)
        self.assertIn(target,self.client.get('/admin/?from='+code,auth=self.auth).text)
        self.assertNotIn('?from=',self.staff_request(viewer,'clear').text)
        self.assertTrue(self.send('stage',code=code).json()['staged'])
        self.assertEqual(self.decide(self.decision('remove')).status_code,303)
        self.assertEqual(viewer.get('/analytics/book').status_code,401)
        self.assertFalse(self.send('staff').json()['linked'])
        self.assertEqual(self.send('stage',code=code).status_code,403)
        self.assertEqual(self.send('read').status_code,200)
        with database(app.state.config) as c:
            self.assertEqual(c.execute('SELECT count(*) FROM links').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT count(*) FROM book_staff').fetchone()[0],0)

    def test_inactive_vault_is_removed(self):
        self.create()
        self.send('pair',pin=self.pin(self.owner))
        with database(app.state.config) as c:
            c.execute('UPDATE personal_books SET touched=0')
        self.assertEqual(self.send('read').status_code,404)
        self.assertIn('Получить код',self.owner.get('/analytics/book').text)

    def test_staff_login_prefills_only_after_authentication(self):
        target='https://example.org/stage'
        guest=self.anonymous()
        reply=guest.post('/api/shorten',data={'link':target},headers={'Origin':SHORT_DOMAIN})
        code=reply.headers['location'].split('?')[0].split('/')[-1]
        entry=guest.get('/admin/?from='+code).headers['location']
        self.assertNotIn(target,guest.get(entry).text)
        login=guest.post(entry,data={'username':self.auth[0],'password':self.auth[1]},headers={'Origin':SHORT_DOMAIN})
        self.assertEqual(login.headers['location'],'/admin/?from='+code)
        self.assertIn('value="'+target+'"',guest.get(login.headers['location']).text)
        self.assertEqual(guest.get('/analytics/').status_code,401)
        self.assertEqual(guest.get('/admin/login?from=https://example.com').headers['location'],'/admin/')
