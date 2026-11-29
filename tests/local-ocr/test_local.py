"""Tests du moteur sans API. Les médias réels sont testés séparément."""
import base64
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from PIL import Image
from fastapi.testclient import TestClient

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'deploy/private/ocr'))
import engine
spec=importlib.util.spec_from_file_location('ocr_api',ROOT/'deploy/private/ocr/app.py')
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)


def segment_mask(text):
    """Écran synthétique uniquement : aucune photo de l'utilisateur modifiée."""
    import numpy as np
    pieces={0:'abcdef',1:'bc',2:'abdeg',3:'abcdg',4:'bcfg',5:'acdfg',6:'acdefg',7:'abc',8:'abcdefg',9:'abcdfg'}
    rectangles={'a':(8,4,24,7),'b':(29,12,7,21),'c':(29,42,7,21),'d':(8,65,24,7),'e':(3,42,7,21),'f':(3,12,7,21),'g':(8,34,24,7)}
    mask=np.zeros((80,len(text)*44+10),dtype=bool)
    for index,char in enumerate(text):
        for segment in pieces[int(char)]:
            x,y,w,h=rectangles[segment];mask[y:y+h,5+index*44+x:5+index*44+x+w]=True
    return mask


class LocalTests(unittest.TestCase):
    def test_segments_read_unmemorized_numbers(self):
        for text in list('0123456789')+['237','1964','580']:
            self.assertEqual(engine.digits(segment_mask(text)),text,text)

    def test_meters_reads_left_shifted_numbers_and_thin_top_segments(self):
        import cv2
        import numpy as np
        # Le cadrage historique à .78 coupe le premier chiffre de ces
        # compteurs. Les nombres sont arbitraires, pas ceux de la séance.
        for text in ['2378','1964','5806','8097','9147','1230']:
            with self.subTest(text=text):
                screen=np.full((300,600,3),(0,0,220),dtype=np.uint8)
                mask=cv2.resize(segment_mask(text).astype(np.uint8),(139,62),interpolation=cv2.INTER_NEAREST).astype(bool)
                screen[42:104,456:595][mask]=255
                # Le détecteur de l'écran et le lecteur numérique sont réels ;
                # seuls les petits libellés sont fournis par la fixture.
                with patch.object(engine,'ocr',side_effect=list(engine.PROFILE)):
                    result=engine.rower(screen,'synthetic')
                item=next(r for r in result['readings'] if r['quantity']=='distance')
                self.assertEqual((item['value'],item['unit'],item['aggregation']),(text,'m','cumulative'))

    def test_meters_rejects_clipped_digit_instead_of_reading_its_remainder(self):
        import cv2
        import numpy as np
        screen=np.full((300,600,3),(0,0,220),dtype=np.uint8)
        mask=cv2.resize(segment_mask('8097').astype(np.uint8),(139,62),interpolation=cv2.INTER_NEAREST).astype(bool)
        screen[42:104,456:595][mask]=255
        # Un 8 tronqué peut ressembler à un 3. Le bord doit être vérifié
        # avant la lecture, même si les géométries s'accordent sur le 3.
        self.assertIsNone(engine.meters(screen,(.78,.13,.995,.35)))

    def test_white_label_fragment_is_excluded_without_erasing_digit_segments(self):
        import cv2
        import numpy as np
        for text,color in [('2378',(255,255,255)),('8097',(255,255,255)),('2378',(128,185,255)),('8097',(128,185,255))]:
            with self.subTest(text=text,color=color):
                screen=np.full((300,600,3),(0,0,220),dtype=np.uint8)
                # Le cartouche déborde sous la limite .13 du profil.
                screen[25:47,480:570]=color
                mask=cv2.resize(segment_mask(text).astype(np.uint8),(139,52),interpolation=cv2.INTER_NEAREST).astype(bool)
                screen[50:102,456:595][mask]=255
                with patch.object(engine,'ocr',side_effect=list(engine.PROFILE)):
                    result=engine.rower(screen,'synthetic-label')
                item=next(r for r in result['readings'] if r['quantity']=='distance')
                self.assertEqual(item['value'],text)

    def test_missing_rower_distance_remains_blank_and_explicit(self):
        raw=base64.b64decode(self.image['data_url'].split(',')[1])
        with patch.object(engine,'rower',return_value={'readings':[engine.reading('distance',None,'m','cumulative','METERS','img-1')],'machine_state':'unknown'}):
            result=engine.analyze([('img-1',raw)],'rameur')
        self.assertIsNone(result['readings'][0]['value'])
        self.assertTrue(any('Distance METERS non reconnue' in warning for warning in result['warnings']))

    def test_conflicting_measurements_never_choose_the_largest(self):
        first=engine.reading('distance','237','m','cumulative','METERS','img-1')
        second=engine.reading('distance','238','m','cumulative','METERS','img-2')
        raw=base64.b64decode(self.image['data_url'].split(',')[1])
        with patch.object(engine,'rower',side_effect=[{'readings':[first],'machine_state':'unknown'},{'readings':[second],'machine_state':'unknown'}]):
            result=engine.analyze([('img-1',raw),('img-2',raw)],'rameur')
        self.assertEqual(result['readings'][0]['value'],None)
        self.assertEqual(result['readings'][0]['status'],'conflicting')
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.key='test-only-private-key-0123456789abcdef'
        self.env=patch.dict(os.environ,{'APP_SPORT_API_KEY':self.key,'ALLOWED_ORIGINS':'https://local.test','OCR_DB':self.folder.name+'/ocr.sqlite3'})
        self.env.start();self.web=TestClient(api.app,base_url='https://local.test')
        self.origin={'Origin':'https://local.test'}
        stream=io.BytesIO();Image.new('RGB',(10,10),'white').save(stream,format='PNG')
        self.image={'id':'img-1','timestamp_seconds':None,'data_url':'data:image/png;base64,'+base64.b64encode(stream.getvalue()).decode()}
        self.body={'images':[self.image],'equipment_hint':'rameur','source_kind':'photo'}

    def tearDown(self):self.web.close();self.env.stop();self.folder.cleanup()

    def login(self):
        response=self.web.post('/v1/session',headers=self.origin,json={'username':'pdo','password':self.key})
        self.assertEqual(response.status_code,200,response.text)
        return {**self.origin,'Authorization':'Bearer '+response.json()['token']}

    def test_missing_decimal_or_clock_separator_is_never_reconstructed(self):
        self.assertIsNone(engine.validated_value('distance','1356','km'))
        self.assertEqual(engine.validated_value('distance','1.356','km'),'1.356')
        self.assertEqual(engine.validated_value('distance','1356','m'),'1356')
        self.assertIsNone(engine.validated_value('duration','1519','mm:ss'))
        self.assertIsNone(engine.validated_value('duration','15:60','mm:ss'))

    def test_shared_contract_has_not_drifted(self):
        expected=subprocess.check_output(['node','-e',"process.stdout.write(JSON.stringify(require('./vision-contract.js').schema))"],cwd=ROOT)
        self.assertEqual(api.schema,json.loads(expected))

    def test_default_deployment_is_offline_and_bounded(self):
        import shutil
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)
            for name in ['compose.yaml','compose.openai.yaml']:
                shutil.copy(ROOT/'deploy/private'/name,path/name)
            (path/'.env').write_text('APP_SPORT_LAN_HOST=192.168.1.110\nAPP_SPORT_API_KEY=test-only-private-key-0123456789abcdef\n')
            (path/'.vision.env').write_text('OPENAI_API_KEY=test-only-not-an-api-key\n')
            command=['docker','compose','-f',str(path/'compose.yaml')]
            config=json.loads(subprocess.check_output(command+['config','--format','json']))
            service=config['services']['vision']
            self.assertEqual(int(service['mem_limit']),512*1024*1024)
            self.assertEqual(int(service['memswap_limit']),512*1024*1024)
            self.assertEqual(service['cpus'],.75)
            self.assertFalse(service.get('ports'))
            self.assertEqual(set(service['networks']),{'ocr-offline'})
            self.assertTrue(config['networks']['ocr-offline']['internal'])
            paid=json.loads(subprocess.check_output(command+['-f',str(path/'compose.openai.yaml'),'config','--format','json']))
            self.assertIn('default',paid['services']['vision']['networks'])
            self.assertEqual(paid['services']['web']['environment']['APP_SPORT_RECOGNITION_ENGINE'],'openai')

    def test_authentication_origin_and_redaction(self):
        self.assertEqual(self.web.post('/v1/analyze',headers=self.origin,json=self.body).status_code,401)
        response=self.web.post('/v1/session',headers=self.origin,json={'username':'pdo','password':'incorrect'})
        self.assertEqual(response.status_code,401);self.assertNotIn(self.key,response.text)
        self.assertEqual(self.web.post('/v1/session',json={}).status_code,403)
        headers=self.login();self.assertEqual(self.web.post('/v1/analyze',headers=headers,json=self.body).status_code,200)

    def test_blank_image_never_becomes_session_data(self):
        response=self.web.post('/v1/analyze',headers=self.login(),json=self.body)
        result=response.json()['result']
        self.assertEqual(result['readings'],[]);self.assertEqual(result['machine_state'],'unknown')
        self.assertTrue(result['warnings'])
        self.assertEqual(response.headers['cache-control'],'no-store')

    def test_diagnostics_identify_actual_image_and_engine_without_credentials(self):
        response=self.web.post('/v1/analyze',headers=self.login(),json=self.body)
        self.assertEqual(response.status_code,200)
        metadata=response.json()['diagnostics']
        raw=base64.b64decode(self.image['data_url'].split(',')[1])
        self.assertEqual(metadata['received_images'],[{'id':'img-1','sha256':hashlib.sha256(raw).hexdigest(),'bytes':len(raw),'width':10,'height':10}])
        self.assertEqual(metadata['engine_revision'],hashlib.sha256((ROOT/'deploy/private/ocr/engine.py').read_bytes()).hexdigest())
        self.assertEqual(set(metadata['runtime']),{'architecture','numpy','opencv','pillow'})
        self.assertNotIn(self.key,json.dumps(metadata));self.assertNotIn('token',metadata)

    def test_invalid_images_remote_urls_and_size_rejected(self):
        headers=self.login()
        for change in [{'data_url':'https://example.invalid/image.jpg'},{'data_url':'data:image/png;base64,AAAA'},{'timestamp_seconds':-1}]:
            payload={**self.body,'images':[{**self.image,**change}]}
            self.assertEqual(self.web.post('/v1/analyze',headers=headers,json=payload).status_code,422)
        self.assertEqual(self.web.post('/v1/analyze',headers=headers,json={**self.body,'images':[self.image]*13}).status_code,422)

    def test_tampered_and_expired_tokens_rejected(self):
        headers=self.login();headers['Authorization']+='tampered'
        self.assertEqual(self.web.post('/v1/analyze',headers=headers,json=self.body).status_code,401)
        headers=self.login()
        with patch.object(api.time,'time',return_value=10_000_000_000):
            self.assertEqual(self.web.post('/v1/analyze',headers=headers,json=self.body).status_code,401)

    def test_device_cookie_restores_access_without_key_and_logout_forgets_it(self):
        self.login()
        cookie=self.web.cookies.get(api.DEVICE_COOKIE)
        self.assertTrue(cookie);self.assertNotIn(self.key,cookie)
        restored=self.web.post('/v1/session',headers=self.origin,json={})
        self.assertEqual(restored.status_code,200)
        self.assertTrue(api.verify(restored.json()['token'],'access',900))
        self.assertFalse(api.verify(cookie,'access',900))
        self.assertFalse(api.verify(restored.json()['token'],'device',api.DEVICE_SECONDS))
        logout=self.web.post('/v1/logout',headers=self.origin,json={})
        self.assertEqual(logout.status_code,200)
        self.assertEqual(self.web.post('/v1/session',headers=self.origin,json={}).status_code,401)

    def test_device_cookie_flags_tampering_expiry_and_key_rotation(self):
        response=self.web.post('/v1/session',headers=self.origin,json={'username':'pdo','password':self.key})
        header=response.headers['set-cookie']
        for flag in ['HttpOnly','Secure','SameSite=strict','Max-Age=604800','Path=/v1/']:self.assertIn(flag,header)
        cookie=self.web.cookies.get(api.DEVICE_COOKIE)
        self.assertTrue(api.verify(cookie,'device',api.DEVICE_SECONDS))
        self.assertFalse(api.verify(cookie+'tampered','device',api.DEVICE_SECONDS))
        with patch.object(api.time,'time',return_value=10_000_000_000):
            self.assertFalse(api.verify(cookie,'device',api.DEVICE_SECONDS))
        with patch.dict(os.environ,{'APP_SPORT_API_KEY':'another-private-key-0123456789abcdef'}):
            self.assertFalse(api.verify(cookie,'device',api.DEVICE_SECONDS))

    def test_single_analysis_and_persistent_limits(self):
        headers=self.login();entered=threading.Event();release=threading.Event()
        real=api.analyze
        def slow(*args):entered.set();release.wait(5);return real(*args)
        with patch.object(api,'analyze',side_effect=slow),ThreadPoolExecutor(2) as executor:
            first=executor.submit(self.web.post,'/v1/analyze',headers=headers,json=self.body)
            try:
                self.assertTrue(entered.wait(5))
                self.assertEqual(self.web.post('/v1/analyze',headers=headers,json=self.body).status_code,429)
            finally:release.set()
            self.assertEqual(first.result().status_code,200)
        self.assertEqual(self.web.post('/v1/analyze',headers=headers,json=self.body).status_code,200)
        self.assertEqual(self.web.post('/v1/analyze',headers=headers,json=self.body).status_code,429)

    def test_photo_orientation_and_bomb_size(self):
        stream=io.BytesIO();Image.new('RGB',(2100,10)).save(stream,format='PNG')
        with self.assertRaises(ValueError):engine.decode(stream.getvalue())


if __name__=='__main__':unittest.main()
