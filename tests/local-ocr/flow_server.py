"""Fixture de parcours UI : vraie API/cookies, réponse OCR explicitement simulée."""
import importlib.util
from pathlib import Path
import sys

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'deploy/private/ocr'))
spec=importlib.util.spec_from_file_location('local_flow_api',root/'deploy/private/ocr/app.py')
api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
app=api.app
state={'calls':0,'batches':[],'sessions':0}
real_issue=api.issue


def short_first_session():
    state['sessions']+=1
    result=real_issue()
    if state['sessions']==1:result['expires_at']=(api.time.time()+10)*1000
    return result


api.issue=short_first_session


def simulated(images,equipment):
    state['calls']+=1;state['batches'].append(len(images))
    readings=[]
    for quantity,value,unit,label in [('duration','15:21','mm:ss','TIME'),('distance','2312','m','METERS'),('energy','126','kcal','CALORIES')]:
        readings.append(dict(quantity=quantity,value=value,unit=unit,label=label,raw_text=value,status='readable',confidence='high',aggregation='cumulative',source_image_ids=[images[0][0]]))
    return dict(schema_version='1.0',equipment='rowing',machine_state='paused',readings=readings,unclassified_readings=[],warnings=[])


api.analyze=simulated


@app.get('/__test/state')
def get_state():return state
