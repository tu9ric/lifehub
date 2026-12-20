import io,json,tempfile,uuid,zipfile
from pathlib import Path
from django.test import TestCase,override_settings,Client
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from hub.models import Item,History,Receipt
from hub.management.commands.backup import encrypt,decrypt
from cryptography.exceptions import InvalidTag

class SyncTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user('owner',password='test-password-only')
        self.other=get_user_model().objects.create_user('other',password='other-password-only')
        self.client.force_login(self.user)
    def op(self,kind='note',data=None,**kw):
        return {'id':str(uuid.uuid4()),'operation':str(uuid.uuid4()),'kind':kind,'data':data or {'title':'Заметка','content':'Привет'},'base':0,**kw}
    def sync(self,ops,since=0):
        return self.client.post('/api/sync/',data=json.dumps({'operations':ops,'since':since}),content_type='application/json')
    def test_idempotence(self):
        op=self.op();a=self.sync([op]).json();b=self.sync([op]).json()
        self.assertEqual(a['results'],b['results']);self.assertEqual(Item.objects.count(),1);self.assertEqual(Item.objects.get().version,1)
    def test_conflict_preserves_both_versions(self):
        op=self.op();self.sync([op]);a=self.op(id=op['id'],base=1,data={'title':'A'});self.sync([a])
        b=self.op(id=op['id'],base=1,data={'title':'B'});r=self.sync([b]).json()['results'][0]
        self.assertEqual(r['status'],'conflict');self.assertEqual(r['server']['data']['title'],'A');self.assertEqual(r['local']['data']['title'],'B');self.assertEqual(History.objects.count(),1)
    def test_owner_isolation(self):
        op=self.op();self.sync([op]);self.client.force_login(self.other)
        self.assertEqual(self.sync([]).json()['changes'],[])
        self.assertEqual(self.sync([self.op(id=op['id'])]).status_code,400)
        self.assertEqual(self.client.get('/api/history/'+op['id']+'/').status_code,404)
    def test_delete_and_restore(self):
        op=self.op();self.sync([op]);self.sync([self.op(id=op['id'],base=1,deleted=True)])
        self.assertTrue(self.sync([],1).json()['changes'][0]['deleted'])
        self.sync([self.op(id=op['id'],base=2,deleted=False)])
        self.assertFalse(Item.objects.get().deleted)
    def test_financial_validation(self):
        for amount in [1.2,-100,'100',True,10**18]:
            self.assertEqual(self.sync([self.op(kind='entry',data={'amount':amount,'account':str(uuid.uuid4()),'type':'expense'})]).status_code,400)
        self.assertEqual(self.sync([self.op(kind='entry',data={'amount':100,'account':str(uuid.uuid4()),'type':'expense'})]).status_code,400)
    def test_accounts_and_transfer_replay(self):
        a,b=self.op(kind='account',data={'title':'Карта','amount':10000}),self.op(kind='account',data={'title':'Сейф','amount':0})
        self.assertEqual(self.sync([a,b]).status_code,200)
        t=self.op(kind='entry',data={'amount':1000,'account':a['id'],'target':b['id'],'type':'transfer','date':'2026-10-15'})
        self.sync([t]);self.sync([t]);self.assertEqual(Item.objects.filter(kind='entry').count(),1)
    def test_invalid_batch_is_atomic(self):
        a=self.op(kind='account',data={'title':'Карта','amount':100})
        b=self.op(kind='entry',data={'amount':100,'account':str(uuid.uuid4()),'type':'expense'})
        self.assertEqual(self.sync([a,b]).status_code,400);self.assertEqual(Item.objects.count(),0)
    def test_auth_and_csrf(self):
        self.client.logout();self.assertEqual(self.sync([]).status_code,401)
        c=Client(enforce_csrf_checks=True);c.force_login(self.user)
        self.assertEqual(c.post('/api/sync/',data='{}',content_type='application/json').status_code,403)
    def test_bad_input(self):
        for body in ['[]','null','{"operations": [null]}','{"operations": "oops"}']:
            self.assertEqual(self.client.post('/api/sync/',body,content_type='application/json').status_code,400)
    def test_export_escaping(self):
        self.sync([self.op(data={'title':'../../hello','content':'# hello'}),self.op(kind='account',data={'title':'=1+1','amount':0})])
        r=self.client.get('/api/export/');z=zipfile.ZipFile(io.BytesIO(b''.join(r.streaming_content)))
        self.assertIn('calendar.ics',z.namelist());self.assertFalse(any('/../' in n for n in z.namelist()))
        self.assertIn("'=1+1",z.read('account.csv').decode('utf8'))
    def test_attachment_owner(self):
        with tempfile.TemporaryDirectory() as tmp,override_settings(MEDIA_ROOT=tmp):
            r=self.client.post('/api/upload/',{'file':SimpleUploadedFile('a.txt',b'hello')}).json()
            self.assertEqual(self.client.get(r['url']).status_code,200)
            self.client.force_login(self.other);self.assertEqual(self.client.get(r['url']).status_code,404)

class BackupTests(TestCase):
    def test_roundtrip_and_tampering(self):
        import secrets
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source';encrypted=Path(tmp)/'sealed';restored=Path(tmp)/'restored';key=secrets.token_bytes(32)
            source.write_bytes(b'important data'*400000);encrypt(source,encrypted,key);decrypt(encrypted,restored,key)
            self.assertEqual(source.read_bytes(),restored.read_bytes())
            data=bytearray(encrypted.read_bytes());data[30]^=1;encrypted.write_bytes(data)
            with self.assertRaises(InvalidTag):decrypt(encrypted,restored,key)
    def test_truncation_rejected(self):
        import secrets
        from django.core.management import CommandError
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source';sealed=Path(tmp)/'sealed';key=secrets.token_bytes(32);source.write_bytes(b'hello');encrypt(source,sealed,key)
            sealed.write_bytes(sealed.read_bytes()[:-20])
            with self.assertRaises((InvalidTag,CommandError)):decrypt(sealed,Path(tmp)/'out',key)

class SetupTests(TestCase):
    @override_settings(DEBUG=True)
    def test_setup_only_local_and_once(self):
        self.assertEqual(self.client.get('/setup/',REMOTE_ADDR='192.0.2.1').status_code,302)
        self.assertEqual(self.client.get('/setup/',REMOTE_ADDR='127.0.0.1').status_code,200)
        r=self.client.post('/setup/',{'username':'me','password':'Unusual-test-password-239','confirm':'Unusual-test-password-239'},REMOTE_ADDR='127.0.0.1')
        self.assertEqual(r.status_code,302);self.assertEqual(get_user_model().objects.count(),1)
        self.assertEqual(self.client.get('/setup/').status_code,302)

class PushTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user('push-owner',password='testing-pass')
        self.client.force_login(self.user)
    def test_disallow_arbitrary_endpoints(self):
        response=self.client.post('/api/push/subscribe/',json.dumps({'endpoint':'https://127.0.0.1/private','keys':{'p256dh':'x','auth':'y'}}),content_type='application/json')
        self.assertEqual(response.status_code,400)
    def test_notification_idempotence(self):
        from unittest.mock import patch
        from django.core.management import call_command
        from django.utils import timezone
        from zoneinfo import ZoneInfo
        from hub.models import PushSubscription,PushDelivery
        now=timezone.now()
        Item.objects.create(owner=self.user,kind='event',data={'title':'Напоминание','start':(now+__import__('datetime').timedelta(minutes=14)).astimezone(ZoneInfo('Asia/Tomsk')).replace(tzinfo=None).isoformat(),'end':(now+__import__('datetime').timedelta(minutes=44)).astimezone(ZoneInfo('Asia/Tomsk')).replace(tzinfo=None).isoformat(),'reminder':15})
        PushSubscription.objects.create(owner=self.user,endpoint='https://fcm.googleapis.com/test',data={'endpoint':'https://fcm.googleapis.com/test'})
        with tempfile.TemporaryDirectory() as tmp,override_settings(BASE_DIR=Path(tmp)):
            call_command('initpush',stdout=io.StringIO())
            with patch('hub.management.commands.notify.webpush') as push:
                call_command('notify');call_command('notify');self.assertEqual(push.call_count,1)
        self.assertEqual(PushDelivery.objects.count(),1)

class RestoreCursorTests(TestCase):
    def test_future_cursor_is_not_silently_accepted(self):
        user=get_user_model().objects.create_user('restore-owner',password='testing-pass')
        self.client.force_login(user)
        r=self.client.post('/api/sync/',json.dumps({'operations':[],'since':999}),content_type='application/json')
        self.assertEqual(r.status_code,409)

class FullRestoreTests(TestCase):
    def test_restore_database_and_attachment(self):
        import sqlite3,secrets
        from django.core.management import call_command
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);db=root/'source.sqlite3';media=root/'media';media.mkdir();(media/'important.txt').write_text('Важный документ')
            with sqlite3.connect(db) as conn:
                conn.execute('CREATE TABLE notes (text TEXT)');conn.execute('INSERT INTO notes VALUES (?)',('Моя заметка',))
            key=root/'key';key.write_bytes(secrets.token_bytes(32));out=root/'backups';restored=root/'restored'
            with override_settings(BASE_DIR=root,MEDIA_ROOT=media,DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':str(db)}}):
                call_command('backup',key_file=str(key),output=str(out),stdout=io.StringIO())
                call_command('backup',key_file=str(key),check=str(next(out.glob('*.orbit'))),extract=str(restored),stdout=io.StringIO())
            with sqlite3.connect(restored/'db.sqlite3') as conn:self.assertEqual(conn.execute('SELECT text FROM notes').fetchone()[0],'Моя заметка')
            self.assertEqual((restored/'media/important.txt').read_text(),'Важный документ')
