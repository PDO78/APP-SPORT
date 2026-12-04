// Vraies données et vrai moteur OCR. Aucun fournisseur simulé ni appel externe.
// Par défaut : ancienne photo (10:08). --img0205 : vrai HEIC transmis en ZIP.
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import https from 'node:https';
import net from 'node:net';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import {chromium} from 'playwright';
const photoSource=process.argv[2],video=process.argv[3],safari=process.argv.includes('--safari-jpeg'),current=safari||process.argv.includes('--img0205');let photo=photoSource;
if(!photo||!video||!fs.existsSync(photo)||!fs.existsSync(video)){console.error('NON EXÉCUTÉ : fournir la photo de référence et la vraie vidéo.');process.exit(2);}
const reference=current?{duration:'15:21',distance:'2312',energy:'126',stroke_count:'377',resistance:'6',pace:'0:00',cadence:'0',power:'0'}:{duration:'10:08',distance:'1449',energy:'78',stroke_count:'232',resistance:'6'};
const docker=(...args)=>execFileSync('docker',args,{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
const id='sport-ocr-real-'+process.pid,folder=fs.mkdtempSync(path.join(os.tmpdir(),id));let browser;
try{
 if(safari)assert.equal(crypto.createHash('sha256').update(fs.readFileSync(photoSource)).digest('hex'),'c3896d39b9ed3970601ba89bb41eb4280ad2596821fd62f91607fac1a1526eab','Le test attend le JPEG exact du diagnostic Safari');
 if(current&&!safari){
  assert.equal(crypto.createHash('sha256').update(fs.readFileSync(photoSource)).digest('hex'),'dd73f5e9a5672f705815fb6f9719b2ea9ee3b6b06ef1c758086a8b35150847f6','Le test attend le HEIC original de IMG_0205.zip');
  photo=path.join(folder,'IMG_0205.png');execFileSync('heif-convert',[photoSource,photo],{stdio:'ignore'});
 }
 execFileSync('python3',['deploy/private/prepare_build.py']);
 docker('build','-f','deploy/private/Dockerfile','-t','app-sport-private:test','deploy/private/build/web');
 const port=await new Promise(resolve=>{const s=net.createServer();s.listen(0,'127.0.0.1',()=>{const p=s.address().port;s.close(()=>resolve(p));});});
 const origin='https://127.0.0.1:'+port,key='test-only-private-key-not-a-garmin-password';
 docker('network','create',id);docker('network','create','--internal',id+'-offline');
 docker('run','-d','--name',id+'-ocr','--network',id+'-offline','--network-alias','vision','--read-only','--memory','512m','--memory-swap','512m','--cpus','0.75','--pids-limit','64','--tmpfs','/tmp:mode=1777,size=64m','--tmpfs','/data:uid=10001,gid=10001,mode=0700','--cap-drop','ALL','--security-opt','no-new-privileges:true','-e','APP_SPORT_API_KEY='+key,'-e','ALLOWED_ORIGINS='+origin,'app-sport-private-ocr:test');
 docker('run','-d','--name',id+'-web','--network',id,'-e','APP_SPORT_LAN_HOST=127.0.0.1','-e','NO_PROXY=vision,garmin','-p','127.0.0.1:'+port+':8443','app-sport-private:test');
 docker('network','connect',id+'-offline',id+'-web');
 const cert=path.join(folder,'ca.crt');
 for(let i=0;i<80;i++){try{docker('cp',id+'-web:/data/caddy/pki/authorities/local/root.crt',cert);break;}catch{if(i===79)throw Error('Certificat absent');await new Promise(r=>setTimeout(r,100));}}
 const request=url=>new Promise((resolve,reject)=>https.get(origin+url,{ca:fs.readFileSync(cert)},res=>{let raw='';res.on('data',b=>raw+=b);res.on('end',()=>resolve({status:res.statusCode,body:raw}));}).on('error',reject).setTimeout(3000,function(){this.destroy(Error('HTTPS timeout'));}));
 let health;for(let i=0;i<20;i++){try{health=await request('/vision-health');if(health.status===200)break;}catch{}await new Promise(r=>setTimeout(r,100));}
 assert.equal(JSON.parse(health.body).external_api,false);
 browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
 const context=await browser.newContext({ignoreHTTPSErrors:true,viewport:{width:390,height:844},isMobile:true,hasTouch:true,timezoneId:'Europe/Paris'}),page=await context.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));page.on('dialog',d=>d.accept());
 await page.goto(origin+'/#automatic');assert.match(await page.locator('#automatic h2').textContent(),/locale gratuite/);
 await page.locator('#visionPassword').fill(key);await page.locator('#visionLoginButton').click();await page.waitForFunction(()=>document.getElementById('visionAuthStatus').textContent.startsWith('Connecté'));
 await page.locator('#visionConsent').check();await page.locator('#photos').setInputFiles(photo);await page.locator('#frames input').first().waitFor();await page.locator('#visionReview').waitFor({state:'visible',timeout:180000});await page.waitForFunction(()=>!window.ocrBusy(),{},{timeout:180000});
 assert(await page.locator('#visionReview').isVisible(),await page.locator('#ocrStatus').textContent());const rower=JSON.parse(await page.locator('#ocrText').textContent());
 for(const [quantity,value]of Object.entries(reference))assert(rower.readings.some(r=>r.quantity===quantity&&r.value===value),quantity+' : '+JSON.stringify(rower.readings));
 assert(rower.readings.some(r=>r.quantity==='distance'&&r.unit==='m'&&r.aggregation==='cumulative'));
 assert(!rower.readings.some(r=>r.quantity==='heart_rate'&&r.value!==null));
 if(current)for(const quantity of ['pace','cadence','power'])assert(rower.readings.some(r=>r.quantity===quantity&&r.aggregation==='instantaneous'&&r.value===reference[quantity]));
 assert.equal(rower.machine_state,'paused');assert.equal(await page.locator('#minutes').inputValue(),'');await page.locator('#visionApply').click();assert.equal(await page.locator('#durationMinutes').inputValue(),String(Math.floor(Number(reference.duration.split(':')[0]))));assert.equal(await page.locator('#durationSeconds').inputValue(),String(Number(reference.duration.split(':')[1])));assert.equal(await page.locator('#distance').inputValue(),reference.distance);assert.equal(await page.locator('#unit').inputValue(),'m');for(const name of ['power','heart','strokes','pace'])assert.equal(await page.locator('#'+name).inputValue(),'');
 await page.locator('#start').fill('2026-11-13T09:00');await page.locator('#reviewed').check();await page.locator('#manualExport').evaluate(e=>e.open=true);await page.locator('#exportFormat').selectOption('tcx');const pending=page.waitForEvent('download');await page.locator('#manualExport').evaluate(e=>e.open=true);await page.locator('button[onclick="downloadWorkout()"]').click();const download=await pending,tcx=fs.readFileSync(await download.path(),'utf8');assert(tcx.includes('<DistanceMeters>'+reference.distance+'.0</DistanceMeters>'));if(current){assert(tcx.includes('<TotalTimeSeconds>921</TotalTimeSeconds>'));assert(tcx.includes('<Calories>126</Calories>'));}
 await page.reload();await page.waitForFunction(()=>document.getElementById('visionAuthStatus').textContent.startsWith('Connecté'));assert(await page.locator('#visionLogin').isHidden());
 await page.locator('#newSession').click();await page.evaluate(()=>setEq('tapis'));await page.goto(origin+'/#automatic');await page.locator('#videoLibrary').setInputFiles(video);await page.waitForFunction(()=>SportVideo.processing());await page.waitForFunction(()=>!SportVideo.processing()&&!window.ocrBusy(),{},{timeout:200000});
 assert(await page.locator('#visionReview').isVisible(),await page.locator('#ocrStatus').textContent());const treadmill=JSON.parse(await page.locator('#ocrText').textContent());
 for(const value of ['138','81','15:19','1.356'])assert([...treadmill.readings,...treadmill.unclassified_readings].some(r=>r.value===value),'Valeur '+value);
 assert(treadmill.readings.some(r=>r.quantity==='duration'&&r.value==='15:19'&&r.unit==='mm:ss'));
 assert(treadmill.readings.some(r=>r.quantity==='distance'&&r.value==='1.356'&&r.unit==='km'));
 assert(!treadmill.readings.some(r=>r.quantity==='heart_rate'&&r.aggregation==='average'&&r.value!==null));
 assert.equal(await page.locator('#minutes').inputValue(),'');assert.deepEqual(errors,[]);
 const report={photo_sha256:crypto.createHash('sha256').update(fs.readFileSync(photoSource)).digest('hex'),conversion:safari?'JPEG Safari réimporté dans le vrai frontend Chromium puis réencodé. Le rejeu sans réencodage est testé séparément par safari-diagnostic-real.py.':current?'HEIC original vers PNG via libheif, puis redimensionnement/JPEG par le vrai frontend. Safari physique non testé.':null,video_sha256:crypto.createHash('sha256').update(fs.readFileSync(video)).digest('hex'),rower,treadmill,limits:{memory:'512m',cpus:.75,network:'internal only'},scope:'Vrai OCR local. '+(current?'IMG_0205 : toutes les valeurs attendues lues, aucune moyenne issue des zéros instantanés.':'Ancien JPEG du rameur.')+' Le libellé de 81 reste à confirmer, CALS ne prouve pas kcal.'};
 fs.mkdirSync('real-vision-results',{recursive:true});fs.writeFileSync('real-vision-results/'+(safari?'local-ocr-safari-browser':current?'local-ocr-img0205':'local-ocr')+'.json',JSON.stringify(report,null,2));
 assert.equal(docker('inspect','--format','{{.State.OOMKilled}}',id+'-ocr'),'false');
 console.log('PASS OCR réel local : '+(safari?'JPEG Safari réimporté via le frontend, toutes les valeurs attendues, 2312 m dans le formulaire et le TCX':current?'IMG_0205 original (HEIC converti sans modification des chiffres), toutes les valeurs attendues, 2312 m dans le formulaire et le TCX':'ancienne photo rameur')+', vraie vidéo tapis, quatre valeurs retrouvées, JSON avant formulaire, TCX. Aucun accès Internet ni API. Limite restante : libellé de 81 et unité de CALS non confirmés.');
}catch(error){try{console.error(docker('logs',id+'-ocr','--tail','20'));}catch{}throw error;}
finally{await browser?.close();for(const name of [id+'-web',id+'-ocr'])try{docker('rm','-f',name);}catch{}for(const network of [id,id+'-offline'])try{docker('network','rm',network);}catch{}fs.rmSync(folder,{recursive:true,force:true});}
