/* Enregistrement local HD : caméra arrière, sans microphone ni envoi en direct. */
(function(){
'use strict';
const $=id=>document.getElementById(id);let stream=null,recorder=null,stage='idle',generation=0,timer=null,cancelled=false,details=null,frozen=[];
function report(text){$('cameraStatus').textContent=text;}
function update(){const idle=stage==='idle';$('cameraPanel').hidden=idle;$('openCamera').disabled=!idle||Boolean(window.ocrBusy?.())||Boolean(window.accountImportBusy?.());$('cameraStart').disabled=stage!=='ready';$('cameraStop').disabled=stage!=='recording';$('cameraCancel').disabled=stage==='stopping';}
function stopTracks(value){for(const track of value?.getTracks?.()||[])track.stop();}
function freeze(){const inputs=[...document.querySelectorAll('#manual input,#manual select,#manual button')];for(const id of ['newSession','photo','photos','videoFile','videoLibrary','analyze','capture','autoVideo','clearFrames','visionApply'])if($(id))inputs.push($(id));frozen=inputs.map(input=>[input,input.disabled]);for(const [input]of frozen)input.disabled=true;window.dispatchEvent(new Event('session-controls-changed'));}
function cleanup(){clearTimeout(timer);timer=null;stopTracks(stream);stream=null;$('cameraPreview').srcObject=null;stage='idle';for(const [input,disabled]of frozen)input.disabled=disabled;frozen=[];update();window.SportVideo?.update?.();window.dispatchEvent(new Event('session-controls-changed'));}
function close(){
 ++generation;cancelled=true;clearTimeout(timer);
 if(recorder&&recorder.state!=='inactive'){recorder.stop();stopTracks(stream);stage='stopping';update();}
 else{recorder=null;cleanup();}
}
async function open(){
 if(stage!=='idle'||window.ocrBusy?.()||window.accountImportBusy?.())return;
 if(!navigator.mediaDevices?.getUserMedia||typeof MediaRecorder==='undefined'){report('Cet enregistreur n’est pas disponible. Filme avec Appareil photo puis importe la vidéo originale.');$('cameraPanel').hidden=false;return;}
 const id=++generation;cancelled=false;stage='opening';details=null;window.dispatchEvent(new Event('camera-opening'));freeze();update();report('Ouverture de la caméra arrière en haute définition…');
 try{
  const value=await navigator.mediaDevices.getUserMedia({audio:false,video:{facingMode:{ideal:'environment'},width:{ideal:1920},height:{ideal:1080},frameRate:{ideal:30,max:30}}});
  if(id!==generation){stopTracks(value);return;}
  stream=value;const track=stream.getVideoTracks()[0];if(!track)throw Error('Aucune caméra disponible.');
  const capabilities=track.getCapabilities?.()||{};let requested=null;
  if(capabilities.focusMode?.includes('continuous'))try{await track.applyConstraints({advanced:[{focusMode:'continuous'}]});requested='continuous';}catch{}
  if(id!==generation){stopTracks(value);return;}
  const settings=track.getSettings?.()||{};details={requested_width:1920,requested_height:1080,camera_width:settings.width||null,camera_height:settings.height||null,focus_mode_requested:requested,focus_mode_reported:settings.focusMode||null};
  $('cameraPreview').srcObject=stream;await $('cameraPreview').play();
  if(id!==generation){stopTracks(value);return;}
  stage='ready';update();const w=$('cameraPreview').videoWidth||settings.width,h=$('cameraPreview').videoHeight||settings.height;
  report('Aperçu '+(w&&h?w+' × '+h+' pixels. ':'')+(w&&h&&Math.min(w,h)<720?'La résolution reçue est limitée. Privilégie une vidéo filmée avec Appareil photo.':'Attends que les chiffres soient nets avant de démarrer. Tu peux annuler et utiliser Appareil photo si nécessaire.'));
 }catch(e){if(id===generation){cleanup();$('cameraPanel').hidden=false;report(e.name==='NotAllowedError'?'Accès caméra refusé. Autorise la caméra dans le navigateur ou importe une vidéo depuis Photos/Galerie.':'Caméra indisponible. Filme avec Appareil photo puis importe la vidéo originale.');}}
}
function mime(){for(const type of ['video/webm;codecs=vp8','video/mp4;codecs=avc1.42E01E','video/mp4','video/webm'])if(MediaRecorder.isTypeSupported(type))return type;return '';}
function start(){
 if(stage!=='ready'||!stream)return;
 try{
  const type=mime(),active=new MediaRecorder(stream,{...(type?{mimeType:type}:{}),videoBitsPerSecond:4_000_000}),chunks=[],metadata=details;let total=0;recorder=active;cancelled=false;const id=generation;
  active.ondataavailable=event=>{if(event.data.size){chunks.push(event.data);total+=event.data.size;if(id===generation&&total>48*1024*1024&&active.state==='recording')stop();}};
  active.onerror=()=>{if(recorder!==active)return;cancelled=true;++generation;try{if(active.state!=='inactive')active.stop();}catch{}recorder=null;cleanup();$('cameraPanel').hidden=false;report('Enregistrement interrompu. Filme avec Appareil photo puis importe la vidéo.');};
  active.onstop=()=>{
   const type=active.mimeType||chunks[0]?.type||'video/mp4',blob=new Blob(chunks,{type}),discard=cancelled||id!==generation;chunks.length=0;if(recorder===active){recorder=null;cleanup();}
   if(discard)return;
   if(!blob.size){$('cameraPanel').hidden=false;report('Vidéo vide. Relance la caméra ou importe une vidéo depuis Photos/Galerie.');return;}
   const file=new File([blob],'seance-camera.'+(type.includes('mp4')?'mp4':'webm'),{type});
   window.SportVideo.useFile(file,'browser_recorder',metadata);
  };
  recorder.start(1000);stage='recording';update();report('Enregistrement en cours. Filme un cycle complet des écrans, puis touche Terminer et analyser.');timer=setTimeout(stop,60000);
 }catch(e){cleanup();$('cameraPanel').hidden=false;report('Enregistrement non pris en charge. Filme avec Appareil photo puis importe la vidéo originale.');}
}
function stop(){if(stage!=='recording'||!recorder)return;clearTimeout(timer);stage='stopping';update();report('Préparation de la vidéo pour l’analyse…');recorder.stop();}
$('openCamera').onclick=open;$('cameraStart').onclick=start;$('cameraStop').onclick=stop;$('cameraCancel').onclick=close;
window.addEventListener('pagehide',close);
window.SportCamera={busy:()=>stage!=='idle',close};update();
})();
