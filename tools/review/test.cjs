const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert');
const read=n=>fs.readFileSync(path.join(__dirname,n));
vm.runInThisContext(read('engine.js').toString());
const bin=read('review.wasm');
const data=jawData(Uint8Array.from(fs.readFileSync(process.argv[2])).buffer);
const runner=reviewEngine(bin,data);
let stats=runner.verify();
console.log(JSON.stringify(stats));
for(const mode of ['bone','shape','mixed']) {
 const v=runner.evaluate(0,mode,1);
 console.log(mode,v.degrees,Array.from(v.values).map(i=>+i.toFixed(5)));
}
assert(stats.ok);
if(data.paths?.length){
  const batches=data.batches.filter(b=>['topLip','bottomLip'].includes(b[0]));
  assert.equal(batches.length,2);
  for(let k=0;k<2;k++){
    const [,i,count]=batches.find(b=>b[0]===(k?'bottomLip':'topLip'));
    const ids=new Set(data.indices.slice(i,i+count));
    assert(data.paths[k].every(id=>ids.has(id)));
    assert(!data.paths[1-k].slice(1,-1).some(id=>ids.has(id)));
  }
  for(let k=0;k<data.poses.length;k++){
    const {values,vertices}=runner.evaluate(k,'mixed',1);
    for(let j=0;j<2;j++){
      const pts=data.paths[j].map(i=>Array.from(vertices.slice(i*7,i*7+3)));
      const seg=pts.slice(1).map((p,i)=>p.map((c,a)=>c-pts[i][a]));
      const turns=seg.slice(1).map((p,i)=>p.reduce((a,v,l)=>a+v*seg[i][l],0)/(Math.hypot(...p)*Math.hypot(...seg[i])));
      assert(Math.abs(Math.min(...turns)-values[10+j*4])<1e-5);
      assert(values[8+j*4]>=values[3]-.0001);
    }
  }
  const prev=data.paths[0][1];data.paths[0][1]=data.n;
  assert.throws(()=>reviewEngine(bin,data).evaluate(0,'mixed',1));
  data.paths[0][1]=prev;
}
for(let k=0;k<data.poses.length;k++){
 const reset=runner.evaluate(k,'mixed',0);
 assert(reset.values[0]<.0001);
 for(const mode of ['bone','shape','mixed']){
   for(let i=0;i<=20;i++){
     const {values:v}=runner.evaluate(k,mode,i/20);
     assert(v[5]<.0001&&v[7]<.001);
     if(mode==='shape')assert(v[6]<.0001);
   }
 }
}
const idx=data.indices[0];
data.indices[0]=data.n;
assert.throws(()=>reviewEngine(bin,data).evaluate(0,'mixed',0));
data.indices[0]=idx;
const demo=reviewEngine(bin,{n:3,base:new Float32Array([0,0,0,1,0,0,0,1,0]),indices:new Uint32Array([0,1,2])});
assert.equal(demo.evaluate(0,'mixed',0).vertices[5],1);
assert.equal(demo.camera(0,0,[0,0,0],2,1,10)[0],1);
console.log('PASS');
