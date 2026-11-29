"""Comptes utilisateur : mots de passe transitoires, jetons chiffrés côté serveur.
Les imports sont réservés et dédupliqués par plateforme ET compte. Aucun FIT écrit.
"""
import base64
from contextlib import closing, contextmanager
from datetime import datetime, timezone, timedelta
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from urllib.parse import urlencode, urlsplit
import uuid

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from garminconnect import Garmin
import requests
from starlette.concurrency import run_in_threadpool

router=APIRouter(prefix='/v1/accounts')
COOKIES={'garmin':'__Secure-app-sport-garmin-account','strava':'__Secure-app-sport-strava-account'}
MFA_COOKIE='__Secure-app-sport-garmin-mfa'
STATE_COOKIE='__Secure-app-sport-strava-state'
COOKIE_PATH='/v1/accounts/'
DAYS=7*86400
pending_mfa={}
pending_lock=threading.Lock()
transfer_lock=threading.Lock()
inspect_fit=None  # Fourni par l'application, lecteur FIT unique et vérifié CRC.


def key():
    secret=os.getenv('APP_SPORT_API_KEY','')
    if len(secret)<32:raise HTTPException(503,'Clé du serveur non configurée.')
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(('accounts:'+secret).encode()).digest()))


def digest(value):return hashlib.sha256(value.encode()).hexdigest()


@contextmanager
def db():
    path=Path(os.getenv('APP_SPORT_ACCOUNTS_DB','/data/accounts.sqlite3'))
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    with closing(sqlite3.connect(path,timeout=10)) as conn,conn:
        os.chmod(path,0o600)
        conn.execute('CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, provider TEXT NOT NULL, owner TEXT NOT NULL, label TEXT NOT NULL, tokens BLOB NOT NULL, expires REAL NOT NULL)')
        conn.execute('CREATE TABLE IF NOT EXISTS account_imports (owner TEXT NOT NULL, id TEXT NOT NULL, digest TEXT NOT NULL, status TEXT NOT NULL, activity_id TEXT, message TEXT NOT NULL, created REAL NOT NULL, PRIMARY KEY(owner,id), UNIQUE(owner,digest))')
        conn.execute('CREATE TABLE IF NOT EXISTS oauth_states (id TEXT PRIMARY KEY, expires REAL NOT NULL)')
        conn.execute('CREATE TABLE IF NOT EXISTS attempts (kind TEXT NOT NULL, created REAL NOT NULL)')
        conn.execute('DELETE FROM sessions WHERE expires<?',(time.time(),))
        conn.execute('DELETE FROM oauth_states WHERE expires<?',(time.time(),))
        conn.execute('DELETE FROM attempts WHERE created<?',(time.time()-900,))
        conn.commit()
        yield conn


def origin(request):
    allowed=[s.strip() for s in os.getenv('ALLOWED_ORIGINS','').split(',') if s.strip()]
    if request.headers.get('origin') not in allowed:raise HTTPException(403,'Origine de connexion refusée.')
    key()


def rate(kind,limit=8,seconds=900):
    with db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute('SELECT count(*) FROM attempts WHERE kind=? AND created>?',(kind,time.time()-seconds)).fetchone()[0]>=limit:raise HTTPException(429,'Trop de tentatives. Patiente avant de réessayer.')
        conn.execute('INSERT INTO attempts VALUES (?,?)',(kind,time.time()))


async def body(request,maximum=800_000):
    if request.headers.get('content-type','').split(';')[0]!='application/json':raise HTTPException(415,'JSON requis.')
    raw=bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw)>maximum:raise HTTPException(413,'Demande trop volumineuse.')
    try:return json.loads(raw)
    except Exception:raise HTTPException(422,'Demande illisible.') from None


def cookie(response,name,value,seconds):
    response.set_cookie(name,value,max_age=seconds,path=COOKIE_PATH,secure=True,httponly=True,samesite='lax')


def forget_cookie(response,name):
    response.delete_cookie(name,path=COOKIE_PATH,secure=True,httponly=True,samesite='lax')


def session(request,provider,required=True):
    if provider not in COOKIES:raise HTTPException(404,'Plateforme inconnue.')
    token=request.cookies.get(COOKIES[provider],'')
    with db() as conn:
        row=conn.execute('SELECT id,owner,label,tokens,expires FROM sessions WHERE id=? AND provider=? AND expires>?',(digest(token),provider,time.time())).fetchone() if token else None
    if row:
        try:return dict(id=row[0],owner=row[1],label=row[2],tokens=json.loads(key().decrypt(row[3])),expires=row[4])
        except (InvalidToken,ValueError):pass
    if required:raise HTTPException(401,'Connecte ton compte '+provider.capitalize()+' avant l’envoi.')
    return None


def connect(request,provider,identity,label,tokens,response=None):
    token=secrets.token_urlsafe(32)
    old=request.cookies.get(COOKIES[provider],'')
    with db() as conn:
        if old:conn.execute('DELETE FROM sessions WHERE id=? AND provider=?',(digest(old),provider))
        conn.execute('INSERT INTO sessions VALUES (?,?,?,?,?,?)',(digest(token),provider,digest(provider+':'+str(identity)),str(label)[:160],key().encrypt(json.dumps(tokens).encode()),time.time()+DAYS))
    response=response or JSONResponse({'status':'connected','label':str(label)[:160]})
    cookie(response,COOKIES[provider],token,DAYS)
    return response


def save_tokens(account,tokens):
    with db() as conn:conn.execute('UPDATE sessions SET tokens=? WHERE id=?',(key().encrypt(json.dumps(tokens).encode()),account['id']))


def new_garmin():
    account=Garmin()  # Ne jamais utiliser GARMIN_EMAIL/PASSWORD/GARMINTOKENS ici.
    account.garth.configure(timeout=20,retries=0)
    return account


def finish_garmin(request,account):
    profile=account.garth.profile
    if not isinstance(profile,dict) or not (profile.get('profileId') or profile.get('displayName')):raise ValueError('Profil non confirmé')
    response=connect(request,'garmin',profile.get('profileId') or profile['displayName'],profile.get('fullName') or profile.get('displayName'),{'garth':account.garth.dumps()})
    forget_cookie(response,MFA_COOKIE)
    return response


def garmin_login(request,email,password):
    try:
        account=new_garmin()
        result=account.garth.login(email,password,return_on_mfa=True)
        # Les réponses HTTP intermédiaires ne doivent pas garder le formulaire.
        last=getattr(account.garth,'last_resp',None)
        if last is not None:
            for response in [last]+list(getattr(last,'history',[])):
                if getattr(response,'request',None) is not None:response.request.body=None
        if result[0]=='needs_mfa':
            token=secrets.token_urlsafe(32)
            with pending_lock:
                for item in list(pending_mfa):
                    if pending_mfa[item]['expires']<time.time():del pending_mfa[item]
                if len(pending_mfa)>=16:raise HTTPException(429,'Trop de connexions en attente.')
                pending_mfa[digest(token)]={'account':account,'state':result[1],'expires':time.time()+300}
            def expire():
                with pending_lock:pending_mfa.pop(digest(token),None)
            timer=threading.Timer(300,expire);timer.daemon=True;timer.start()
            response=JSONResponse({'status':'mfa_required','message':'Saisis le code de vérification envoyé par Garmin.'})
            cookie(response,MFA_COOKIE,token,300)
            return response
        return finish_garmin(request,account)
    except HTTPException:raise
    except Exception:raise HTTPException(401,'Connexion Garmin refusée ou indisponible. Vérifie tes identifiants ou réessaie plus tard.') from None


@router.post('/garmin/login')
async def login(request:Request):
    origin(request);rate('garmin-login')
    data=await body(request,4096)
    if not isinstance(data,dict) or set(data)!={'email','password'} or not isinstance(data['email'],str) or '@' not in data['email'] or len(data['email'])>254 or not isinstance(data['password'],str) or not 1<=len(data['password'])<=512:raise HTTPException(422,'Adresse Garmin et mot de passe requis.')
    return await run_in_threadpool(garmin_login,request,data['email'].strip(),data['password'])


@router.post('/garmin/mfa')
async def mfa(request:Request):
    origin(request);rate('garmin-mfa')
    data=await body(request,1024)
    if not isinstance(data,dict) or set(data)!={'code'} or not isinstance(data['code'],str) or not data['code'].isdigit() or not 4<=len(data['code'])<=10:raise HTTPException(422,'Code Garmin invalide.')
    with pending_lock:item=pending_mfa.pop(digest(request.cookies.get(MFA_COOKIE,'')),None)
    if not item or item['expires']<time.time():raise HTTPException(401,'Vérification expirée. Reconnecte ton compte Garmin.')
    def resume():
        try:
            item['account'].resume_login(item['state'],data['code'])
            return finish_garmin(request,item['account'])
        except Exception:raise HTTPException(401,'Code Garmin refusé ou expiré. Reconnecte ton compte.') from None
    return await run_in_threadpool(resume)


def strava_configured():return bool(os.getenv('STRAVA_CLIENT_ID','').isdigit() and os.getenv('STRAVA_CLIENT_SECRET'))


def public_url():
    value=os.getenv('APP_SPORT_PUBLIC_URL') or os.getenv('ALLOWED_ORIGINS','').split(',')[0].strip()
    url=urlsplit(value)
    if url.scheme!='https' or not url.netloc or url.path not in ('','/') or url.query or url.fragment or url.username or url.password:raise HTTPException(503,'Adresse HTTPS de retour Strava non configurée.')
    return value.rstrip('/')


def strava_request(method,path,**kwargs):
    # Domaine fixe, TLS vérifié, aucune relance automatique des créations.
    response=requests.request(method,'https://www.strava.com'+path,timeout=(10,30),allow_redirects=False,**kwargs)
    response.raise_for_status()
    if response.is_redirect:raise ValueError('Redirection inattendue')
    data=response.json()
    if not isinstance(data,dict):raise ValueError('Réponse inattendue')
    return data


@router.post('/strava/authorize')
def strava_authorize(request:Request):
    origin(request);rate('strava-login')
    if not strava_configured():raise HTTPException(503,'Strava doit être activé sur le serveur avec l’identifiant et le secret OAuth APP-SPORT.')
    state=secrets.token_urlsafe(32)
    with db() as conn:conn.execute('INSERT INTO oauth_states VALUES (?,?)',(digest(state),time.time()+600))
    params={'client_id':os.environ['STRAVA_CLIENT_ID'],'response_type':'code','redirect_uri':public_url()+'/v1/accounts/strava/callback','approval_prompt':'force','scope':'activity:write,activity:read_all','state':state}
    response=JSONResponse({'url':'https://www.strava.com/oauth/authorize?'+urlencode(params)})
    cookie(response,STATE_COOKIE,state,600)
    return response


@router.get('/strava/callback')
def strava_callback(request:Request):
    state=request.query_params.get('state','')
    supplied=request.cookies.get(STATE_COOKIE,'')
    if not state or not supplied or not secrets.compare_digest(state,supplied):raise HTTPException(400,'Retour Strava invalide. Recommence la connexion.')
    with db() as conn:
        removed=conn.execute('DELETE FROM oauth_states WHERE id=? AND expires>?',(digest(state),time.time())).rowcount
    if removed!=1:raise HTTPException(400,'Retour Strava expiré ou déjà utilisé.')
    failure=RedirectResponse(public_url()+'/?connexion=strava-refusee#manual',status_code=303)
    forget_cookie(failure,STATE_COOKIE)
    scopes=set(request.query_params.get('scope','').split(','))
    if request.query_params.get('error') or not {'activity:write','activity:read_all'}<=scopes:return failure
    try:
        code=request.query_params.get('code','')
        if not code or len(code)>2048:return failure
        tokens=strava_request('POST','/oauth/token',data={'client_id':os.environ['STRAVA_CLIENT_ID'],'client_secret':os.environ['STRAVA_CLIENT_SECRET'],'code':code,'grant_type':'authorization_code'})
        athlete=tokens['athlete'];identity=athlete['id']
        if not isinstance(identity,int) or not tokens.get('access_token') or not tokens.get('refresh_token'):raise ValueError()
        response=RedirectResponse(public_url()+'/?connexion=strava#manual',status_code=303)
        response=connect(request,'strava',identity,(athlete.get('firstname','')+' '+athlete.get('lastname','')).strip() or 'Compte Strava',{'access_token':tokens['access_token'],'refresh_token':tokens['refresh_token'],'expires_at':tokens['expires_at']},response)
        forget_cookie(response,STATE_COOKIE)
        return response
    except Exception:return failure


@router.get('/{provider}/status')
def status(provider:str,request:Request):
    account=session(request,provider,required=False)
    return {'connected':bool(account),'account_id':account['owner'] if account else None,'label':account['label'] if account else None,'configured':provider=='garmin' or strava_configured()}


@router.post('/{provider}/logout')
def logout(provider:str,request:Request):
    origin(request)
    if provider not in COOKIES:raise HTTPException(404,'Plateforme inconnue.')
    with db() as conn:conn.execute('DELETE FROM sessions WHERE id=? AND provider=?',(digest(request.cookies.get(COOKIES[provider],'')),provider))
    response=JSONResponse({'ok':True});forget_cookie(response,COOKIES[provider])
    if provider=='garmin':
        with pending_lock:pending_mfa.pop(digest(request.cookies.get(MFA_COOKIE,'')),None)
        forget_cookie(response,MFA_COOKIE)
    return response


def result(row):return dict(zip(['request_id','status','activity_id','message'],row))


def import_row(conn,owner,request_id):return conn.execute('SELECT id,status,activity_id,message FROM account_imports WHERE owner=? AND id=?',(owner,request_id)).fetchone()


def garmin_send(tokens,raw,summary):
    account=new_garmin();account.garth.loads(tokens['garth'])
    stream=io.BytesIO(raw);stream.name='seance.fit'
    reply=account.garth.upload(stream)  # FIT uniquement en mémoire.
    successes=reply.get('detailedImportResult',{}).get('successes',[])
    if len(successes)!=1:raise ValueError('Import non confirmé')
    identity=str(successes[0].get('internalId',''))
    if not identity.isascii() or not identity.isdigit() or len(identity)>30:raise ValueError('Identifiant invalide')
    updated={'garth':account.garth.dumps()}
    try:activity=account.get_activity(identity)
    except Exception:return identity,False,updated
    valid=str(activity.get('activityId'))==identity
    for expected,actual,tolerance in [('total_distance','distance',.11),('total_timer_time','duration',1.1),('total_calories','calories',1)]:
        value=activity.get(actual);valid=valid and isinstance(value,(int,float)) and abs(summary[expected]-value)<=tolerance
    kind={'rowing':'indoor_rowing','running':'treadmill_running','fitness_equipment':'elliptical'}[summary['sport']]
    valid=valid and activity.get('activityType',{}).get('typeKey')==kind
    try:
        start=datetime.fromisoformat(activity['startTimeGMT'].replace('Z','+00:00'))
        if start.tzinfo is None:start=start.replace(tzinfo=timezone.utc)
        valid=valid and abs((start-summary['start_time']).total_seconds())<=1.1
    except Exception:valid=False
    return identity,valid,updated


def strava_send(account,raw,summary,start_local):
    tokens=account['tokens']
    if tokens.get('expires_at',0)<time.time()+120:
        refreshed=strava_request('POST','/oauth/token',data={'client_id':os.environ['STRAVA_CLIENT_ID'],'client_secret':os.environ['STRAVA_CLIENT_SECRET'],'grant_type':'refresh_token','refresh_token':tokens['refresh_token']})
        tokens={k:refreshed[k] for k in ['access_token','refresh_token','expires_at']};save_tokens(account,tokens)
    headers={'Authorization':'Bearer '+tokens['access_token']}
    kind={'rowing':'Rowing','running':'Run','fitness_equipment':'Elliptical'}[summary['sport']]
    description='Séance saisie et vérifiée dans APP-SPORT. Calories affichées sur l’appareil : '+str(summary['total_calories'])+' kcal. Résumé sans trace GPS ni mesures moyennes inventées.'
    if isinstance(summary.get('total_strokes'),int):description+=' Nombre total de coups de rame : '+str(summary['total_strokes'])+'.'
    created=strava_request('POST','/api/v3/activities',headers=headers,data={'name':{'rowing':'Rameur','running':'Tapis de course','fitness_equipment':'Vélo elliptique'}[summary['sport']]+' — APP-SPORT','sport_type':kind,'start_date_local':start_local,'elapsed_time':round(summary['total_timer_time']),'distance':summary['total_distance'],'trainer':'true','description':description})
    identity=str(created.get('id',''))
    if not identity.isascii() or not identity.isdigit() or len(identity)>30:raise ValueError('Identifiant Strava invalide')
    try:activity=strava_request('GET','/api/v3/activities/'+identity,headers=headers)
    except Exception:return identity,False,tokens
    valid=str(activity.get('id'))==identity and activity.get('sport_type')==kind and abs(float(activity['distance'])-summary['total_distance'])<=.11 and abs(float(activity['elapsed_time'])-summary['total_timer_time'])<=1.1
    valid=valid and abs((datetime.fromisoformat(activity['start_date'].replace('Z','+00:00'))-summary['start_time']).total_seconds())<=1.1
    return identity,valid,tokens


def send(provider,account,request_id,raw,summary,start_local):
    if not transfer_lock.acquire(blocking=False):raise HTTPException(409,'Un envoi est déjà en cours. Patiente avant de réessayer.')
    owner=account['owner'];fingerprint=hashlib.sha256(raw).hexdigest()
    try:
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            prior=import_row(conn,owner,request_id)
            if prior:
                if conn.execute('SELECT digest FROM account_imports WHERE owner=? AND id=?',(owner,request_id)).fetchone()[0]!=fingerprint:raise HTTPException(409,'Référence déjà utilisée pour une autre séance.')
                return result(prior)
            same=conn.execute('SELECT id,status,activity_id,message FROM account_imports WHERE owner=? AND digest=?',(owner,fingerprint)).fetchone()
            if same:return result(same)
            if conn.execute('SELECT count(*) FROM account_imports WHERE owner=? AND created>?',(owner,time.time()-86400)).fetchone()[0]>=20:raise HTTPException(429,'Limite de 20 séances par compte et par jour atteinte.')
            conn.execute('INSERT INTO account_imports VALUES (?,?,?,?,?,?,?)',(owner,request_id,fingerprint,'pending',None,'Envoi réservé. Vérifier la plateforme avant une nouvelle tentative.',time.time()))
        identity=None
        try:
            identity,valid,tokens=garmin_send(account['tokens'],raw,summary) if provider=='garmin' else strava_send(account,raw,summary,start_local)
            save_tokens(account,tokens)
            state='verified' if valid else 'uncertain'
            message='Séance importée et vérifiée.' if valid else 'Activité envoyée ; ses valeurs doivent être vérifiées sur la plateforme.'
        except Exception:
            state='uncertain';message='Envoi non confirmé. Vérifie directement ton compte avant toute autre tentative. Aucun renvoi automatique ne sera effectué.'
        with db() as conn:conn.execute('UPDATE account_imports SET status=?,activity_id=?,message=? WHERE owner=? AND id=?',(state,identity,message,owner,request_id))
        return {'request_id':request_id,'status':state,'activity_id':identity,'message':message}
    finally:transfer_lock.release()


@router.post('/{provider}/imports')
async def import_workout(provider:str,request:Request):
    origin(request);account=session(request,provider);rate('import-requests',limit=30,seconds=60)
    data=await body(request)
    try:
        if not isinstance(data,dict) or set(data)!={'request_id','fit_base64','confirmed','start_local','utc_offset_minutes'} or data['confirmed'] is not True:raise ValueError()
        identity=str(uuid.UUID(data['request_id']));raw=base64.b64decode(data['fit_base64'],validate=True)
    except Exception:raise HTTPException(422,'Séance ou confirmation invalide.') from None
    summary=inspect_fit(raw)
    try:
        offset=data['utc_offset_minutes']
        if type(offset) is not int or not -840<=offset<=840 or not isinstance(data['start_local'],str) or len(data['start_local'])>32:raise ValueError()
        start=datetime.fromisoformat(data['start_local'])
        if start.tzinfo is not None:raise ValueError()
        start=start.replace(tzinfo=timezone(timedelta(minutes=offset)))
        if abs((start-summary['start_time']).total_seconds())>1.1:raise ValueError()
    except Exception:raise HTTPException(422,'La date locale ne correspond pas au début de la séance.') from None
    response=await run_in_threadpool(send,provider,account,identity,raw,summary,start.isoformat())
    return JSONResponse(response,status_code=200 if response['status']=='verified' else 202)


@router.get('/{provider}/imports/{request_id}')
def import_status(provider:str,request_id:str,request:Request):
    account=session(request,provider)
    with db() as conn:row=import_row(conn,account['owner'],request_id)
    if not row:raise HTTPException(404,'Aucun envoi trouvé pour ce compte.')
    return result(row)


def install(app,reader):
    global inspect_fit
    inspect_fit=reader;app.include_router(router)
