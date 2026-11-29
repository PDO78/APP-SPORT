// Vrai serveur/cookies ; OCR simulé pour isoler les régressions du parcours.
import {chromium} from 'playwright';
import {spawn,execFileSync} from 'node:child_process';
import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import https from 'node:https';
import http from 'node:http';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
const root=process.cwd(),folder=await fs.mkdtemp(path.join(os.tmpdir(),'ocr-auto-')),key='test-only-private-device-key-0123456789abcdef';
let python,browser,backend,server;
try{
 execFileSync('openssl',['req','-x509','-newkey','rsa:2048','-nodes','-keyout',path.join(folder,'key.pem'),'-out',path.join(folder,'cert.pem'),'-days','1','-subj','/CN=localhost'],{stdio:'ignore'});
 server=https.createServer({key:await fs.readFile(path.join(folder,'key.pem')),cert:await fs.readFile(path.join(folder,'cert.pem'))},async(req,res)=>{
  if(req.url.startsWith('/v1/')||req.url.startsWith('/__test/')){const proxy=http.request(backend+req.url,{method:req.method,headers:{...req.headers,host:new URL(backend).host}},up=>{res.writeHead(up.statusCode,up.headers);up.pipe(res);});proxy.on('error',()=>res.writeHead(502).end());req.pipe(proxy);return;}
  if(req.url==='/vision-config.js'){res.setHeader('Content-Type','application/javascript');res.end('window.APP_SPORT_VISION_CONFIG={backendURL:window.location.origin,engine:"local"};');return;}
  try{const pathname=decodeURIComponent(new URL(req.url,'https://local').pathname),file=path.resolve(root,'.'+(pathname==='/'?'/index.html':pathname));if(!file.startsWith(root+path.sep)){res.writeHead(403).end();return;}res.setHeader('Content-Type',file.endsWith('.js')?'application/javascript':file.endsWith('.html')?'text/html':'application/octet-stream');res.end(await fs.readFile(file));}catch{res.writeHead(404).end();}
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));const origin='https://127.0.0.1:'+server.address().port;
 const code="import socket,uvicorn; s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1],flush=True);uvicorn.run('flow_server:app',fd=s.fileno(),log_level='critical',access_log=False)";
 python=spawn(process.env.GARMIN_TEST_PYTHON||'python3',['-c',code],{cwd:path.join(root,'tests/local-ocr'),env:{...process.env,APP_SPORT_API_KEY:key,ALLOWED_ORIGINS:origin,OCR_DB:path.join(folder,'state.sqlite3')}});
 let stderr='';python.stderr.on('data',b=>stderr+=b);
 const port=await new Promise((resolve,reject)=>{python.stdout.once('data',b=>resolve(Number(String(b).trim().split('\n')[0])));python.once('error',reject);python.once('exit',c=>reject(Error('API arrêtée : '+c+' '+stderr)));});backend='http://127.0.0.1:'+port;
 for(let i=0;i<80;i++){try{if((await fetch(backend+'/health')).ok)break;}catch{}if(i===79)throw Error(stderr);await new Promise(r=>setTimeout(r,50));}
 browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});const context=await browser.newContext({ignoreHTTPSErrors:true,viewport:{width:390,height:844},isMobile:true,hasTouch:true}),page=await context.newPage(),errors=[],credentials=[],analysis=[];
 page.on('pageerror',e=>errors.push(e.message));page.on('dialog',d=>d.accept());
 page.on('request',r=>{if(r.url().endsWith('/v1/session'))credentials.push(r.postDataJSON());if(r.url().endsWith('/v1/analyze'))analysis.push(r.postDataJSON());});
 await page.goto(origin+'/#automatic');await page.locator('#visionLoginButton').waitFor();assert.equal(await page.locator('#distance').inputValue(),'');assert.equal(await page.locator('#distance').getAttribute('placeholder'),'À renseigner');assert.equal(await page.locator('#unit').inputValue(),'m');
 const image={mimeType:'image/png',buffer:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aN1cAAAAASUVORK5CYII=','base64')};
 // Photo prise avant la première association : la connexion doit reprendre
 // automatiquement cette photo, sans nouveau choix ni bouton d'analyse.
 await page.locator('#photos').setInputFiles({...image,name:'photo.png'});await page.locator('#frames img').first().waitFor();
 await page.locator('#visionPassword').fill(key);await page.locator('#visionLoginButton').click();await page.waitForFunction(()=>document.getElementById('visionAuthStatus').textContent.startsWith('Connecté'));
 assert(await page.locator('#visionLogin').isHidden());assert.equal(await page.locator('#visionPassword').inputValue(),'');
 await page.locator('#visionReview').waitFor({state:'visible'});assert.equal(analysis.length,1);assert.match(await page.locator('#visionReadingList').textContent(),/2312 m/);assert.equal(await page.locator('#distance').inputValue(),'');
 await page.locator('#visionDiagnosticSection summary').click();const zipPending=page.waitForEvent('download');await page.locator('#visionDiagnostic').click();const zip=await zipPending,zipBytes=await fs.readFile(await zip.path());assert.equal(zip.suggestedFilename(),'APP-SPORT-diagnostic.zip');assert(!zipBytes.includes(key));assert.equal(analysis.length,1);
 const diagnostic=JSON.parse(execFileSync('python3',['-c',"import io,sys,json,zipfile,hashlib\nwith zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())) as z:\n assert z.testzip() is None\n print(json.dumps({'image':hashlib.sha256(z.read('image-1.jpg')).hexdigest(),'manifest':json.loads(z.read('diagnostic.json')),'result':json.loads(z.read('resultat.json'))}))"],{input:zipBytes,encoding:'utf8'}));
 assert.equal(diagnostic.image,crypto.createHash('sha256').update(Buffer.from(analysis[0].images[0].data_url.split(',')[1],'base64')).digest('hex'));assert.equal(diagnostic.manifest.backend.received_images[0].sha256,diagnostic.image);assert.match(diagnostic.manifest.backend.engine_revision,/^[a-f0-9]{64}$/);assert.equal(diagnostic.result.readings.find(r=>r.quantity==='distance').value,'2312');
 await page.locator('#visionApply').click();assert.equal(await page.locator('#distance').inputValue(),'2312');assert.equal(await page.locator('#unit').inputValue(),'m');
 await page.locator('#start').fill('2026-11-29T07:00');await page.locator('#reviewed').check();await page.locator('#manualExport').evaluate(e=>e.open=true);await page.locator('#exportFormat').selectOption('tcx');const downloading=page.waitForEvent('download');await page.locator('#manualExport').evaluate(e=>e.open=true);await page.locator('button[onclick="downloadWorkout()"]').click();const file=await downloading;assert.match(await fs.readFile(await file.path(),'utf8'),/<DistanceMeters>2312.0<\/DistanceMeters>/);
 const cookies=await context.cookies(origin+'/v1/session'),device=cookies.find(c=>c.name==='__Secure-app-sport-ocr-device');assert(device);assert(device.httpOnly&&device.secure);assert.equal(device.sameSite,'Strict');assert(!device.value.includes(key));assert(device.expires>Date.now()/1000+6*86400);
 // Expiration de l'accès court : renouvellement automatique sans redemander la clé.
 await page.waitForTimeout(7000);await page.goto(origin+'/#automatic');await page.locator('#photos').setInputFiles([{...image,name:'a.png'},{...image,name:'b.png'}]);await page.waitForFunction(()=>JSON.parse(document.getElementById('ocrText').textContent||'null')?.readings?.length&&document.querySelectorAll('#frames img').length===2&&!window.ocrBusy());
 const state=await(await fetch(backend+'/__test/state')).json();assert.equal(state.calls,2);assert.deepEqual(state.batches,[1,2]);assert.equal(analysis.length,2);assert.equal(credentials.filter(c=>'password'in c).length,1);assert(credentials.some(c=>Object.keys(c).length===0));
 await page.reload();await page.waitForFunction(()=>document.getElementById('visionAuthStatus').textContent.startsWith('Connecté'));assert(await page.locator('#visionLogin').isHidden());assert.equal(await page.evaluate(()=>localStorage.length+sessionStorage.length),0);
 await page.locator('#visionLogout').click();await page.waitForFunction(()=>!document.getElementById('visionLogin').hidden);assert(!(await context.cookies(origin+'/v1/session')).some(c=>c.name==='__Secure-app-sport-ocr-device'));await page.reload();await page.locator('#visionLoginButton').waitFor();assert(await page.locator('#visionLogin').isVisible());assert.deepEqual(errors,[]);
 console.log('PASS mobile : 2312 m conservés, photo automatique, cookie 7 jours, renouvellement sans clé, déconnexion, TCX, ZIP de diagnostic identique aux octets reçus sans clé et sans nouvelle analyse. OCR simulé.');
}finally{await browser?.close();if(python&&python.exitCode===null){const stopped=new Promise(resolve=>python.once('exit',resolve));python.kill();await stopped;}if(server)await new Promise(resolve=>server.close(resolve));await fs.rm(folder,{recursive:true,force:true});}
