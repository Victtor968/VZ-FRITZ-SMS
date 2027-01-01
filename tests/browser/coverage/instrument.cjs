const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {createInstrumenter}=require('istanbul-lib-instrument');
const {createCoverageMap}=require('istanbul-lib-coverage');
const source=process.argv[2],out=process.argv[3];
if(!source||!out)throw new Error('Usage: node instrument.cjs SOURCE_FRONTEND OUT_DIR');
fs.mkdirSync(out,{recursive:true});
const files=fs.readdirSync(source).filter(n=>n.endsWith('.js')).sort(), inventory={},zero={};
for(const name of files){
 const original=fs.readFileSync(path.join(source,name),'utf8'),key='frontend/'+name;
 const instr=createInstrumenter({esModules:true,compact:false,coverageVariable:'__coverage__',preserveComments:true,produceSourceMap:true});
 const code=instr.instrumentSync(original,key),cov=instr.lastFileCoverage();
 fs.writeFileSync(path.join(out,name),code);
 zero[key]=cov;
 inventory[key]={sha256:crypto.createHash('sha256').update(original).digest('hex'),statements:Object.keys(cov.s).length,functions:Object.keys(cov.f).length,branches:Object.values(cov.b).reduce((n,a)=>n+a.length,0)};
}
fs.writeFileSync(path.join(out,'package.json'),'{"type":"module","private":true}\n');
fs.writeFileSync(path.join(out,'coverage-zero.json'),JSON.stringify(zero,null,2)+'\n');
fs.writeFileSync(path.join(out,'inventory.json'),JSON.stringify(inventory,null,2)+'\n');
console.log(JSON.stringify(inventory,null,2));