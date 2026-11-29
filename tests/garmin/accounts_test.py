"""API/cookies/SQLite/FIT réels. Garmin et Strava simulés ; aucun compte réel."""
import base64
from datetime import datetime
import io
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit, parse_qs
import uuid
from fastapi.testclient import TestClient
from service_test import service, fixture

accounts=service.accounts


class FakeGarmin:
    calls=[]
    logins=[]
    summaries={}

    def __init__(self):self.garth=self;self.identity=None;self.last_resp=None
    def configure(self,**kwargs):pass
    def login(self,email,password,return_on_mfa):
        self.logins.append((email,password));self.identity=email
        if password=='wrong':raise RuntimeError('secret-provider-response')
        self.last_resp=SimpleNamespace(request=SimpleNamespace(body=password),history=[SimpleNamespace(request=SimpleNamespace(body=password))])
        if password=='mfa':return 'needs_mfa',{'client':self}
        return 'token1','token2'
    def resume_login(self,state,code):
        if code!='123456':raise RuntimeError('secret-code')
    @property
    def profile(self):return {'profileId':self.identity,'fullName':'Utilisateur '+self.identity,'displayName':self.identity}
    def dumps(self):return json.dumps({'identity':self.identity,'token':'private-garmin-token'})
    def loads(self,tokens):self.identity=json.loads(tokens)['identity']
    def upload(self,stream):
        assert isinstance(stream,io.BytesIO)
        summary=service.inspect_fit(stream.getvalue());self.calls.append(self.identity)
        identity=str(1000+len(self.calls));self.summaries[identity]=summary
        if summary['total_distance']==9999:raise RuntimeError('secret-token-timeout')
        return {'detailedImportResult':{'successes':[{'internalId':identity}]}}
    def get_activity(self,identity):
        s=self.summaries[identity]
        return {'activityId':identity,'distance':s['total_distance'],'duration':s['total_timer_time'],'calories':s['total_calories'],'startTimeGMT':s['start_time'].isoformat(),'activityType':{'typeKey':{'rowing':'indoor_rowing','running':'treadmill_running','fitness_equipment':'elliptical'}[s['sport']]}}


class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.fit=fixture()
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.origin={'Origin':'https://local.test'}
        self.env=patch.dict(os.environ,{'APP_SPORT_API_KEY':'test-only-account-encryption-key-0123456789','APP_SPORT_ACCOUNTS_DB':self.folder.name+'/accounts.sqlite3','ALLOWED_ORIGINS':'https://local.test','GARMIN_EMAIL':'wrong-server-account@example.invalid','GARMIN_PASSWORD':'wrong-server-password','GARMINTOKENS':'/never-use-personal-token-store','STRAVA_CLIENT_ID':'123','STRAVA_CLIENT_SECRET':'private-strava-client-secret'})
        self.env.start();FakeGarmin.calls=[];FakeGarmin.logins=[];FakeGarmin.summaries={}
        self.provider=patch.object(accounts,'Garmin',FakeGarmin);self.provider.start()
        self.web=TestClient(service.app,base_url='https://local.test');self.other=TestClient(service.app,base_url='https://local.test')
        self.strava_calls=[]
        def strava(method,path,**kwargs):
            self.strava_calls.append((method,path,kwargs))
            if path=='/oauth/token':
                return {'athlete':{'id':321,'firstname':'Utilisateur','lastname':'Strava'},'access_token':'private-access-token','refresh_token':'private-refresh-token','expires_at':time.time()+3600}
            if method=='POST' and path=='/api/v3/activities':return {'id':12345}
            if method=='GET' and path=='/api/v3/activities/12345':return {'id':12345,'sport_type':'Rowing','distance':2312,'elapsed_time':921,'start_date':'2026-11-25T08:00:00Z'}
            raise AssertionError((method,path))
        self.strava=patch.object(accounts,'strava_request',side_effect=strava);self.strava.start()
    def tearDown(self):
        self.web.close();self.other.close();self.strava.stop();self.provider.stop();self.env.stop();self.folder.cleanup()
        accounts.pending_mfa.clear()
    def login(self,client=None,email='one@example.invalid',password='private-user-password'):
        return (client or self.web).post('/v1/accounts/garmin/login',headers=self.origin,json={'email':email,'password':password})
    def payload(self,fit=None):return {'request_id':str(uuid.uuid4()),'fit_base64':fit or self.fit,'confirmed':True,'start_local':'2026-11-25T09:00','utc_offset_minutes':60}
    def send(self,provider='garmin',payload=None,client=None):return (client or self.web).post('/v1/accounts/'+provider+'/imports',headers=self.origin,json=payload or self.payload())
    def strava_login(self):
        start=self.web.post('/v1/accounts/strava/authorize',headers=self.origin,json={});self.assertEqual(start.status_code,200,start.text)
        query=parse_qs(urlsplit(start.json()['url']).query)
        self.assertNotIn(os.environ['STRAVA_CLIENT_SECRET'],start.text)
        callback='/v1/accounts/strava/callback?'+__import__('urllib.parse',fromlist=['urlencode']).urlencode({'state':query['state'][0],'code':'code-one-use','scope':'activity:write,activity:read_all'})
        response=self.web.get(callback,follow_redirects=False);self.assertEqual(response.status_code,303,response.text)
        self.assertIn('connexion=strava#',response.headers['location'])
        return callback
    def test_login_is_user_specific_encrypted_and_remembered(self):
        response=self.login();self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(FakeGarmin.logins,[('one@example.invalid','private-user-password')])
        header=response.headers['set-cookie'];self.assertIn('HttpOnly',header);self.assertIn('Secure',header);self.assertIn('Max-Age=604800',header)
        status=self.web.get('/v1/accounts/garmin/status').json();self.assertTrue(status['connected']);self.assertIn('one@example.invalid',status['label'])
        raw=Path(self.folder.name+'/accounts.sqlite3').read_bytes()
        for secret in [b'private-user-password',b'private-garmin-token',b'wrong-server-password']:self.assertNotIn(secret,raw)
        self.assertFalse(any(Path(self.folder.name).glob('*.fit')))
        self.assertEqual(self.web.post('/v1/accounts/garmin/logout',headers=self.origin,json={}).status_code,200)
        self.assertFalse(self.web.get('/v1/accounts/garmin/status').json()['connected'])
    def test_mfa_from_phone_no_password_written(self):
        response=self.login(password='mfa');self.assertEqual(response.json()['status'],'mfa_required')
        context=next(iter(accounts.pending_mfa.values()))['account'].last_resp
        self.assertIsNone(context.request.body);self.assertIsNone(context.history[0].request.body)
        self.assertFalse(self.web.get('/v1/accounts/garmin/status').json()['connected'])
        completed=self.web.post('/v1/accounts/garmin/mfa',headers=self.origin,json={'code':'123456'})
        self.assertEqual(completed.json()['status'],'connected');self.assertTrue(self.web.get('/v1/accounts/garmin/status').json()['connected'])
        self.assertEqual(self.web.post('/v1/accounts/garmin/mfa',headers=self.origin,json={'code':'123456'}).status_code,401)
    def test_accounts_cannot_read_or_deduplicate_each_others_sessions(self):
        self.login();self.login(self.other,'two@example.invalid')
        first=self.send().json();self.assertEqual(first['status'],'verified')
        self.assertEqual(self.other.get('/v1/accounts/garmin/imports/'+first['request_id']).status_code,404)
        second=self.send(client=self.other).json();self.assertEqual(second['status'],'verified');self.assertEqual(len(FakeGarmin.calls),2)
        self.assertEqual(self.send().json(),first);self.assertEqual(len(FakeGarmin.calls),2)
        self.login(email='one@example.invalid');self.assertEqual(self.send().json(),first)
    def test_no_auth_origin_or_confirmation_no_provider_upload(self):
        self.assertEqual(self.send().status_code,401)
        self.assertEqual(self.web.post('/v1/accounts/garmin/login',json={'email':'x@y','password':'test'}).status_code,403)
        self.login();payload=self.payload();payload['confirmed']=False
        self.assertEqual(self.send(payload=payload).status_code,422)
        payload=self.payload();payload['utc_offset_minutes']=0
        self.assertEqual(self.send(payload=payload).status_code,422)
        self.assertEqual(FakeGarmin.calls,[])
    def test_uncertain_import_is_never_resent(self):
        self.login();payload=self.payload(fixture(distance='9999'))
        response=self.send(payload=payload);self.assertEqual(response.status_code,202);self.assertEqual(response.json()['status'],'uncertain');self.assertNotIn('secret-token',response.text)
        self.send(payload=payload);self.send(payload=self.payload(fixture(distance='9999')));self.assertEqual(len(FakeGarmin.calls),1)
    def test_login_failures_expiration_and_key_rotation(self):
        failed=self.login(password='wrong');self.assertEqual(failed.status_code,401);self.assertNotIn('secret-provider',failed.text)
        self.login()
        with patch.dict(os.environ,{'APP_SPORT_API_KEY':'rotated-key-private-0123456789abcdef'}):self.assertFalse(self.web.get('/v1/accounts/garmin/status').json()['connected'])
        with patch.object(accounts.time,'time',return_value=time.time()+8*86400):self.assertFalse(self.web.get('/v1/accounts/garmin/status').json()['connected'])
    def test_strava_oauth_scope_state_replay_and_creation_without_fit_file(self):
        callback=self.strava_login();self.assertEqual(self.web.get(callback,follow_redirects=False).status_code,400)
        self.assertTrue(self.web.get('/v1/accounts/strava/status').json()['connected'])
        result=self.send('strava').json();self.assertEqual(result['status'],'verified',result)
        creates=[c for c in self.strava_calls if c[0]=='POST' and c[1]=='/api/v3/activities'];self.assertEqual(len(creates),1)
        activity=creates[0][2]['data'];self.assertEqual(activity['distance'],2312);self.assertEqual(activity['elapsed_time'],921);self.assertEqual(activity['sport_type'],'Rowing');self.assertIn('126 kcal',activity['description']);self.assertIn('377',activity['description']);self.assertEqual(activity['start_date_local'],'2026-11-25T09:00:00+01:00')
        self.send('strava');self.assertEqual(len([c for c in self.strava_calls if c[1]=='/api/v3/activities']),1)
        raw=Path(self.folder.name+'/accounts.sqlite3').read_bytes()
        for value in [b'private-access-token',b'private-refresh-token',b'private-strava-client-secret']:self.assertNotIn(value,raw)
        self.assertFalse(any(Path(self.folder.name).glob('*.fit')))
    def test_strava_requires_configuration_and_valid_oauth_state(self):
        with patch.dict(os.environ,{'STRAVA_CLIENT_SECRET':''}):self.assertEqual(self.web.post('/v1/accounts/strava/authorize',headers=self.origin,json={}).status_code,503)
        self.assertEqual(self.web.get('/v1/accounts/strava/callback?state=forged&code=x').status_code,400);self.assertEqual(self.strava_calls,[])

    def test_strava_refused_scope_never_exchanges_code_or_connects(self):
        start=self.web.post('/v1/accounts/strava/authorize',headers=self.origin,json={})
        state=parse_qs(urlsplit(start.json()['url']).query)['state'][0]
        response=self.web.get('/v1/accounts/strava/callback',params={'state':state,'code':'test-code','scope':'read'},follow_redirects=False)
        self.assertIn('strava-refusee',response.headers['location']);self.assertEqual(self.strava_calls,[]);self.assertFalse(self.web.get('/v1/accounts/strava/status').json()['connected'])

    def test_strava_lost_verification_never_creates_again(self):
        self.strava_login();original=accounts.strava_request.side_effect
        def interrupted(method,path,**kwargs):
            if method=='GET' and path.startswith('/api/v3/activities/'):raise RuntimeError('private-token-do-not-leak')
            return original(method,path,**kwargs)
        accounts.strava_request.side_effect=interrupted
        first=self.send('strava');self.assertEqual(first.json()['status'],'uncertain');self.assertEqual(first.json()['activity_id'],'12345');self.assertNotIn('private-token',first.text)
        self.send('strava');self.assertEqual(len([c for c in self.strava_calls if c[0]=='POST' and c[1]=='/api/v3/activities']),1)

    def test_garmin_created_identifier_is_preserved_if_verification_is_lost(self):
        self.login()
        with patch.object(FakeGarmin,'get_activity',side_effect=RuntimeError('private-response')):
            reply=self.send().json()
        self.assertEqual(reply['status'],'uncertain');self.assertEqual(reply['activity_id'],'1001')
        self.send();self.assertEqual(len(FakeGarmin.calls),1)

    def test_request_id_reuse_with_changed_workout_is_refused(self):
        self.login();payload=self.payload();self.assertEqual(self.send(payload=payload).json()['status'],'verified')
        payload['fit_base64']=fixture(distance='2313')
        self.assertEqual(self.send(payload=payload).status_code,409);self.assertEqual(len(FakeGarmin.calls),1)

    def test_private_mode_disables_the_old_server_account(self):
        with patch.dict(os.environ,{'APP_SPORT_ENABLE_LEGACY_GARMIN':'0'}),patch.object(service,'client') as legacy:
            headers={**self.origin,'Authorization':'Bearer '+os.environ['APP_SPORT_API_KEY']}
            self.assertEqual(self.web.get('/v1/status',headers=headers).status_code,404)
            self.assertEqual(self.web.post('/v1/imports',headers=headers,json={'request_id':str(uuid.uuid4()),'fit_base64':self.fit,'confirmed':True}).status_code,404)
            self.login();self.assertEqual(self.send().json()['status'],'verified')
            legacy.assert_not_called()


if __name__=='__main__':unittest.main()
