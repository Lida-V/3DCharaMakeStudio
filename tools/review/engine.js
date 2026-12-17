// Host bindings. All vertex positions and distances passed to the C++ kernel are in mm.
function jawData(buffer) {
  const header=new DataView(buffer);
  if(header.getUint32(0,true)!==0x3157414a) throw Error("Invalid JAW1");
  const size=header.getUint32(4,true);
  if(size%4 || size>8e6 || size+8>buffer.byteLength) throw Error("Invalid header");
  const data=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,8,size)));
  let offset=8+size;
  function take(len,type=Float32Array){
    const a=new type(buffer,offset,len);offset+=len*4;return a;
  }
  const {n,count,poses}=data;
  const paths=data.paths??[];
  if(!Array.isArray(paths)||paths.length&&(paths.length!==2||!paths.every((p,k)=>
    Array.isArray(p)&&p.length>=3&&p.length<=4096&&p.every(i=>Number.isInteger(i)&&i>=0&&i<n)&&
    p[0]===data.ids[2]&&p[p.length-1]===data.ids[3]&&p.includes(data.ids[k])&&new Set(p).size===p.length)))throw Error("Invalid lip path");
  if(data.format!==1 || !Number.isInteger(n)|| n<1||n>2000000 || !Number.isInteger(count)||count%3 || count<3 ||
     !Array.isArray(poses)||poses.length<1||poses.length>100 || data.angles.length!==poses.length ||
     !data.angles.every(Number.isFinite)||!data.pivot.every(Number.isFinite)||data.pivot.length!==2 ||
     !data.center.every(Number.isFinite)||data.center.length!==3||!(data.span>0)||
     data.ids.length!==9||!data.ids.every(i=>Number.isInteger(i)&&i>=0&&i<n)||
     !data.batches.every(([k,i,l])=>typeof k==='string'&&Number.isInteger(i)&&Number.isInteger(l)&&i>=0&&l>0&&i+l<=count&&!(i%3||l%3)))throw Error("Invalid JAW1 topology");
  const base=take(n*3), weight=take(n), deltas=poses.map(()=>take(n*3)), indices=take(count,Uint32Array);
  if(offset!==buffer.byteLength) throw Error("Invalid JAW1 size");
  return {...data,base,weight,deltas,indices};
}

function reviewEngine(binary,data) {
  const e=new WebAssembly.Instance(new WebAssembly.Module(binary)).exports;
  const {n,base,weight,indices,deltas,ids,pivot}=data;
  let end=e.start();
  function alloc(words) {const p=end; end+=4*words;return p}
  const src=alloc(3*n),delta=alloc(3*n),w=alloc(n),idx=alloc(indices.length),output=alloc(7*n),
        markers=alloc(9),result=alloc(16),mat=alloc(16);
  const paths=(data.paths||[]).map(p=>[alloc(p.length),p]);
  if(end>384*1024*1024)throw Error("Mesh exceeds 384 MiB review limit");
  const mem=e.memory;
  if(end>mem.buffer.byteLength)mem.grow(Math.ceil((end-mem.buffer.byteLength)/65536));
  const f=(addr,len)=>new Float32Array(mem.buffer,addr,len);
  f(src,3*n).set(base);
  if(weight)f(w,n).set(weight);
  new Uint32Array(mem.buffer,idx,indices.length).set(indices);
  if(ids)new Uint32Array(mem.buffer,markers,9).set(ids);
  for(const [ptr,p] of paths)new Uint32Array(mem.buffer,ptr,p.length).set(p);
  const values=f(result,8+paths.length*4), matrix=f(mat,16), vertices=f(output,n*7);
  let current=-1;
  const chin=data.chinPitch;
  let appliedPitch=0;
  if(chin && (!Array.isArray(chin.span)||chin.span.length!==2||!chin.span.every(Number.isFinite)||
    chin.span[0]<0||chin.span[0]>=chin.span[1]||chin.span[1]>90||!Array.isArray(chin.points)||
    chin.points.length>n||!chin.points.every(p=>Array.isArray(p)&&p.length===4&&p.every(Number.isFinite)&&Number.isInteger(p[0])&&p[0]>=0&&p[0]<n)))throw Error('Invalid pitch correction');
  function evaluate(key,mode,t,pitch=0){
    if(chin){
      const [start,limit]=chin.span;
      const u=Math.min(1,Math.max(0,(Math.abs(pitch)-start)/(limit-start)));
      const blend=u*u*(3-2*u);
      if(appliedPitch!==blend){
        const rest=f(src,3*n);
        for(const [i,x,y,z] of chin.points){
          const k=3*i;
          rest[k]=base[k]+blend*x;rest[k+1]=base[k+1]+blend*y;rest[k+2]=base[k+2]+blend*z;
        }
        appliedPitch=blend;
      }
    }
    if(deltas&&current!==key){f(delta,3*n).set(deltas[key]);current=key}
    const ease=mode==='mixed'?(data.jawEaseIn??0):0;
    if(!Number.isFinite(ease)||ease<0||ease>1)throw Error("Invalid jaw response");
    const degrees=ids&&mode!=='shape'?data.angles[key]*t*(1-ease*(1-t)):0;
    const a=degrees*Math.PI/180,c=Math.cos(a),s=Math.sin(a),[y,z]=pivot||[0,0];
    const flat=e.pose(n,indices.length/3,src,delta,w,idx,output,y,z,c,s,mode==='bone'?0:t,result);
    if(flat<0||ids&&e.measure(n,src,output,markers,result,y,z,c,s)<0)throw Error("Invalid mesh indices");
    paths.forEach(([ptr,p],i)=>{
      if(e.pathMetrics(n,output,p.length,ptr,result+32+16*i)<0)throw Error("Invalid path geometry");
    });
    return {degrees,flat,values,vertices};
  }
  function camera(yaw,pitch,center,span,aspect,depth){
    const a=yaw*Math.PI/180,b=pitch*Math.PI/180;
    e.camera(mat,Math.cos(a),Math.sin(a),Math.cos(b),Math.sin(b),...center,2/(span*aspect),2/span,1/depth);
    return matrix;
  }
  function verify(){
    const slots=paths.length?[1,3,4,5,6,8,9,12,13]:[1,3,4,5,6];
    const start=performance.now(), errors=Array(slots.length+1).fill(0);
    const tested=new Set();
    for(const [key,mode,t,expected] of data.tests||[]){
      if(!Number.isInteger(key)||key<0||key>=deltas.length||!['mixed','shape','bone'].includes(mode)||
        ![0,.25,.5,.75,1].includes(t)||expected.length!==slots.length||!expected.every(Number.isFinite))throw Error('Invalid Blender test');
      tested.add([key,mode,t].join('/'));
      const v=evaluate(key,mode,t).values;
      slots.forEach((slot,i)=>errors[i]=Math.max(errors[i],Math.abs(expected[i]-v[slot])));
      errors[slots.length]=Math.max(errors[slots.length],v[7]);
    }
    const max=Math.max(...errors);
    return {count:data.tests?.length||0,errors,max,ms:performance.now()-start,
      ok:Number.isFinite(max)&&max<.01&&deltas?.length>0&&tested.size>=deltas.length*15};
  }
  return {evaluate,camera,verify};
}
