"""OCR local conservateur : géométrie des chiffres, OCR des libellés uniquement.
Les dispositions sont des profils d'écrans, jamais des valeurs de séances.
"""
import io
import re
import subprocess
import time
import cv2
import numpy as np
from PIL import Image, ImageOps
cv2.setNumThreads(1)

PATTERNS = dict(zip(['1111110','0110000','1101101','1111001','0110011','1011011','1011111','1110000','1111111','1111011'], '0123456789'))
BOXES = [(.25,.02,.75,.15),(.68,.17,.98,.43),(.68,.58,.98,.83),(.20,.87,.75,.99),(.02,.58,.30,.83),(.02,.17,.30,.43),(.20,.43,.75,.58)]
PROFILE = {
 'TIME': ((.575,.045,.675,.13),(.54,.13,.755,.35),'duration','mm:ss','cumulative'),
 'METERS': ((.80,.045,.955,.13),(.75,.13,.995,.35),'distance','m','cumulative'),
 'STROKES': ((.795,.375,.965,.46),(.79,.45,.995,.675),'stroke_count','count','cumulative'),
 'CALORIES': ((.79,.69,.97,.775),(.84,.775,.995,.985),'energy','kcal','cumulative'),
 'LEVEL': ((.045,.345,.16,.435),(.08,.43,.18,.66),'resistance','level','setting'),
 'TIME/500M': ((.02,.035,.18,.125),(.005,.12,.19,.35),'pace','min/500m','instantaneous'),
 'SPM': ((.22,.035,.30,.125),(.22,.13,.33,.35),'cadence','spm','instantaneous'),
 'WATTS': ((.03,.66,.17,.74),(.09,.735,.19,.97),'power','W','instantaneous'),
}


def decode(raw):
    with Image.open(io.BytesIO(raw)) as im:
        if im.format not in ('JPEG','PNG') or max(im.size)>2048 or im.width*im.height>4_194_304:
            raise ValueError('Image trop grande ou format non pris en charge.')
        return np.array(ImageOps.exif_transpose(im).convert('RGB'))


def runs(values):
    edges=np.diff(np.pad(np.asarray(values,dtype=np.int8),(1,1)))
    return list(zip(np.where(edges==1)[0],np.where(edges==-1)[0]))


def attempt(mask,shear,style="lcd",column_fraction=.08):
    height,width=mask.shape
    out=np.zeros((height,width+int(np.ceil(height*shear))+1),dtype=bool)
    for y in range(height):
        shift=round(y*shear);out[y,shift:shift+width]=mask[y]
    columns=runs(out.sum(axis=0)>=max(2,height*column_fraction))
    if not 1<=len(columns)<=10:return None
    glyphs=[]
    for x0,x1 in columns:
        ys=np.where(out[:,x0:x1].any(axis=1))[0]
        if len(ys):glyphs.append((x0,x1,int(ys[0]),int(ys[-1])+1))
    maxh=max((b-t for _,_,t,b in glyphs),default=0)
    if maxh<height*.6:return None
    baseline=max(b for _,_,t,b in glyphs if b-t>=maxh*.75)
    result=''
    for x0,x1,y0,y1 in glyphs:
        glyph=out[y0:y1,x0:x1];h,w=glyph.shape
        if h<maxh*.4 and y1<baseline-maxh*.35:continue
        if h<maxh*.65 and w<maxh*.22:
            parts=runs(glyph.any(axis=1))
            if len(parts)==2 and all(b-a>=2 for a,b in parts):result+=':';continue
            if len(parts)==1 and h<maxh*.25 and y1>baseline-maxh*.2:result+='.';continue
            return None
        if h<maxh*.75:return None
        def density(box):
            l,t,r,b=box
            z=glyph[round(t*h):round(b*h),round(l*w):round(r*w)]
            return float(z.mean()) if z.size else 0
        if w/h<(.38 if style=='led' else .28):
            if density((0,.15,1,.4))<.4 or density((0,.6,1,.85))<.4:return None
            result+='1';continue
        if not .3<=w/h<=(.95 if style=='led' else .8):return None
        boxes=BOXES if style=='lcd' else [(.25,.02,.75,.15),(.80,.20,.98,.36),(.80,.64,.98,.78),(.20,.87,.75,.99),(.02,.64,.18,.78),(.02,.20,.18,.36),(.20,.43,.75,.58)]
        bits=''.join('1' if (d:=density(box))>.4 else '0' if d<.25 else '?' for box in boxes)
        if bits not in PATTERNS:return None
        result+=PATTERNS[bits]
    return result


def digits(mask,style="lcd",column_fraction=.08):
    # Deux géométries doivent donner exactement la même lecture. Toute
    # lecture concurrente est refusée ; aucun segment manquant n'est complété.
    rows=runs(mask.any(axis=1));height=mask.shape[0]
    if len(rows)>=2:
        if rows[0][0]<=1 and rows[0][1]-rows[0][0]<=height*.06 and rows[1][0]-rows[0][1]>=2:mask[:rows[0][1]]=False
        if rows[-1][1]>=height-1 and rows[-1][1]-rows[-1][0]<=height*.06 and rows[-1][0]-rows[-2][1]>=2:mask[rows[-1][0]:]=False
    readings={}
    for shear in [.05,.075,.1,.125]:
        text=attempt(mask,shear,style,column_fraction)
        if text is not None:readings[text]=readings.get(text,0)+1
    if len(readings)!=1:return None
    value,count=next(iter(readings.items()))
    return value if count>=2 else None


def meters(screen,box):
    # Le premier chiffre peut commencer à gauche du cartouche METERS.
    # Garder les segments horizontaux fins : les supprimer peut transformer
    # un 7 en 1. Un chiffre coupé au bord n'est jamais accepté comme complet.
    mask=foreground(crop(screen,box))
    threshold=max(2,mask.shape[0]*.025)
    if mask[:,:2].sum(axis=0).max()>=threshold or mask[:,-2:].sum(axis=0).max()>=threshold:return None
    return digits(trim_rows(mask),column_fraction=.025)


def trim_rows(mask):
    rows=np.flatnonzero(mask.any(axis=1))
    return mask[rows[0]:rows[-1]+1].copy() if len(rows) else mask


def label_bottom(screen,box,components):
    # Chercher le cartouche blanc entier, au-delà du rectangle de recherche
    # OCR. Son bas peut déborder dans la zone numérique avec la perspective.
    height,width=screen.shape[:2];l,t,r,b=box
    candidates=[(int(area),int(y+h)) for x,y,w,h,area in components
                if l*width<=x+w/2<=r*width and t*height<=y+h/2<=b*height
                and w>=(r-l)*width*.5 and w/h>1.5]
    return (max(candidates)[1]+1)/height if candidates else 0


def ocr(image,timeout=3):
    if not image.size:return ''
    if image.dtype==bool:image=(~image).astype(np.uint8)*255
    if image.ndim==3:image=cv2.cvtColor(image,cv2.COLOR_RGB2GRAY)
    scale=min(6,max(2,80/max(1,image.shape[0])))
    image=cv2.resize(image,None,fx=scale,fy=scale,interpolation=cv2.INTER_CUBIC)
    image=cv2.copyMakeBorder(image,12,12,12,12,cv2.BORDER_CONSTANT,value=255)
    ok,encoded=cv2.imencode('.png',image)
    if not ok:return ''
    try:
        completed=subprocess.run(['tesseract','stdin','stdout','-l','eng','--psm','7'],input=encoded.tobytes(),capture_output=True,timeout=timeout,check=True)
        return completed.stdout.decode('utf-8',errors='replace').strip()
    except (subprocess.SubprocessError,OSError):return ''


def foreground(image):
    colors=image.astype(np.float32);r,g,b=colors[:,:,0],colors[:,:,1],colors[:,:,2]
    return (colors.max(axis=2)>100)&(colors.min(axis=2)>colors.max(axis=2)*.55)&(b>g*.8)&(b>r*.8)


def crop(image,rect):
    h,w=image.shape[:2];l,t,r,b=rect
    return image[round(t*h):round(b*h),round(l*w):round(r*w)].copy()


def reading(quantity,value,unit,aggregation,label,image_id):
    return dict(quantity=quantity,aggregation=aggregation,value=value,unit=unit,label=label,raw_text=value if value is not None else 'non reconnu',status='readable' if value is not None else 'unreadable',confidence='high' if value is not None else 'low',source_image_ids=[image_id])


def rower(image,image_id):
    r,g,b=[image[:,:,i].astype(np.int16) for i in range(3)]
    mask=((b>95)&(b-r>50)&(b-g>35)).astype(np.uint8)
    n,_,stats,_=cv2.connectedComponentsWithStats(mask,8)
    candidates=[]
    for x,y,w,h,area in stats[1:]:
        if area>image.shape[0]*image.shape[1]*.025 and 1.4<w/h<3.2 and area/(w*h)>.2 and w>70 and h>35:candidates.append((area,x,y,w,h))
    if not candidates:return None
    _,x,y,w,h=max(candidates);screen=image[y:y+h,x:x+w]
    # Le cartouche est clair mais peut être bleuté après le décodage HEIC
    # de Safari. Un seuil de gris neutre le fragmentait et perdait son bas.
    # Cette tolérance sert uniquement à délimiter le cartouche : les chiffres
    # gardent leur masque strict et leur validation indépendante.
    white=(screen.max(axis=2)>145)&(screen.min(axis=2)>screen.max(axis=2)*.45)
    _,_,label_components,_=cv2.connectedComponentsWithStats(white.astype(np.uint8),8)
    labels={};bottoms={}
    for name,(label_box,_,*rest) in PROFILE.items():
        region=crop(screen,label_box)
        # Le texte bleu sur cartouche blanc doit être isolé du bord bleu.
        white=(region.min(axis=2)>145)&(region.min(axis=2)>region.max(axis=2)*.65)
        ys,xs=np.where(white)
        if len(xs):
            inset=max(2,round((ys.max()-ys.min()+1)*.08));region=region[ys.min()+inset:ys.max()+1-inset,xs.min()+inset:xs.max()+1-inset]
        text=ocr(region)
        labels[name]=re.sub('[^A-Z0-9]','',text.upper())==re.sub('[^A-Z0-9]','',name)
        bottoms[name]=label_bottom(screen,label_box,label_components[1:])
    if not all(labels.get(name) for name in ['TIME','METERS','STROKES','CALORIES']):return None
    result=[]
    for name,(_,box,quantity,unit,aggregation) in PROFILE.items():
        if labels[name]:
            l,t,r,b=box;box=(l,max(t,bottoms[name]),r,b)
            value=None
            if box[1]<box[3]:
                value=meters(screen,box) if quantity=='distance' else digits(trim_rows(foreground(crop(screen,box))),column_fraction=.08 if quantity in ('duration','pace') else .025)
            if value and quantity in ('duration','pace') and not re.fullmatch(r'\d{1,3}:[0-5]\d',value):value=None
            if value and quantity not in ('duration','pace') and not value.isdigit():value=None
            result.append(reading(quantity,value,unit,aggregation,name,image_id))
    center=crop(screen,(.18,.72,.76,.99)).astype(np.float32)
    yellow=(center[:,:,1]>110)&(center[:,:,0]>center[:,:,1]*.7)&(center[:,:,2]<center[:,:,1]*.8)
    ys,xs=np.where(yellow)
    state='unknown'
    if len(xs):
        message=ocr(yellow[ys.min():ys.max()+1,xs.min():xs.max()+1])
        if re.sub('[^A-Z]','',message.upper())=='PAUSE':state='paused'
    return {'readings':result,'machine_state':state}


_mobile_model=None


def mobile_model():
    global _mobile_model
    if _mobile_model is None:
        import onnxruntime
        onnxruntime.disable_telemetry_events()
        from rapidocr_onnxruntime import RapidOCR
        _mobile_model=RapidOCR(intra_op_num_threads=1,inter_op_num_threads=1,det_limit_type="max",det_limit_side_len=1280)
    return _mobile_model


def validated_value(quantity,value,unit):
    if value is None:return None
    if quantity in ('duration','pace'):
        return value if re.fullmatch(r'[0-9]{1,3}:[0-5][0-9]',value) else None
    if quantity=='distance' and unit=='km':
        # Le profil de console utilise une distance décimale. Ne jamais
        # transformer un point perdu en kilomètres entiers ni l'ajouter.
        return value if re.fullmatch(r'[0-9]+\.[0-9]{1,3}',value) else None
    return value if re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',value) else None


def treadmill(image,image_id):
    hsv=cv2.cvtColor(image,cv2.COLOR_RGB2HSV)
    cyan=(hsv[:,:,0]>70)&(hsv[:,:,0]<125)&(hsv[:,:,1]>120)&(hsv[:,:,2]>120)
    h,w=cyan.shape
    joined=cv2.dilate(cyan.astype(np.uint8),cv2.getStructuringElement(cv2.MORPH_RECT,(max(3,w//10),max(3,h//120))))
    _,_,stats,_=cv2.connectedComponentsWithStats(joined,8)
    candidates=[]
    for x,y,ww,hh,area in stats[1:]:
        if hh>=h*.025 and ww>hh*1.2 and area>h*w*.002:candidates.append((area,x,y,ww,hh))
    if not candidates:return [],[]
    _,x,y,ww,hh=max(candidates)
    value=digits(cyan[y:y+hh,x:x+ww].copy(),'led')
    model=mobile_model()
    # Lecture du grand nombre en contexte ; les sorties non numériques ne
    # sont jamais remplacées par des chiffres ressemblants (ex. 日 vers 8).
    full,_=model(cv2.resize(cv2.cvtColor(image,cv2.COLOR_RGB2BGR),None,fx=min(1.5,1280/max(image.shape[:2])),fy=min(1.5,1280/max(image.shape[:2]))),use_cls=False)
    numeric=[]
    for box,text,confidence in full or []:
        ratio=min(1.5,1280/max(image.shape[:2]));cx=sum(p[0] for p in box)/4/ratio;cy=sum(p[1] for p in box)/4/ratio
        bh=(max(p[1] for p in box)-min(p[1] for p in box))/ratio
        if x<=cx<=x+ww and y<=cy<=y+hh and bh>hh*.5 and confidence>=.94 and re.fullmatch(r'\d+(?:[.:]\d+)*',text):numeric.append(text)
    if value is None and len(set(numeric))==1:value=numeric[0]
    if value is not None and any(other!=value for other in numeric):return [],[]
    # Grossir la bande d'affichage pour chercher les petits libellés. Une
    # sortie partielle telle que CLS n'est pas corrigée en CALS.
    words=[]
    # Les petits libellés se trouvent de part et d'autre du nombre. Les
    # grossir séparément évite que le grand nombre domine le détecteur.
    for l,r in [(0,max(1,x)),(max(0,x+int(ww*.72)),min(w,x+ww+hh))]:
        strip=image[max(0,y-hh//3):min(h,y+hh+hh//4),l:r]
        if not strip.size:continue
        scale=min(6,1280/max(strip.shape[:2]))
        strip=cv2.resize(strip,None,fx=scale,fy=scale)
        labels,_=model(cv2.cvtColor(strip,cv2.COLOR_RGB2BGR),use_cls=False,box_thresh=.3)
        words.extend(text for _,text,confidence in labels or [] if confidence>=.85)
    text=' '.join(words);tokens=set(re.findall(r'[A-Z]+',text.upper()))
    choices=[]
    if tokens&{'CALS','CAL','CALORIES','KCAL'}:choices.append(('energy','kcal' if 'KCAL' in tokens else 'unknown','cumulative'))
    if 'BPM' in tokens:choices.append(('heart_rate','bpm','instantaneous'))
    if 'TIME' in tokens and not re.search(r'500|/\s*M',text.upper()):choices.append(('duration','mm:ss','cumulative'))
    if 'KM' in tokens and not re.search(r'\b(?:SPEED|KPH|MPH)\b|\bKM\s*/?\s*H\b',text.upper()):choices.append(('distance','km','cumulative'))
    if value is not None and len(choices)==1:
        quantity,unit,aggregation=choices[0]
        value=validated_value(quantity,value,unit)
        return [reading(quantity,value,unit,aggregation,' '.join(sorted(tokens&{'CALS','CAL','CALORIES','KCAL','BPM','TIME','KM'})),image_id)],[]
    if value:
        return [],[dict(value=value,label=None,unit=None,source_image_ids=[image_id],reason='Petit libellé non confirmé : ne pas affecter cette valeur automatiquement.')]
    return [],[]


def analyze(images,equipment,deadline=150):
    began=time.monotonic();result=dict(schema_version='1.0',equipment={'rameur':'rowing','tapis':'treadmill','elliptique':'elliptical'}[equipment],machine_state='unknown',readings=[],unclassified_readings=[],warnings=['OCR local gratuit. Les mesures absentes ou ambiguës restent à vérifier ; aucune moyenne n’est déduite.'])
    states=set()
    for image_id,raw in images:
        if time.monotonic()-began>deadline:raise TimeoutError('Analyse trop longue.')
        image=decode(raw)
        found=rower(image,image_id) if equipment=='rameur' else None
        if found is not None:
            result['readings'].extend(found['readings']);states.add(found['machine_state'])
        elif equipment=='tapis':
            readings,unclassified=treadmill(image,image_id)
            result['readings'].extend(readings);result['unclassified_readings'].extend(unclassified)
    if equipment=='elliptique':result['warnings'].append('Profil elliptique non disponible dans ce moteur local : compléter manuellement.')
    if states=={'paused'}:result['machine_state']='paused'
    # Réunir les répétitions et refuser un choix arbitraire entre deux chiffres.
    merged={}
    for item in result['readings']:
        key=(item['quantity'],item['aggregation'])
        if key not in merged:merged[key]=item;continue
        prior=merged[key];prior['source_image_ids']=list(dict.fromkeys(prior['source_image_ids']+item['source_image_ids']))
        if prior['value']!=item['value'] or prior['unit']!=item['unit']:prior.update(value=None,status='conflicting',confidence='low')
    result['readings']=list(merged.values())
    if equipment=='rameur' and not any(item['quantity']=='distance' and item['status']=='readable' for item in result['readings']):result['warnings'].append('Distance METERS non reconnue : aucun total de distance ne sera renseigné automatiquement. Vérifier que tous les chiffres du compteur sont visibles et nets.')
    if any(item['unit']=='unknown' for item in result['readings']):result['warnings'].append('Une unité reste non confirmée : vérifier le champ correspondant avant export.')
    if result['unclassified_readings']:result['warnings'].append('Des chiffres sont lisibles sans libellé confirmé. Ils ne sont pas affectés automatiquement.')
    if not result['readings']:result['warnings'].append('Aucun chiffre avec libellé confirmé. Compléter la séance manuellement.')
    result['unclassified_readings']=result['unclassified_readings'][:16]
    return result
