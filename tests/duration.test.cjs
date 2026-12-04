const test=require('node:test'),assert=require('node:assert/strict');
const {fromParts,parts}=require('../duration.js');
test('10:08 est affiché 10 minutes 08 secondes et conserve 608 secondes',()=>{const value=fromParts('10','08');assert.equal(value,608/60);assert.deepEqual(parts(value),{minutes:10,seconds:8,totalSeconds:608,clock:'10:08'});});
test('les conversions décimales de l’OCR ne deviennent pas des secondes',()=>{assert.equal(parts(10.133333333333333).clock,'10:08');assert.equal(parts(15.35).clock,'15:21');assert.equal(parts(1+2/60).clock,'1:02');assert.equal(parts(62.25).clock,'1:02:15');});
test('la durée inconnue reste vide, avec minutes ou secondes seules autorisées',()=>{assert.equal(fromParts('',''),null);assert.equal(parts(''),null);assert.equal(fromParts('10',''),10);assert.equal(fromParts('','8'),8/60);});
test('aucune seconde hors limites ou saisie ambiguë n’est convertie',()=>{for(const [m,s] of [['10','60'],['10','-1'],['10.13','8'],['10','1.5'],['Infinity','8'],['10081','0']])assert.throws(()=>fromParts(m,s));for(const v of ['bad',Infinity,-1])assert.equal(parts(v),null);});
