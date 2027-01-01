// Full acceptance has no selective flags, even when the caller uses npm test --.
const {spawnSync}=require('node:child_process');
const fs=require('node:fs');
const path=require('node:path');
if(Object.hasOwn(process.env,'ONLY_TEST') || process.argv.length!==2){
  console.error('Full gate cannot be filtered; use explicit test:partial for diagnosis.');
  process.exit(1);
}
const out=path.join(__dirname,'output');
fs.mkdirSync(out,{recursive:true});
// Never let an earlier successful measurement survive a failing full invocation.
for(const name of ['functional-results.json','functional-coverage.json'])fs.rmSync(path.join(out,name),{force:true});
function run(args){
  const r=spawnSync(process.execPath,args,{cwd:__dirname,stdio:'inherit'});
  if(r.error || r.status!==0)process.exit(r.status||1);
}
run(['i18n-static.mjs']);
run(['instrument.cjs','../../../custom_components/vz_fritz_sms/frontend',out]);
run(['functional.mjs',out]);
const report=JSON.parse(fs.readFileSync(path.join(out,'functional-results.json'),'utf8'));
const expected=JSON.parse(fs.readFileSync(path.join(__dirname,'expected-scenarios.json'),'utf8'));
const actual=report.results.map(x=>x.name);
if(!Array.isArray(expected) || expected.length===0 || new Set(expected).size!==expected.length || JSON.stringify(actual)!==JSON.stringify(expected))throw Error('Acceptance scenario inventory differs from the frozen expected list');
if(report.partial!==false || !report.results.length || report.errors.length || report.results.some(x=>x.pass!==true) || ['statements','functions','branches','lines'].some(k=>report.summary[k].covered!==report.summary[k].total || report.summary[k].skipped!==0))throw Error('Incomplete full acceptance evidence');
