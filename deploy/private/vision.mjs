// Adaptateur LAN du Worker existant : même protocole, authentification, quotas,
// validation et appel Responses API. Miniflare exécute le Worker avec workerd.
import {Miniflare} from 'miniflare';
import {build} from 'esbuild';
import {pathToFileURL} from 'node:url';
export async function start(options={}){
const names=['OPENAI_API_KEY','OPENAI_MODEL','AUTH_USERS_JSON','SESSION_HMAC_KEY','ALLOWED_ORIGINS','USER_MINUTE_LIMIT','USER_DAILY_LIMIT','USER_DAILY_IMAGES','GLOBAL_DAILY_IMAGES','LOGIN_IP_LIMIT'];
const bindings=Object.fromEntries(names.filter(name=>process.env[name]).map(name=>[name,process.env[name]]));
const script=(await build({entryPoints:['backend/src/worker.mjs'],bundle:true,write:false,format:'esm',platform:'browser'})).outputFiles[0].text;
const runtime=new Miniflare({modules:true,script,host:'0.0.0.0',port:8787,compatibilityDate:'2025-04-01',durableObjects:{VISION_QUOTA:{className:'VisionQuota',useSQLite:true}},durableObjectsPersist:process.env.VISION_DATA_DIR||'/data/quotas',bindings,...options});
await runtime.ready;
console.log('Service IA privé démarré. Aucun secret ni contenu d’image journalisé.');
for(const signal of ['SIGTERM','SIGINT'])process.on(signal,async()=>{await runtime.dispose();process.exit(0);});
return runtime;
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)await start();
