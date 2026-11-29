"""Fixture de navigateur : vrais comptes/HTTP/FIT/SQLite, plateformes simulées."""
import time
from datetime import datetime, timezone
from accounts_test import service, FakeGarmin

app=service.app
service.accounts.Garmin=FakeGarmin
created=[]


def strava(method,path,**kwargs):
    if path=='/oauth/token':return {'athlete':{'id':321,'firstname':'Compte','lastname':'Strava de test'},'access_token':'test-strava-token','refresh_token':'test-strava-refresh','expires_at':time.time()+3600}
    if method=='POST' and path=='/api/v3/activities':
        created.append(kwargs['data']);return {'id':98765}
    if method=='GET' and path=='/api/v3/activities/98765':
        data=created[-1]
        return {'id':98765,'sport_type':data['sport_type'],'distance':data['distance'],'elapsed_time':data['elapsed_time'],'start_date':datetime.fromisoformat(data['start_date_local']).astimezone(timezone.utc).isoformat()}
    raise RuntimeError('Appel fournisseur non prévu')


service.accounts.strava_request=strava


@app.get('/__test/accounts')
def state():return {'garmin_calls':FakeGarmin.calls,'strava_created':created}
