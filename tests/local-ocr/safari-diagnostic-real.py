"""Rejoue les octets exacts du diagnostic Safari, sans fournisseur simulé.
Usage : python tests/local-ocr/safari-diagnostic-real.py APP-SPORT-diagnostic.zip
Le média reste hors Git. Les valeurs de référence restent dans le test seulement.
"""
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch
import xml.etree.ElementTree as ET
from zipfile import ZipFile
from fastapi.testclient import TestClient

ROOT=Path(__file__).resolve().parents[2]
if len(sys.argv)!=2 or not Path(sys.argv[1]).is_file():
    raise SystemExit('NON EXÉCUTÉ : fournir le vrai ZIP de diagnostic Safari.')
with ZipFile(sys.argv[1]) as archive:
    if any(i.file_size>12*1024*1024 for i in archive.infolist()):raise ValueError('Archive trop grande')
    assert archive.testzip() is None
    raw=archive.read('image-1.jpg')
    captured=json.loads(archive.read('resultat.json'))
    metadata=json.loads(archive.read('diagnostic.json'))
digest=hashlib.sha256(raw).hexdigest()
assert digest=='c3896d39b9ed3970601ba89bb41eb4280ad2596821fd62f91607fac1a1526eab'
assert metadata['backend']['received_images'][0]['sha256']==digest
assert any(r['quantity']=='distance' and r['value'] is None for r in captured['readings'])
sys.path.insert(0,str(ROOT/'deploy/private/ocr'))
spec=importlib.util.spec_from_file_location('safari_real_api',ROOT/'deploy/private/ocr/app.py')
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{
    'APP_SPORT_API_KEY':'test-only-safari-diagnostic-key-0123456789',
    'ALLOWED_ORIGINS':'https://local.test','OCR_DB':folder+'/ocr.sqlite3'
}),TestClient(api.app,base_url='https://local.test') as client:
    origin={'Origin':'https://local.test'}
    login=client.post('/v1/session',headers=origin,json={'username':'pdo','password':os.environ['APP_SPORT_API_KEY']})
    assert login.status_code==200
    response=client.post('/v1/analyze',headers={**origin,'Authorization':'Bearer '+login.json()['token']},json={
        'equipment_hint':'rameur','source_kind':'photo',
        'images':[{'id':'img-1','timestamp_seconds':None,'data_url':'data:image/jpeg;base64,'+base64.b64encode(raw).decode()}]
    })
    assert response.status_code==200,response.text
    reply=response.json()
assert reply['diagnostics']['received_images'][0]['sha256']==digest
result=reply['result']
expected={'duration':'15:21','distance':'2312','energy':'126','stroke_count':'377','resistance':'6','pace':'0:00','cadence':'0','power':'0'}
for quantity,value in expected.items():
    assert any(r['quantity']==quantity and r['value']==value and r['status']=='readable' for r in result['readings']),(quantity,result)
assert result['machine_state']=='paused'
assert any(r['quantity']=='distance' and r['unit']=='m' and r['aggregation']=='cumulative' for r in result['readings'])
for quantity in ['pace','cadence','power']:
    assert any(r['quantity']==quantity and r['aggregation']=='instantaneous' for r in result['readings'])
assert not any(r['quantity']=='heart_rate' and r['value'] is not None for r in result['readings'])
mapped=json.loads(subprocess.check_output(['node','-e',"""
const fs=require('node:fs');globalThis.SportVisionContract=require('./vision-contract.js');
const {formValues}=require('./vision-results.js'),{build}=require('./tcx.js');
const result=JSON.parse(fs.readFileSync(0,'utf8')),values=formValues(result,'rameur').values;
const xml=build({...values,eq:'rameur',start:'2026-11-13T09:00:00Z',extra:{totalStrokes:values.totalStrokes,resistance:values.resistance}}).xml;
process.stdout.write(JSON.stringify({values,xml}));
"""],input=json.dumps(result).encode(),cwd=ROOT))
assert mapped['values']['distance']==2312 and mapped['values']['unit']=='m'
assert all(k not in mapped['values'] for k in ['heart','strokes','pace','power'])
xml=ET.fromstring(mapped['xml']);ns={'g':'http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2'}
for name,value in [('DistanceMeters','2312.0'),('TotalTimeSeconds','921'),('Calories','126')]:
    assert xml.find('.//g:'+name,ns).text==value
assert not xml.findall('.//g:AverageHeartRateBpm',ns)
report={'source_sha256':digest,'captured_runtime':metadata['backend'],'before':captured,'after':reply,'form_values':mapped['values'],'tcx':mapped['xml'],'scope':'Vraie API et vrai OCR ; JPEG Safari exact, sans redimensionnement ni réencodage. Aucun import Garmin ni appel externe. Exécution locale, pas sur le serveur ARM physique.'}
out=ROOT/'real-vision-results';out.mkdir(exist_ok=True)
(out/'safari-diagnostic.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print('PASS JPEG Safari exact : échec archivé confirmé ; 2312 m, 15:21, 126 kcal, 377 coups, niveau 6, PAUSE, zéros instantanés après correction. Formulaire et TCX vérifiés. Aucune donnée inventée, aucun fournisseur simulé.')
