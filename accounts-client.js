/* Connexion au compte choisi. Mots de passe en mémoire le temps du POST seulement.
   Les cookies HttpOnly et les jetons côté serveur ne sont jamais lus ici. */
(function(){
'use strict';
const $=id=>document.getElementById(id),states={garmin:null,strava:null};let busy=false,mfa=false,epoch=0,submitting=false;
window.accountImportBusy=()=>submitting;
const pendingKey='app-sport-account-imports',draftKey='app-sport-strava-draft';let pending={};
try{const value=JSON.parse(sessionStorage.getItem(pendingKey)||'{}');if(value&&typeof value==='object'&&!Array.isArray(value))for(const [owner,item]of Object.entries(value))if(/^(garmin|strava):[a-f0-9]{64}$/.test(owner)&&/^[-a-f0-9]{36}$/.test(item?.id))pending[owner]={id:item.id};}catch{}
const provider=()=> $('destination').value,name=()=>provider()==='garmin'?'Garmin':'Strava';
function base(){const value=window.APP_SPORT_GARMIN_CONFIG?.backendURL;if(!value)throw Error('Le serveur de connexion aux comptes n’est pas configuré.');const url=new URL(value);if(url.origin!==location.origin||url.pathname!=='/'||url.search||url.hash||url.username||url.password)throw Error('Ouvre la version HTTPS de ton serveur privé pour connecter ton compte.');if(url.protocol!=='https:'&&!['127.0.0.1','localhost'].includes(url.hostname))throw Error('Une connexion HTTPS est requise.');return url.origin;}
let configurationError='';try{base();}catch(e){configurationError=e.message;}
function report(text){$('accountStatus').textContent=text;}
function id(){const state=states[provider()];return state?.account_id?provider()+':'+state.account_id:null;}
function tracking(){return id()?pending[id()]:null;}
function remember(){try{if(Object.keys(pending).length)sessionStorage.setItem(pendingKey,JSON.stringify(pending));else sessionStorage.removeItem(pendingKey);}catch{}}
function update(){
 const state=states[provider()],connected=Boolean(state?.connected),waiting=Boolean(tracking()),blocked=busy||Boolean(window.ocrBusy?.());
 $('accountTitle').textContent='Enregistrer dans mon compte '+name();$('accountRecipient').textContent=connected?'Compte destinataire : '+state.label:'Connecte le compte qui doit recevoir la séance.';
 $('accountGarminLogin').hidden=provider()!=='garmin'||connected||mfa;$('accountMfaForm').hidden=provider()!=='garmin'||!mfa;
 $('accountStravaConnect').hidden=provider()!=='strava'||connected;$('accountStravaConnect').disabled=blocked||state?.configured===false||Boolean(configurationError);
 $('accountDisconnect').hidden=!connected&&!mfa;$('accountDisconnect').disabled=busy;
 $('accountSend').textContent='Enregistrer la séance dans '+name();$('accountSend').disabled=blocked||!connected||waiting;
 $('accountCheck').hidden=!waiting;$('accountCheck').disabled=busy||!connected;$('accountFinish').hidden=!waiting;$('accountFinish').disabled=busy;
 for(const field of ['accountEmail','accountPassword','accountMfa','accountLoginButton','accountMfaButton'])$(field).disabled=blocked||Boolean(configurationError);
 $('destination').disabled=blocked;
 $('autoImportStatus').textContent='L’envoi se fait directement vers le compte connecté, après vérification de la séance.';
}
async function request(path,method='GET',body){
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),90000);
 try{
  const response=await fetch(base()+'/v1/accounts/'+path,{method,credentials:'same-origin',cache:'no-store',redirect:'error',signal:controller.signal,...(body===undefined?{}:{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})});
  let result;try{result=await response.json();}catch{throw Error('Réponse du serveur illisible.');}
  if(!response.ok){if(response.status===401){const selected=path.split('/')[0];if(states[selected])states[selected].connected=false;update();}const error=Error(typeof result.detail==='string'?result.detail:'Connexion ou envoi refusé.');error.status=response.status;throw error;}return result;
 }finally{clearTimeout(timer);}
}
async function refresh(){
 const selected=provider(),generation=++epoch;
 try{
  const state=await request(selected+'/status');if(typeof state.connected!=='boolean'||state.connected&&(!/^[a-f0-9]{64}$/.test(state.account_id)||typeof state.label!=='string'))throw Error('Compte destinataire non confirmé par le serveur.');states[selected]=state;
  if(selected!==provider()||generation!==epoch)return;
  report(state.connected?(tracking()?'Un envoi reste à vérifier pour ce compte.':'Compte connecté. Vérifie la séance puis enregistre-la.'):state.configured?'Connecte ton compte pour enregistrer la séance.':'Strava doit être activé sur le serveur : configuration OAuth APP-SPORT requise.');
 }catch(e){if(selected===provider()&&generation===epoch){states[selected]=null;report(e.message);}}finally{update();}
}
function values(){const result={};for(const field of ['eq','start','minutes','distance','unit','calories','heart'])result[field]=$(field).value;result.totalStrokes=$('totalStrokes')?.value||'';result.extra={};$('extraFields').querySelectorAll('input').forEach(input=>result.extra[SportOCR.fields[input.id][0]]=input.value);return result;}
$('accountGarminLogin').onsubmit=async event=>{
 event.preventDefault();if(busy)return;const email=$('accountEmail').value,password=$('accountPassword').value;$('accountPassword').value='';busy=true;update();report('Connexion à ton compte Garmin…');
 try{const result=await request('garmin/login','POST',{email,password});mfa=result.status==='mfa_required';if(mfa)report(result.message);else await refresh();}
 catch(e){report(e.message);}finally{$('accountPassword').value='';busy=false;update();}
};
$('accountMfaForm').onsubmit=async event=>{
 event.preventDefault();if(busy)return;const code=$('accountMfa').value;$('accountMfa').value='';busy=true;update();
 try{await request('garmin/mfa','POST',{code});mfa=false;await refresh();}
 catch(e){mfa=false;report(e.message);}finally{busy=false;update();}
};
function saveDraft(){
 const fields={};for(const field of ['eq','start','minutes','distance','unit','calories','heart'])fields[field]=$(field).value;
 const extra={};$('extraFields').querySelectorAll('input').forEach(input=>extra[input.id]=input.value);
 sessionStorage.setItem(draftKey,JSON.stringify({fields,extra,reviewed:$('reviewed').checked}));
}
function restoreDraft(){
 try{
  const saved=JSON.parse(sessionStorage.getItem(draftKey)||'null');sessionStorage.removeItem(draftKey);if(!saved?.fields||!['rameur','tapis','elliptique'].includes(saved.fields.eq))return;
  window.setEq(saved.fields.eq);
  for(const field of ['start','minutes','distance','unit','calories','heart'])if(typeof saved.fields[field]==='string'&&saved.fields[field].length<100)$(field).value=saved.fields[field];
  for(const field of SportOCR.keys(saved.fields.eq).slice(4))if($(field)&&typeof saved.extra?.[field]==='string'&&saved.extra[field].length<100)$(field).value=saved.extra[field];
  $('minutes').dispatchEvent(new Event('input',{bubbles:true}));$('reviewed').checked=saved.reviewed===true;
  if($('reviewed').checked)try{SportFIT.build(values());}catch{$('reviewed').checked=false;}
 }catch{}
}
$('accountStravaConnect').onclick=async()=>{
 if(busy)return;busy=true;update();report('Ouverture de la connexion officielle Strava…');
 try{saveDraft();const result=await request('strava/authorize','POST',{}),url=new URL(result.url);if(url.origin!=='https://www.strava.com'||url.pathname!=='/oauth/authorize')throw Error('Adresse de connexion Strava invalide.');window.APP_SPORT_AUTH_REDIRECT=true;location.assign(url.href);}
 catch(e){report(e.message);}finally{busy=false;update();}
};
$('accountDisconnect').onclick=async()=>{
 if(busy)return;busy=true;update();
 try{await request(provider()+'/logout','POST',{});states[provider()]=null;mfa=false;$('accountActivity').hidden=true;report('Compte déconnecté. Tu peux connecter un autre compte.');}
 catch(e){report(e.message);}finally{busy=false;update();}
};
function accept(reply){
 if(!reply||!['verified','pending','uncertain'].includes(reply.status)||!/^[-a-f0-9]{36}$/.test(reply.request_id))throw Error('État de l’envoi non reconnu.');
 $('accountActivity').hidden=true;
 if(reply.activity_id){if(!/^[0-9]{1,30}$/.test(String(reply.activity_id)))throw Error('Identifiant d’activité invalide.');$('accountActivity').href=(provider()==='garmin'?'https://connect.garmin.com/modern/activity/':'https://www.strava.com/activities/')+reply.activity_id;$('accountActivity').hidden=false;}
 if(reply.status==='verified'&&!reply.activity_id)throw Error('Import sans identifiant confirmé.');
 if(reply.status==='verified'){delete pending[id()];report('Séance enregistrée et vérifiée dans '+name()+' pour '+states[provider()].label+'.');}
 else{pending[id()]={id:reply.request_id};report('Envoi non confirmé. Vérifie ton compte '+name()+' et utilise le suivi avant toute autre tentative.');}remember();
}
$('accountSend').onclick=async()=>{
 if(busy||!states[provider()]?.connected||tracking())return;
 let workout,fit;
 try{if(window.ocrBusy?.())throw Error('Attends la fin de la lecture.');if(!$('reviewed').checked)throw Error('Vérifie les valeurs et coche la confirmation avant l’envoi.');workout=values();fit=SportFIT.build(workout);if(!confirm('Enregistrer cette séance dans '+name()+' pour '+states[provider()].label+' ?'))return;}
 catch(e){report(e.message);return;}
 busy=true;submitting=true;const frozen=[...$('manual').querySelectorAll('input,select,button')].filter(e=>!e.closest('#accountTransfer'));for(const field of ['newSession','openCamera','photo','photos','videoFile','videoLibrary','capture','clearFrames','autoVideo','analyze','visionApply'])if($(field))frozen.push($(field));const previous=frozen.map(e=>[e,e.disabled]);for(const [e]of previous)e.disabled=true;
 pending[id()]={id:crypto.randomUUID()};remember();update();report('Enregistrement de la séance dans '+name()+'…');$('accountActivity').hidden=true;
 try{let binary='';for(const byte of fit.bytes)binary+=String.fromCharCode(byte);accept(await request(provider()+'/imports','POST',{request_id:tracking().id,fit_base64:btoa(binary),confirmed:true,start_local:workout.start,utc_offset_minutes:-new Date(workout.start).getTimezoneOffset()}));}
 catch(e){report('Envoi non confirmé : '+e.message+' Vérifie l’état avant une nouvelle tentative.');}finally{submitting=false;busy=false;for(const [e,disabled]of previous)e.disabled=disabled;update();window.dispatchEvent(new Event('account-import-idle'));}
};
$('accountCheck').onclick=async()=>{
 if(busy||!tracking())return;busy=true;update();
 try{accept(await request(provider()+'/imports/'+tracking().id));}
 catch(e){if(e.status===404){delete pending[id()];remember();report('Aucun envoi trouvé pour cette référence et ce compte. Tu peux réessayer.');}else report(e.message);}finally{busy=false;update();}
};
$('accountFinish').onclick=()=>{if(busy||!confirm('As-tu vérifié la séance directement dans ton compte ?'))return;delete pending[id()];remember();report('Suivi terminé. Aucun nouvel envoi effectué.');update();};
$('destination').addEventListener('change',()=>{if(busy)return;mfa=false;$('accountActivity').hidden=true;$('accountPassword').value='';refresh();update();});
const callback=new URL(location.href).searchParams.get('connexion');
if(callback?.startsWith('strava')){$('destination').value='strava';restoreDraft();const url=new URL(location.href);url.searchParams.delete('connexion');history.replaceState(null,'',url);}
window.addEventListener('session-controls-changed',update);
update();refresh().then(()=>{if(callback==='strava-refusee')report('Connexion Strava non terminée. Autorise la lecture et la création de tes activités pour enregistrer la séance.');});
window.addEventListener('beforeunload',event=>{if(busy&&!window.APP_SPORT_AUTH_REDIRECT){event.preventDefault();event.returnValue='';}});
})();
