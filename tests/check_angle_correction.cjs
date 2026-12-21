// node tests/check_angle_correction.cjs
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const src=fs.readFileSync(path.join(__dirname,'../3DCharaMakeStudio.html'),'utf8');
const segment=(s,t)=>src.slice(src.indexOf(s),src.indexOf(t,src.indexOf(s)));
const lib=segment('const angleKey =','function studyLabel(')+segment('function smooth01(', '\n')+segment('function portraitWeights(', 'let activeFocus');
const {usableAngle,internalFaceKey,profileAmount,portraitWeights}=Function(lib+';return {usableAngle,internalFaceKey,profileAmount,portraitWeights}')();
function key(key,pos=[1,0,0],names=[key]){
 return {key,binds:[{targetIdx:0,mesh:{targetNames:names,morphTargets:[{pos}]}}]};
}
for(const k of ['AFXF_TongueLift','AFXF_TonguePass','AFXF_Seal','AFXF_ShoutPull']){
 assert(internalFaceKey(k));assert(!usableAngle(key(k)));
}
assert(!internalFaceKey('tongueOut'));
assert(!usableAngle(key('AFXF_Design45_R',[0,0,0])));
assert(!usableAngle(key('AFXF_SmileProfile')));
for(const name of ['happy','mouthSmileLeft','mouthSmileRight'])assert(usableAngle(key('AFXF_SmileProfile',[.1],['AFXF_SmileProfile',name])));
const amt=[{targetIdx:0,weight:.8}];
assert.equal(profileAmount(['happy'],amt),.8);
assert.equal(profileAmount(['jawOpen'],amt),0);
assert.equal(profileAmount(['mouthSmileRight'],amt),.4);
for(const sign of [1,-1]){
 const side=sign>0?'L':'R';
 for(const a of [30,45,60,90]){
  const k='AFXF_Design'+a+'_'+side;
  assert(usableAngle(key(k)));assert.equal(portraitWeights(a*sign,0)[k],1);
 }
 for(let i=0;i<=1200;i++){
  const w=portraitWeights(sign*i/10,0);
  const az=Object.entries(w).filter(([k])=>k.startsWith('AFXF_Design'));
  assert(az.every(([k,v])=>k.endsWith(side)&&v>0&&v<=1));
  if(i>=300&&i<=900)assert(Math.abs(az.reduce((s,[k,v])=>s+v,0)-1)<1e-7);
 }
 assert.equal(portraitWeights(sign*42,25).AFXF_HighOblique25,1);
 assert.equal(portraitWeights(sign*42,-25).AFXF_Low25,1);
}
console.log('angle correction OK');
const {withoutViewWeights}=Function(lib+';return {withoutViewWeights}')();
const mixed=[0,1,2,3,4].map(targetIdx=>({targetIdx,weight:.6}));
const names=['AFXF_Design45_L','blink','AFXF_High25','AFXF_SmileProfile','AFXF_TongueLift'];
assert.deepEqual(withoutViewWeights({targetNames:names},mixed),[mixed[1],mixed[4]]);
assert.deepEqual(withoutViewWeights({},mixed),mixed);
assert.equal(mixed.length,5);
const viewLayers = Function(lib+';return viewLayers')();
const base=key("AFXF_Design45_L"), extra=key("AFXF_FaceDesign45_L");
assert(usableAngle(extra));assert(internalFaceKey(extra.key));
assert(!usableAngle(key("AFXF_FaceDesign45_L",[0])));
assert(!internalFaceKey("AFXF_FaceSmileProfile"));
const layers=(on,added,gain)=>viewLayers([base,extra],portraitWeights(45,0),on,added,gain,true);
assert.deepEqual(layers(true,true,.6),[[base,1],[extra,.6]]);
assert.deepEqual(layers(true,false,.6),[[base,1]]);
assert.deepEqual(layers(false,false,1),[]);
assert.deepEqual(viewLayers([base],portraitWeights(45,0),true,false,.4,false),[[base,.4]]);
assert.deepEqual(viewLayers([base,extra],portraitWeights(0,0),true,true,1,true),[]);
