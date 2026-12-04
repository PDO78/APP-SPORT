'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),{execFileSync}=require('node:child_process');
const {archive}=require('../vision-diagnostics.js');
test('le ZIP de diagnostic conserve les octets transmis et exclut les données de connexion',async()=>{
 const bytes=Buffer.from('exact-image-bytes-0123456789'),reply={
  images:[{id:'img-1',timestamp_seconds:null,data_url:'data:image/jpeg;base64,'+bytes.toString('base64')}],
  result:{readings:[{quantity:'distance',value:null}]},
  diagnostics:{engine_revision:'engine-hash',runtime:{architecture:'arm64',password:'never-export-runtime-password'},received_images:[{id:'img-1',sha256:'image-hash',token:'never-export-image-token'}],password:'never-export-service-key'},
  video_metadata:{capture_source:'browser_recorder',width:1920,height:1080,extracted_width:1600,extracted_height:900,recorder:{camera_width:1920,focus_mode_requested:'continuous',device_id:'never-export-device-id'}},
  token:'never-export-access-token',password:'never-export-password',headers:{Authorization:'never-export-authorization'}
 };
 const blob=archive(reply,'rameur','iPhone-test'),raw=Buffer.from(await blob.arrayBuffer());assert.equal(blob.type,'application/zip');
 for(const value of ['never-export-service-key','never-export-access-token','never-export-password','never-export-authorization','never-export-runtime-password','never-export-image-token','never-export-device-id'])assert(!raw.includes(value));
 const output=JSON.parse(execFileSync('python3',['-c',`import io,sys,json,zipfile
with zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())) as z:
 assert z.testzip() is None
 assert z.namelist()==['image-1.jpg','diagnostic.json','resultat.json']
 assert z.read('image-1.jpg')==b'exact-image-bytes-0123456789'
 print(json.dumps({'manifest':json.loads(z.read('diagnostic.json')),'result':json.loads(z.read('resultat.json'))}))`],{input:raw,encoding:'utf8'}));
 assert.equal(output.manifest.images[0].id,'img-1');assert.equal(output.manifest.backend.engine_revision,'engine-hash');assert.equal(output.manifest.user_agent,'iPhone-test');assert.equal(output.result.readings[0].value,null);
 assert.equal(output.manifest.video.width,1920);assert.equal(output.manifest.video.recorder.focus_mode_requested,'continuous');
});
test('un diagnostic refuse les images absentes, distantes et les lots excessifs',()=>{
 for(const images of [[],Array(13).fill({}),[{data_url:'https://example.invalid/image.jpg'}]])assert.throws(()=>archive({images,result:{}},'rameur'));
});
