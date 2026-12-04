/* Archive locale créée uniquement à la demande : images réellement transmises,
   résultat et métadonnées techniques. Aucun accès au stockage ou à la session. */
(function(root){
'use strict';
const encoder=new TextEncoder();
const table=Uint32Array.from({length:256},(_,n)=>{for(let k=0;k<8;k++)n=n&1?0xedb88320^(n>>>1):n>>>1;return n>>>0;});
function crc32(bytes){let crc=0xffffffff;for(const b of bytes)crc=table[(crc^b)&255]^(crc>>>8);return (crc^0xffffffff)>>>0;}
function zip(entries){
 const parts=[],directory=[];let offset=0,centralSize=0;
 for(const [name,bytes] of entries){
  const filename=encoder.encode(name),local=new Uint8Array(30+filename.length),header=new DataView(local.buffer),crc=crc32(bytes);
  header.setUint32(0,0x04034b50,true);header.setUint16(4,20,true);header.setUint16(6,0x800,true);header.setUint16(12,33,true);
  header.setUint32(14,crc,true);header.setUint32(18,bytes.length,true);header.setUint32(22,bytes.length,true);header.setUint16(26,filename.length,true);local.set(filename,30);
  const central=new Uint8Array(46+filename.length),view=new DataView(central.buffer);
  view.setUint32(0,0x02014b50,true);view.setUint16(4,20,true);view.setUint16(6,20,true);view.setUint16(8,0x800,true);view.setUint16(14,33,true);
  view.setUint32(16,crc,true);view.setUint32(20,bytes.length,true);view.setUint32(24,bytes.length,true);view.setUint16(28,filename.length,true);view.setUint32(42,offset,true);central.set(filename,46);
  parts.push(local,bytes);directory.push(central);offset+=local.length+bytes.length;centralSize+=central.length;
 }
 const end=new Uint8Array(22),view=new DataView(end.buffer);view.setUint32(0,0x06054b50,true);view.setUint16(8,entries.length,true);view.setUint16(10,entries.length,true);view.setUint32(12,centralSize,true);view.setUint32(16,offset,true);
 return new Blob([...parts,...directory,end],{type:'application/zip'});
}
function archive(reply,equipment,userAgent=''){
 if(!Array.isArray(reply.images)||reply.images.length<1||reply.images.length>12)throw Error('Images du diagnostic indisponibles.');
 const entries=[],images=[];let total=0;
 reply.images.forEach((image,index)=>{
  const match=/^data:image\/(jpeg|png);base64,([A-Za-z0-9+/=]+)$/.exec(image.data_url);
  if(!match)throw Error('Format d’image du diagnostic invalide.');
  const bytes=Uint8Array.from(atob(match[2]),c=>c.charCodeAt(0));total+=bytes.length;
  if(total>10*1024*1024)throw Error('Diagnostic trop volumineux.');
  const filename='image-'+(index+1)+(match[1]==='jpeg'?'.jpg':'.png');entries.push([filename,bytes]);
  images.push({id:image.id,file:filename,timestamp_seconds:image.timestamp_seconds});
 });
 // Liste explicite : ne jamais sérialiser le client, une requête ou sa session.
 const d=reply.diagnostics,backend=d?{
  engine_revision:d.engine_revision,
  runtime:{architecture:d.runtime?.architecture,numpy:d.runtime?.numpy,opencv:d.runtime?.opencv,pillow:d.runtime?.pillow},
  received_images:(d.received_images||[]).map(i=>({id:i.id,sha256:i.sha256,bytes:i.bytes,width:i.width,height:i.height}))
 }:null;
 const v=reply.video_metadata,video=v?{capture_source:v.capture_source,bytes:v.bytes,mime_type:v.mime_type,width:v.width,height:v.height,duration_seconds:v.duration_seconds,extracted_width:v.extracted_width,extracted_height:v.extracted_height,recorder:v.recorder?{requested_width:v.recorder.requested_width,requested_height:v.recorder.requested_height,camera_width:v.recorder.camera_width,camera_height:v.recorder.camera_height,focus_mode_requested:v.recorder.focus_mode_requested,focus_mode_reported:v.recorder.focus_mode_reported}:null}:null;
 const manifest={video,format:'app-sport-local-diagnostic-v1',equipment,user_agent:String(userAgent).slice(0,500),images,backend};
 entries.push(['diagnostic.json',encoder.encode(JSON.stringify(manifest,null,2))],['resultat.json',encoder.encode(JSON.stringify(reply.result,null,2))]);
 return zip(entries);
}
root.SportVisionDiagnostics={archive};if(typeof module!=='undefined')module.exports=root.SportVisionDiagnostics;
})(typeof window!=='undefined'?window:globalThis);
