import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createRequire} from 'node:module';
import {catalogs} from '../../../custom_components/vz_fritz_sms/frontend/vz-sms-i18n.js';
const require=createRequire(import.meta.url);
const {parse}=require('@babel/parser');
const traverse=require('@babel/traverse').default;
const root=new URL('../../../custom_components/vz_fritz_sms/frontend/',import.meta.url);
const placeholders=text=>[...text.matchAll(/\{(\w+)\}/g)].map(m=>m[1]).sort();
function parity(it,en){
  assert.deepEqual(Object.keys(it).sort(),Object.keys(en).sort());
  for(const key of Object.keys(en)){
    assert.ok(it[key].trim()&&en[key].trim(),key);
    assert.deepEqual(placeholders(it[key]),placeholders(en[key]),key);
  }
}
function checkSource(source){
  const tree=parse(source,{sourceType:'module'});
  let visibleScope;
  function checkVisible(node){
    if(!node)return;
    if(node.type==='Identifier'){
      const binding=visibleScope?.getBinding(node.name),init=binding?.path.node.init;
      if(binding?.constant&&init&&['StringLiteral','TemplateLiteral','ArrayExpression'].includes(init.type))checkVisible(init);
    }
    if(node.type==='StringLiteral')assert.match(node.value,/^(?:|—| · |\. | )$/,'Hardcoded visible text: '+node.value);
    if(node.type==='TemplateLiteral')for(const part of node.quasis)checkVisible({type:'StringLiteral',value:part.value.cooked});
    if(node.type==='ArrayExpression')node.elements.forEach(checkVisible);
    if(node.type==='ConditionalExpression'){checkVisible(node.consequent);checkVisible(node.alternate);}
    if(node.type==='LogicalExpression'){checkVisible(node.left);checkVisible(node.right);}
    if(node.type==='BinaryExpression'&&node.operator==='+'){checkVisible(node.left);checkVisible(node.right);}
  }
  traverse(tree,{
    CallExpression(path){
      visibleScope=path.scope;
      const {callee,arguments:args}=path.node;
      const name=callee.name||callee.property?.name;
      if(name==='el'&&args[0]?.value!=='style')checkVisible(args[2]);
      if(name==='_announce'||name==='_meta')checkVisible(args[0]);
      if(name==='append'||name==='replaceChildren')args.slice(callee.type==='Identifier'&&name==='append'?1:0).forEach(checkVisible);
      if(name==='button'||name==='field')checkVisible(args[0]);
      if(name==='field')checkVisible(args[2]);
      if(name==='setAttribute'&&['aria-label','title','placeholder'].includes(args[0]?.value))checkVisible(args[1]);
      if(['_tell','_cancelDialog'].includes(name)){
        function checkCode(node){
          if(node?.type==='StringLiteral')assert.ok(Object.hasOwn(catalogs.en,node.value),'Missing notice key '+node.value);
          if(node?.type==='ConditionalExpression'){checkCode(node.consequent);checkCode(node.alternate);}
        }
        checkCode(args[0]);
        checkCode(args[1]);
      }
      if(['_t','t','translate'].includes(name)){
        const key=args[name==='translate'?1:0];
        if(key?.type==='ConditionalExpression')for(const variant of [key.consequent,key.alternate])if(variant.type==='StringLiteral')assert.ok(Object.hasOwn(catalogs.en,variant.value),'Missing conditional key '+variant.value);
        if(key?.type==='StringLiteral'){
          assert.ok(Object.hasOwn(catalogs.en,key.value),'Missing key '+key.value);
          const params=args[name==='translate'?2:1];
          if(params?.type==='ObjectExpression'){
            assert.deepEqual(params.properties.map(p=>p.key.name||p.key.value).sort(),placeholders(catalogs.en[key.value]),key.value);
          }
        }
      }
    },
    AssignmentExpression(path){
      visibleScope=path.scope;
      if(['textContent','placeholder','title'].includes(path.node.left.property?.name) && !(path.node.left.property?.name==='textContent' && path.node.left.object?.name==='style'))checkVisible(path.node.right);
      if(path.node.left.property?.name==='innerHTML'){
        const right=path.node.right;
        assert.equal(right.type,'TemplateLiteral');
        assert.equal(right.expressions.length,0);
        const markup=right.quasis[0].value.cooked.replace(/<style>[\s\S]*?<\/style>/g,'');
        assert.doesNotMatch(markup,/>\s*[^<\s][^<]*</,'Visible static markup');
      }
    },
    BinaryExpression(path){
      if(['===','!==','==','!='].includes(path.node.operator)){
        const operands=[path.node.left,path.node.right];
        for(const [index,node] of operands.entries()){
          if(node.type==='MemberExpression' && ['message','title','detail'].includes(node.property?.name||node.property?.value) && ['StringLiteral','TemplateLiteral'].includes(operands[1-index].type))assert.fail('Logic depends on message, title or detail text');
          assert.ok(!(node.type==='MemberExpression'&&node.object.type==='MemberExpression'&&node.object.property?.name==='_notice'&&node.property?.name==='title'),'Logic depends on notice title');
          assert.ok(!(node.type==='CallExpression'&&['_t','t','translate'].includes(node.callee.name||node.callee.property?.name)),'Logic depends on translated text');
        }
      }
    }
  });
}
parity(catalogs.it,catalogs.en);
const sources=['vz-sms-panel.js','vz-sms-host.js'].map(file=>fs.readFileSync(new URL(file,root),'utf8'));
sources.forEach(checkSource);
for(const key of Object.keys(catalogs.en)){
  const reference=key.replace(/_(one|other)$/,'');
  assert.ok(sources.some(source=>source.includes("'"+reference+"'")) || (key==='missing_translation' && fs.readFileSync(new URL('vz-sms-i18n.js',root),'utf8').includes("catalog['missing_translation']")),'Unused key '+key);
}
for(const key of Object.keys(catalogs.en).filter(k=>k.endsWith('_one'))){
  const other=key.replace(/_one$/,'_other');
  assert.ok(Object.hasOwn(catalogs.en,other),'Missing plural '+other);
  assert.deepEqual(placeholders(catalogs.en[key]),placeholders(catalogs.en[other]),key);
}
// Negative controls must fail independently.
assert.throws(()=>parity({...catalogs.it,extra:'x'},catalogs.en));
assert.throws(()=>parity({...catalogs.it,selection_label:'{wrong}'},catalogs.en));
assert.throws(()=>checkSource("button('Hardcoded label',fn);"),/Hardcoded visible text/);
assert.throws(()=>checkSource("button(t('missing_key'),fn);"),/Missing key/);
assert.throws(()=>checkSource("t('selection_label',{wrong:1});"));
assert.throws(()=>checkSource("if (notice.title === t('loaded')) {}"),/Logic depends/);
assert.throws(()=>checkSource("if (this._notice.title === 'Registro caricato') {}"),/Logic depends/);
assert.throws(()=>checkSource("if (result.message === 'historic text') {}"),/Logic depends/);
assert.throws(()=>checkSource("if (result['message'] === `historic text`) {}"),/Logic depends/);
assert.throws(()=>checkSource("this._announce('Untranslated announcement');"),/Hardcoded visible text/);
assert.throws(()=>checkSource("const label='Untranslated'; this._announce(label);"),/Hardcoded visible text/);
assert.throws(()=>checkSource("this._meta([['Label',value]]);"),/Hardcoded visible text/);
assert.throws(()=>checkSource("node.append(`Untranslated text`);"),/Hardcoded visible text/);
console.log('Catalog parity and static negative controls passed:',Object.keys(catalogs.en).length,'keys');
