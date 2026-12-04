(function(){
'use strict';
let session=null,loggingIn=false,disconnecting=false,authJob=null,authEpoch=0;const $=id=>document.getElementById(id);
const local=window.APP_SPORT_VISION_CONFIG?.engine==='local';
if(local){
 document.querySelector('.sub').textContent='Version smartphone • OCR local gratuit • analyse automatique';
 document.querySelector('#automatic h2').textContent='📷 Reconnaissance locale gratuite';
 document.querySelector('#automatic .card > p').textContent='La prise ou le choix d’une photo déclenche automatiquement sa lecture sur ton serveur privé. Les images des vidéos sont également extraites et analysées automatiquement. Aucune clé API et aucun abonnement ne sont nécessaires. Photographie les écrans récapitulatifs après l’arrêt de la séance. Le lecteur est spécialisé pour les écrans numériques ; un petit libellé illisible reste non renseigné. Vérifie chaque résultat avant de remplir le formulaire.';
 $('visionConnection').querySelector('h3').textContent='Connexion au serveur OCR local';
 $('visionConnection').querySelector('p').textContent='Aucune image ne quitte ton réseau domestique. Utilise pdo et la clé d’accès de ton service personnel, pas le mot de passe Garmin.';
 $('visionUsername').value='pdo';
 $('visionPassword').parentElement.firstChild.nodeValue='Clé du service personnel (la même que pour l’envoi Garmin)';
 $('visionLoginButton').textContent='Connecter ce téléphone une première fois';
 $('visionLogout').textContent='Déconnecter la reconnaissance';
 $('visionConsent').checked=true;$('visionConsent').parentElement.hidden=true;
 $('analyze').textContent='Relancer la reconnaissance';
 $('visionApply').textContent='Vérifier la séance reconnue';
}
function base(){const value=window.APP_SPORT_VISION_CONFIG?.backendURL;if(!value)throw Error('Le serveur d’analyse IA n’est pas configuré. La saisie manuelle reste disponible.');let u;try{u=new URL(value);}catch{throw Error('Adresse du serveur d’analyse invalide.');}if(u.username||u.password||u.search||u.hash||u.pathname!=='/'&&u.pathname!=='')throw Error('Adresse du serveur d’analyse invalide.');if(u.protocol!=='https:'&&!(u.protocol==='http:'&&['localhost','127.0.0.1'].includes(u.hostname)))throw Error('Le serveur d’analyse doit utiliser HTTPS.');return u.origin;}
function status(text){$('visionAuthStatus').textContent=text;}
function active(){return Boolean(!disconnecting&&session&&session.expires_at>Date.now()+5000);}
function refresh(){const signedIn=active();$('visionLogout').hidden=!signedIn;if(local)$('visionLogin').hidden=signedIn;status(signedIn?(local?'Connecté au serveur OCR local. Connexion mémorisée pendant sept jours sur ce navigateur.':'Connecté au service IA. Autorisation conservée seulement dans cette page.'):window.APP_SPORT_VISION_CONFIG?.backendURL?(local?'Connecte ce téléphone une première fois avec pdo et la clé personnelle.':'Connecte-toi au service d’analyse APP-SPORT. Ce compte est indépendant de Garmin.'):'Serveur IA non configuré. La saisie manuelle et l’export restent disponibles.');}
async function call(path,body,{signal,token}={}){
 const epoch=authEpoch;let response;
 try{response=await fetch(base()+path,{method:'POST',mode:'cors',credentials:local?'same-origin':'omit',cache:'no-store',headers:{'Content-Type':'application/json',...(token?{Authorization:'Bearer '+token}:{})},body:JSON.stringify(body),signal});}
 catch(e){if(e.name==='AbortError')throw e;throw Error('Impossible de joindre le serveur de reconnaissance. Vérifie la connexion.');}
 let data;try{data=await response.json();}catch{throw Error('Réponse du serveur invalide.');}
 if(!response.ok){if(response.status===401&&epoch===authEpoch){session=null;refresh();}const retry=response.headers.get('Retry-After'),error=Error((data.error?.message||'Analyse indisponible.')+(retry?' Attente minimale : '+retry+' secondes.':''));error.status=response.status;throw error;}return data;
}
function acceptSession(result,epoch){
 if(epoch!==authEpoch)return false;
 if(typeof result.token!=='string'||!Number.isFinite(result.expires_at))throw Error('Session invalide.');
 session={token:result.token,expires_at:result.expires_at};refresh();
 if(local)window.dispatchEvent(new Event('vision-ready'));
 return active();
}
async function restore(){
 if(active())return true;if(!local||disconnecting)return false;
 if(authJob)return authJob;
 const epoch=authEpoch;status('Connexion automatique au serveur local…');
 const job=(async()=>{try{return acceptSession(await call('/v1/session',{}),epoch);}catch(e){if(epoch===authEpoch&&e.status!==401)status(e.message);return false;}})();
 authJob=job;try{return await job;}finally{if(authJob===job)authJob=null;}
}
$('visionLogin').onsubmit=async event=>{
 event.preventDefault();if(loggingIn||disconnecting||window.ocrBusy?.())return;
 loggingIn=true;const epoch=++authEpoch,button=$('visionLoginButton');button.disabled=true;
 const password=$('visionPassword').value;$('visionPassword').value='';let job;
 try{base();if(authJob)await authJob;job=(async()=>acceptSession(await call('/v1/session',{username:$('visionUsername').value,password}),epoch))();authJob=job;await job;}
 catch(e){if(epoch===authEpoch)status(e.message);}
 finally{if(authJob===job)authJob=null;loggingIn=false;button.disabled=false;}
};
$('visionLogout').onclick=async()=>{
 if(disconnecting)return;disconnecting=true;++authEpoch;
 window.dispatchEvent(new Event('vision-logout'));
 try{if(authJob)await authJob;if(local)await call('/v1/logout',{});session=null;disconnecting=false;refresh();}
 catch(e){disconnecting=false;refresh();status('Déconnexion impossible : '+e.message+' Réessaie lorsque le serveur est joignable.');}
};
async function jpeg(frame){const image=new Image();image.src=frame.src;await image.decode();if(/^data:image\/jpeg;base64,/.test(frame.src)&&image.naturalWidth<=1600&&image.naturalHeight<=1600&&frame.src.length<=2800000)return frame.src;const canvas=document.createElement('canvas'),scale=Math.min(1,1600/image.naturalWidth,1600/image.naturalHeight);canvas.width=Math.round(image.naturalWidth*scale);canvas.height=Math.round(image.naturalHeight*scale);const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(image,0,0,canvas.width,canvas.height);const result=canvas.toDataURL('image/jpeg',.9);if(result.length>2800000)throw Error('Une image est trop volumineuse. Réduis le nombre ou la taille des images.');return result;}
window.SportVisionClient={local,connectionReady:()=>restore(),async analyze(frames,equipment,signal){base();if(!await restore()){session=null;refresh();throw Error(local?'Connecte ce téléphone une première fois au serveur local.':'Connecte-toi au service IA avant l’analyse.');}if(!$('visionConsent').checked)throw Error('Confirme l’envoi des images au service IA avant l’analyse.');if(frames.length<1||frames.length>12)throw Error('Choisis entre 1 et 12 images.');const images=[];for(let i=0;i<frames.length;i++){if(signal.aborted)throw new DOMException('Analyse annulée','AbortError');images.push({id:'img-'+(i+1),timestamp_seconds:Number.isFinite(frames[i].time)?frames[i].time:null,data_url:await jpeg(frames[i])});}if(signal.aborted)throw new DOMException('Analyse annulée','AbortError');const body={equipment_hint:equipment,source_kind:frames.some(f=>f.origin==='video')?'video':'photo',images};if(JSON.stringify(body).length>10*1024*1024)throw Error('Trop d’images pour une seule analyse.');let data;try{data=await call('/v1/analyze',body,{signal,token:session.token});}catch(e){if(!local||e.status!==401||signal.aborted||!await restore())throw e;data=await call('/v1/analyze',body,{signal,token:session.token});}return {result:SportVisionContract.validate(data.result,images.map(i=>i.id)),images,...(local?{diagnostics:data.diagnostics}:{} )};}};
refresh();if(local)restore();
})();
