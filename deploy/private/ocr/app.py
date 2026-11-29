"""Reconnaissance locale, sans API ni connexion sortante. Serveur personnel."""
import base64
import io
from contextlib import closing
import hashlib
import hmac
import json
import math
import os
import platform
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
import jsonschema
import cv2
import numpy as np
from PIL import Image, __version__ as pillow_version
from engine import analyze, decode

app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
analysis_lock=threading.Lock()
schema=json.loads(Path(__file__).with_name('schema.json').read_text())
DEVICE_COOKIE='__Secure-app-sport-ocr-device'
DEVICE_SECONDS=7*86400
ENGINE_REVISION=hashlib.sha256(Path(__file__).with_name('engine.py').read_bytes()).hexdigest()


class Error(Exception):
    def __init__(self,status,message):self.status=status;self.message=message


@app.middleware('http')
async def protect(request,call_next):
    try:response=await call_next(request)
    except Error as error:response=JSONResponse({'error':{'message':error.message}},status_code=error.status)
    except Exception:response=JSONResponse({'error':{'message':'Reconnaissance locale indisponible. Les valeurs manuelles sont conservées.'}},status_code=503)
    response.headers['Cache-Control']='no-store'
    response.headers['X-Content-Type-Options']='nosniff'
    return response


def secret():
    key=os.getenv('APP_SPORT_API_KEY','')
    if len(key)<32:raise Error(503,'Clé du service personnel non configurée.')
    return key


def quota(kind,amount=1,limit=20,seconds=60):
    path=Path(os.getenv('OCR_DB','/data/ocr.sqlite3'));path.parent.mkdir(parents=True,exist_ok=True)
    period=int(time.time())//seconds;counter=f'{kind}:{period}'
    with closing(sqlite3.connect(path,timeout=5)) as db,db:
        os.chmod(path,0o600)
        db.execute('CREATE TABLE IF NOT EXISTS quota (id TEXT PRIMARY KEY,n INTEGER NOT NULL,expires INTEGER NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT n FROM quota WHERE id=?',(counter,)).fetchone();prior=row[0] if row else 0
        if prior+amount>limit:raise Error(429,'Limite de reconnaissance atteinte. Réessaie plus tard.')
        db.execute('INSERT OR REPLACE INTO quota VALUES (?,?,?)',(counter,prior+amount,(period+2)*seconds))
        db.execute('DELETE FROM quota WHERE expires<?',(int(time.time()),))


def b64(raw):return base64.urlsafe_b64encode(raw).decode().rstrip('=')


def signed(kind,seconds):
    expires=int(time.time())+seconds
    body=b64(json.dumps({'kind':kind,'exp':expires,'nonce':secrets.token_urlsafe(16)}).encode())
    signature=b64(hmac.digest(secret().encode(),body.encode(),'sha256'))
    return body+'.'+signature,expires


def verify(token,kind,maximum):
    try:
        if not isinstance(token,str) or len(token)>2048:return False
        body,signature=token.split('.')
        expected=b64(hmac.digest(secret().encode(),body.encode(),'sha256'))
        payload=json.loads(base64.urlsafe_b64decode(body+'='*((-len(body))%4)))
        now=time.time()
        return hmac.compare_digest(signature,expected) and payload['kind']==kind and now<payload['exp']<=now+maximum+1
    except Exception:return False


def issue():
    token,expires=signed('access',900)
    return {'token':token,'expires_at':expires*1000}


def authenticated(request):
    token=request.headers.get('Authorization','').removeprefix('Bearer ')
    if not verify(token,'access',900):raise Error(401,'Connecte-toi au service de reconnaissance locale.')


async def body(request,maximum):
    if request.headers.get('content-type','').split(';')[0]!='application/json':raise Error(415,'JSON requis.')
    raw=bytearray()
    async for part in request.stream():
        raw.extend(part)
        if len(raw)>maximum:raise Error(413,'Trop d’images dans la demande.')
    try:return json.loads(raw)
    except Exception:raise Error(422,'Demande illisible.') from None


def origin(request):
    if request.headers.get('Origin') not in os.getenv('ALLOWED_ORIGINS','').split(','):raise Error(403,'Origine non autorisée.')


@app.get('/health')
def health():return {'engine':'local','configured':len(os.getenv('APP_SPORT_API_KEY',''))>=32,'external_api':False}


@app.post('/v1/session')
async def session(request:Request):
    origin(request);secret()
    data=await body(request,2048)
    if data=={}:
        if not verify(request.cookies.get(DEVICE_COOKIE),'device',DEVICE_SECONDS):raise Error(401,'Connecte ce téléphone une première fois avec pdo et la clé personnelle.')
        return issue()
    quota('login',limit=10,seconds=900)
    if not isinstance(data,dict) or set(data)!={'username','password'} or data.get('username')!='pdo' or not isinstance(data.get('password'),str) or not hmac.compare_digest(data['password'].encode(),secret().encode()):raise Error(401,'Utilise pdo et la clé du service personnel, pas le mot de passe Garmin.')
    response=JSONResponse(issue())
    device,_=signed('device',DEVICE_SECONDS)
    response.set_cookie(DEVICE_COOKIE,device,max_age=DEVICE_SECONDS,path='/v1/',secure=True,httponly=True,samesite='strict')
    return response


@app.post('/v1/logout')
def logout(request:Request):
    origin(request)
    response=JSONResponse({'ok':True})
    response.delete_cookie(DEVICE_COOKIE,path='/v1/',secure=True,httponly=True,samesite='strict')
    return response


def validate(data):
    if not isinstance(data,dict) or set(data)!={'equipment_hint','source_kind','images'} or data['equipment_hint'] not in ('rameur','tapis','elliptique') or data['source_kind'] not in ('photo','video'):raise Error(422,'Type de séance invalide.')
    if not isinstance(data['images'],list) or not 1<=len(data['images'])<=12:raise Error(422,'Choisir de 1 à 12 images.')
    images=[];ids=set()
    for image in data['images']:
        try:
            if set(image)!={'id','timestamp_seconds','data_url'} or not isinstance(image['id'],str) or not 1<=len(image['id'])<=40 or image['id'] in ids:raise ValueError()
            stamp=image['timestamp_seconds']
            if stamp is not None and (not isinstance(stamp,(int,float)) or not math.isfinite(stamp) or not 0<=stamp<=600):raise ValueError()
            prefix,encoded=image['data_url'].split(',',1)
            if prefix not in ('data:image/jpeg;base64','data:image/png;base64') or len(encoded)>2_800_000:raise ValueError()
            raw=base64.b64decode(encoded,validate=True)
            # Décodage borné avant toute opération OCR ; pas d'URL distante.
            decode(raw);ids.add(image['id']);images.append((image['id'],raw))
        except Exception:raise Error(422,'Image ou référence d’image invalide.') from None
    return images


def run_analysis(images,equipment):
    try:
        quota('analysis-minute',limit=2)
        quota('analysis-day',limit=20,seconds=86400)
        quota('images-day',amount=len(images),limit=60,seconds=86400)
        result=analyze(images,equipment)
        jsonschema.validate(result,schema)
        allowed={identity for identity,_ in images}
        for value in result['readings']+result['unclassified_readings']:
            if not set(value['source_image_ids'])<=allowed:raise ValueError('Source invalide')
        received=[]
        for identity,raw in images:
            with Image.open(io.BytesIO(raw)) as image:
                received.append({'id':identity,'sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'width':image.width,'height':image.height})
        return {'result':result,'diagnostics':{
            'engine_revision':ENGINE_REVISION,
            'runtime':{'architecture':platform.machine(),'numpy':np.__version__,'opencv':cv2.__version__,'pillow':pillow_version},
            'received_images':received
        }}
    except TimeoutError:raise Error(504,'Analyse trop longue. Réduis le nombre d’images ou complète les valeurs manuellement.') from None


@app.post('/v1/analyze')
async def recognize(request:Request):
    origin(request);authenticated(request);quota('ingress',limit=20)
    if not analysis_lock.acquire(blocking=False):raise Error(429,'Une analyse est déjà en cours. Patiente avant de réessayer.')
    try:
        data=await body(request,10*1024*1024);images=validate(data)
        return await run_in_threadpool(run_analysis,images,data['equipment_hint'])
    finally:analysis_lock.release()
