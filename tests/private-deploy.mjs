// Véritable Caddy/TLS + passerelle Docker. Aucune connexion réelle à Garmin.
import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import https from 'node:https';
import net from 'node:net';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
const docker=(...args)=>execFileSync('docker',args,{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim();
const id='sport-private-test-'+process.pid,folder=fs.mkdtempSync(path.join(os.tmpdir(),id));
let browser;
try{
 docker('build','-f','deploy/private/Dockerfile','-t','app-sport-private:test','.');
 const port=await new Promise(resolve=>{const server=net.createServer();server.listen(0,'127.0.0.1',()=>{const p=server.address().port;server.close(()=>resolve(p));});});
 const origin='https://127.0.0.1:'+port,key='test-only-not-a-real-service-key-1234567890';
 docker('network','create',id);
 docker('run','-d','--name',id+'-api','--network',id,'--network-alias','garmin','--read-only','--tmpfs','/tmp:mode=1777','--tmpfs','/data:uid=10001,gid=10001,mode=0700','-e','APP_SPORT_API_KEY='+key,'-e','GARMIN_EMAIL=fake@example.invalid','-e','GARMIN_PASSWORD=test-only','-e','ALLOWED_ORIGINS='+origin,'app-sport-garmin:test');
 docker('run','-d','--name',id+'-web','--network',id,'-e','APP_SPORT_LAN_HOST=127.0.0.1','-e','NO_PROXY=garmin','-p','127.0.0.1:'+port+':8443','app-sport-private:test');
 const certificate=path.join(folder,'ca.crt');
 for(let i=0;i<80;i++){try{docker('cp',id+'-web:/data/caddy/pki/authorities/local/root.crt',certificate);break;}catch{if(i===79)throw Error('Certificat absent');await new Promise(r=>setTimeout(r,100));}}
 const ca=fs.readFileSync(certificate);
 const request=(url,headers={})=>new Promise((resolve,reject)=>{https.get(origin+url,{ca,headers},res=>{let body='';res.on('data',chunk=>body+=chunk);res.on('end',()=>resolve({status:res.statusCode,body}));}).on('error',reject);});
 let reply;for(let i=0;i<80;i++){try{reply=await request('/');break;}catch(e){if(i===79)throw Error('TLS indisponible : '+e.message);await new Promise(r=>setTimeout(r,100));}}
 assert.equal(reply.status,200);assert.match(reply.body,/Mes séances/);
 const config=await request('/garmin-config.js');assert.match(config.body,/window.location.origin/);assert(!config.body.includes(key));
 assert.equal((await request('/v1/status')).status,401);
 const status=await request('/v1/status',{Authorization:'Bearer '+key});assert.equal(status.status,200);assert.equal(JSON.parse(status.body).mode,'personal');
 assert.equal((await request('/v1/imports/unknown')).status,401);
 assert.equal((await request('/.env')).status,404);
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
 await page.goto(origin+'/#manual');await page.locator('#garminKey').fill(key);await page.locator('#garminConnect').click();await page.waitForFunction(()=>!document.getElementById('garminDisconnect').hidden);
 assert.equal(await page.locator('#garminKey').inputValue(),'');assert.deepEqual(errors,[]);
 console.log('PASS déploiement privé : TLS vérifié avec CA, frontend, proxy authentifié, secrets non servis, aucun port API publié, navigation mobile et connexion au service. Aucun appel Garmin.');
}finally{
 await browser?.close();for(const name of [id+'-web',id+'-api'])try{docker('rm','-f',name);}catch{}
 try{docker('network','rm',id);}catch{}fs.rmSync(folder,{recursive:true,force:true});
}
