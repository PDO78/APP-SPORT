// Véritable Caddy/TLS + passerelle Docker. Aucune connexion réelle à Garmin.
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import https from 'node:https';
import net from 'node:net';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {passwordHash,b64} from '../backend/src/auth.mjs';
const docker=(...args)=>execFileSync('docker',args,{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
const id='sport-private-test-'+process.pid,folder=fs.mkdtempSync(path.join(os.tmpdir(),id));
let browser;
try{
 execFileSync('python3',['deploy/private/prepare_build.py']);
 docker('build','-f','deploy/private/Dockerfile','-t','app-sport-private:test','deploy/private/build/web');
 const port=await new Promise(resolve=>{const server=net.createServer();server.listen(0,'127.0.0.1',()=>{const p=server.address().port;server.close(()=>resolve(p));});});
 const origin='https://127.0.0.1:'+port,key='test-only-not-a-real-service-key-1234567890';
 docker('network','create',id);
 docker('run','-d','--name',id+'-api','--network',id,'--network-alias','garmin','--read-only','--tmpfs','/tmp:mode=1777','--tmpfs','/data:uid=10001,gid=10001,mode=0700','-e','APP_SPORT_API_KEY='+key,'-e','GARMIN_EMAIL=fake@example.invalid','-e','GARMIN_PASSWORD=test-only','-e','ALLOWED_ORIGINS='+origin,'app-sport-garmin:test');
 fs.chmodSync(folder,0o755);
 fs.copyFileSync('tests/vision/fixtures.mjs',path.join(folder,'fixtures.mjs'));fs.chmodSync(path.join(folder,'fixtures.mjs'),0o644);
 const entry="import {start} from '/service/deploy/private/vision.mjs';import {result,response} from '/test/fixtures.mjs';await start({outboundService:async req=>{if(req.url!=='https://api.openai.com/v1/responses')throw Error('Unexpected provider');const body=await req.json();const count=body.input[0].content.filter(p=>p.type==='input_image').length;const data=result();data.warnings=['Fournisseur simulé : '+count+' images reçues ensemble'];return Response.json(response(data));}});";
 fs.writeFileSync(path.join(folder,'mock.mjs'),entry,{mode:0o644});
 const salt=b64(crypto.getRandomValues(new Uint8Array(16))),password='test-only-vision-password';
 const users={users:[{id:'pdo',salt,hash:b64(await passwordHash(password,salt)),iterations:100000,version:1}]};
 fs.writeFileSync(path.join(folder,'vision-test.env'),'OPENAI_API_KEY=test-only-not-an-openai-key\nSESSION_HMAC_KEY=test-only-session-key-longer-than-43-characters\nAUTH_USERS_JSON='+JSON.stringify(users)+'\nALLOWED_ORIGINS='+origin+'\n',{mode:0o600});
 docker('run','-d','--name',id+'-vision','--network',id,'--network-alias','vision','--env-file',path.join(folder,'vision-test.env'),'--mount','type=bind,source='+folder+',target=/test,readonly','--tmpfs','/data:uid=1000,gid=1000,mode=0700','--tmpfs','/tmp:mode=1777,size=128m','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true','app-sport-private-vision:test','node','/test/mock.mjs');
 docker('run','-d','--name',id+'-web','--network',id,'-e','APP_SPORT_LAN_HOST=127.0.0.1','-e','APP_SPORT_RECOGNITION_ENGINE=openai','-e','NO_PROXY=garmin,vision','-p','127.0.0.1:'+port+':8443','app-sport-private:test');
 const certificate=path.join(folder,'ca.crt');
 for(let i=0;i<80;i++){try{docker('cp',id+'-web:/data/caddy/pki/authorities/local/root.crt',certificate);break;}catch{if(i===79)throw Error('Certificat absent');await new Promise(r=>setTimeout(r,100));}}
 const ca=fs.readFileSync(certificate);
 const request=(url,headers={})=>new Promise((resolve,reject)=>{https.get(origin+url,{ca,headers},res=>{let body='';res.on('data',chunk=>body+=chunk);res.on('end',()=>resolve({status:res.statusCode,body}));}).on('error',reject).setTimeout(3000,function(){this.destroy(Error('HTTPS timeout'));});});
 let reply;for(let i=0;i<80;i++){try{reply=await request('/');break;}catch(e){if(i===79)throw Error('TLS indisponible : '+e.message);await new Promise(r=>setTimeout(r,100));}}
 assert.equal(reply.status,200);assert.match(reply.body,/Mes séances/);
 const config=await request('/garmin-config.js');assert.match(config.body,/window.location.origin/);assert(!config.body.includes(key));
 assert.equal((await request('/v1/status')).status,401);
 const status=await request('/v1/status',{Authorization:'Bearer '+key});assert.equal(status.status,200);assert.equal(JSON.parse(status.body).mode,'personal');
 assert.equal((await request('/v1/imports/unknown')).status,401);
 assert.equal((await request('/.env')).status,404);
 assert.equal((await request('/.vision.env')).status,404);
 assert.equal((await request('/deploy/private/.vision.env')).status,404);
 const visionConfig=await request('/vision-config.js');assert.match(visionConfig.body,/window.location.origin/);
 let health;for(let i=0;i<20;i++){health=await request('/vision-health');if(health.status===200)break;await new Promise(r=>setTimeout(r,100));}assert.equal(JSON.parse(health.body).configured,true);
 assert.equal((await request('/app.py')).status,404);
 assert.equal((await request('/deploy/private/setup.py')).status,404);
 const bindings=JSON.parse(docker('inspect','--format','{{json .HostConfig.PortBindings}}',id+'-api'));assert(!bindings||Object.keys(bindings).length===0);
 // Le contrôle TLS ci-dessus utilise la vraie CA. Chromium ignore la CA de
 // test non installée pour le seul parcours UI, pas pour valider la confiance OS.
 browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
 const context=await browser.newContext({ignoreHTTPSErrors:true,viewport:{width:390,height:844},isMobile:true,hasTouch:true});
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(origin);
 for(const eq of ['rameur','tapis','elliptique']){await page.locator('#accueil a[href="#'+eq+'"]').click();await page.locator('#'+eq+' a[href="#manual"]').click();assert(await page.locator('#manual').isVisible());await page.locator('#manual a[href="#accueil"]').click();}
 await page.goto(origin+'/#manual');await page.locator('#manualExport').evaluate(e=>e.open=true);await page.locator('#garminKey').fill(key);await page.locator('#garminConnect').click();await page.waitForFunction(()=>!document.getElementById('garminDisconnect').hidden);
 assert.equal(await page.locator('#garminKey').inputValue(),'');assert.deepEqual(errors,[]);
 await page.goto(origin+'/#automatic');await page.evaluate(()=>setEq('rameur'));await page.locator('#visionUsername').fill('pdo');await page.locator('#visionPassword').fill(password);await page.locator('#visionLoginButton').click();await page.waitForFunction(()=>document.getElementById('visionAuthStatus').textContent.startsWith('Connecté'));
 await page.locator('#visionConsent').check();
 const image={mimeType:'image/png',buffer:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aN1cAAAAASUVORK5CYII=','base64')};
 await page.locator('#photos').setInputFiles([{...image,name:'test1.png'},{...image,name:'test2.png'}]);await page.locator('#frames input').first().waitFor();await page.locator('#analyze').click();await page.waitForFunction(()=>!window.ocrBusy(),{},{timeout:30000});
 assert(await page.locator('#visionReview').isVisible(),await page.locator('#ocrStatus').textContent());assert.equal(await page.locator('#minutes').inputValue(),'');assert.match(await page.locator('#ocrText').textContent(),/2 images reçues ensemble/);
 await page.locator('#visionApply').click();assert.equal(await page.locator('#minutes').inputValue(),'15.35');assert.equal(await page.locator('#power').inputValue(),'');assert.deepEqual(errors,[]);

 console.log('PASS déploiement privé : TLS vérifié avec CA, frontend, proxy authentifié, secrets non servis, aucun port API publié, navigation mobile et connexion au service. Analyse IA groupée et revue avant formulaire validées avec fournisseur OpenAI simulé. Aucun appel Garmin.');
}catch(error){
 try{console.error(docker('logs',id+'-vision','--tail','35'));}catch{}
 throw error;
}finally{
 await browser?.close();for(const name of [id+'-web',id+'-api',id+'-vision'])try{docker('rm','-f',name);}catch{}
 try{docker('network','rm',id);}catch{}fs.rmSync(folder,{recursive:true,force:true});
}
