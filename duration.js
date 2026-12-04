/* Durée humaine en minutes/secondes ; minutes décimales réservées au modèle interne. */
(function(root){
'use strict';
const MAX_SECONDS=7*86400;
function fromParts(minutes,seconds){
 const m=String(minutes).trim(),s=String(seconds).trim();if(!m&&!s)return null;
 if(m&&!/^\d+$/.test(m))throw Error('Saisis un nombre entier de minutes.');
 if(s&&!/^\d+$/.test(s))throw Error('Saisis un nombre entier de secondes.');
 const total=Number(m||0)*60+Number(s||0);
 if(Number(s||0)>59)throw Error('Les secondes doivent être comprises entre 0 et 59.');
 if(!Number.isSafeInteger(total)||total>MAX_SECONDS)throw Error('Vérifie la durée de la séance (sept jours maximum).');
 return total/60;
}
function parts(value){
 if(value===''||value===null||value===undefined)return null;
 const number=Number(value),total=Math.round(number*60);
 if(!Number.isFinite(number)||number<0||!Number.isSafeInteger(total)||total>MAX_SECONDS)return null;
 const minutes=Math.floor(total/60),seconds=total%60;
 const clock=minutes>=60?Math.floor(minutes/60)+':'+String(minutes%60).padStart(2,'0')+':'+String(seconds).padStart(2,'0'):minutes+':'+String(seconds).padStart(2,'0');
 return {minutes,seconds,totalSeconds:total,clock};
}
root.SportDuration={fromParts,parts};if(typeof module!=='undefined')module.exports=root.SportDuration;
})(typeof window!=='undefined'?window:globalThis);
