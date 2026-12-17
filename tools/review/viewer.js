const EN=LANG==='en', T=(ja,en)=>EN?en:ja;
const $=id=>document.getElementById('cr'+id);
const dlg=document.createElement('dialog');
dlg.id='meshReview';dlg.setAttribute('aria-labelledby','crHeading');dlg.dataset.noi18n='';
document.body.appendChild(dlg);
const btn=(id,title)=>'<button type="button" id="cr'+id+'">'+title+'</button>';
const row=(id,items)=>'<div class="crRow" id="cr'+id+'">'+items.map(it=>btn(...it)).join('')+'</div>';
const group=(title,body,id='')=>'<div class="crGroup" id="cr'+id+'"><div class="crTitle">'+title+'</div>'+body+'</div>';
dlg.innerHTML='<div class="crShell"><div class="crHead"><strong id="crHeading">'+T('統合検査','Model inspection')+'</strong><span class="crTag">C++ / WebAssembly</span><span id="crName"></span>'+
 btn('Snapshot',T('現在の3Dモデル','Current 3D model'))+btn('Mouth',T('口と顎','Jaw rig'))+btn('Close',T('閉じる ×','Close ×'))+'</div>'+
 '<div class="crBody"><div class="crStage"><canvas id="crCanvas"></canvas><canvas id="crTrace" style="pointer-events:none;position:absolute;inset:0"></canvas><div id="crDivider"></div><div id="crLabel" class="crOverlay"></div><div class="crOverlay" id="crLabel2"></div><div id="crHelp"></div></div>'+
 '<div class="crPanel">'+group(T('視点','Camera'),row('Cams',[['Front',T('正面','Front')],['Obl','45°'],['Side','90°'],['Flip',T('左右反転','Other side')]])+
 '<div style="height:7px"></div>'+row('Pitch',[['High',T('俯瞰 35°','Above 35°')],['Low',T('あおり 35°','Below 35°')]])+'<div style="height:7px"></div>'+row('View',[['Split',T('2画面','Dual')],['Orbit',T('回転','Orbit')],['Reset',T('リセット','Reset')]]),'Camera')+
 group(T('駆動を分けて確認','Isolate controls'),row('Modes',[['Bone',T('顎骨のみ','Bone')],['Shape',T('口形のみ','Shape')],['Mixed',T('併用','Both')]])+
 '<div class="crNote" id="crExplain"></div>','Rig')+
 group(T('口形','Viseme'),row('Keys',[])+'<label class="crStrength" for="crAmount">'+T('強さ','Strength')+'<output id="crValue"></output></label><input type="range" id="crAmount" min="0" max="100" value="100">'+
 row('Timing',[['Zero','0%'],['Half','50%'],['Full','100%'],['Play',T('▶ 往復','▶ Loop')]]),'Pose')+
 group(T('部位の分離','Segmentation'),'<select id="crRegion" aria-label="'+T('分離する部位','Isolate part')+'"></select>','Segments')+
 group(T('3Dパス計測','3D path metrics'),row('Paths',[['Top',T('上唇','Upper')],['Bottom',T('下唇','Lower')],['Bend',T('折れ点','Bends')]])+
 '<div id="crReadout" class="crMeter"></div><div class="crNote">'+T('透視線は上唇が橙、下唇が青。白丸は最大の折れ角。左右差は各パスの左右半分の長さの差。','X-ray overlay. Orange upper, blue lower. White dots mark maximum turns. Asymmetry compares half lengths.')+'</div>','PathTools')+
 group(T('表示','Display'),row('Look',[['Toon',T('トゥーン','Toon')],['Ink',T('輪郭線','Outline')]])+
 '<div style="height:7px"></div>'+row('Display',[['Color',T('部位色','Parts')],['Clay',T('クレイ','Clay')],['Heat',T('変位','Delta')],['Wire',T('ワイヤー','Wire')]])+
 '<div style="height:7px"></div>'+row('Layers',[['Skin',T('顔の表面','Face')],['Hair',T('髪','Hair')],['Teeth',T('歯','Teeth')],['Tongue',T('舌','Tongue')]])+
 '<div id="crLegend" class="crNote"></div>','Show')+
 group(T('測定値','Measurements'),'<div class="crMeter" id="crMetrics"></div><div class="crNote" id="crSource"></div>','Measurements')+'</div></div>'+
 '<div class="crFoot">'+btn('Load',T('検査用 .jaw を開く','Open .jaw'))+'<input type="file" id="crFile" accept=".jaw" hidden>'+btn('Check',T('Blenderと照合','Check against Blender'))+
 '<span id="crStatus" role="status"></span></div></div>';
const run=document.getElementById('openReview');
run.textContent=T('統合検査  ·  C++','Inspect  ·  C++');
const binary=Uint8Array.from(atob('__WASM__'),c=>c.charCodeAt(0));
const canvas=$('Canvas');
const movie=document.createElement('video'),watch=document.createElement('button');
watch.textContent=T('確認動画','Review video');watch.hidden=true;
$('Close').before(watch);
movie.controls=true;movie.playsInline=true;movie.hidden=true;
movie.style.cssText='position:absolute;inset:0;width:100%;height:100%;background:#121c2e;z-index:4;object-fit:contain';
canvas.parentElement.append(movie);
function endMovie(){
  movie.pause();movie.hidden=true;
  if(movie.src){URL.revokeObjectURL(movie.src);movie.removeAttribute('src');movie.load()}
  watch.textContent=T('確認動画','Review video');watch.setAttribute('aria-pressed','false');
  dlg.querySelector('.crPanel').inert=false;
}
watch.onclick=async()=>{
  if(!movie.hidden){endMovie();return}
  stop();draw();
  const id=++request;
  try{
    const r=await fetch('/api/mouth-video',{headers:{'X-Bridge-Token':BRIDGE.token},cache:'no-store'});
    if(!r.ok||r.headers.get('X-Jaw-SHA256')!==data?.cacheSHA)throw Error(T('この検査版の動画は未登録です。','No video matches this inspection cache.'));
    const blob=await r.blob();
    if(id!==request||!dlg.open)return;
    movie.src=URL.createObjectURL(blob);movie.hidden=false;
    dlg.querySelector('.crPanel').inert=true;
    watch.setAttribute('aria-pressed','true');watch.textContent=T('3Dに戻る','Back to 3D');
    await movie.play();
  }catch(e){if(request===id)status(e.message,true)}
};
dlg.querySelector('.crPanel').insertBefore($('Look'),$('Camera'));
$('Look').style.marginBottom='13px';
const ctx=$('Trace').getContext('2d');
const trace={Top:true,Bottom:true,Bend:true};
const regionNames={topLip:T('上唇の縁','Upper lip rim'),bottomLip:T('下唇の縁','Lower lip rim'),upper:T('上歯','Upper teeth'),lower:T('下歯','Lower teeth'),tongue:T('舌','Tongue'),cavity:T('口腔','Cavity'),skin:T('肌','Skin'),line:T('口の線','Mouth line'),hair:T('髪','Hair'),ink:T('眉・睫毛','Brows and lashes'),white:T('白目・眼窩','Sclera and sockets'),iris:T('虹彩','Iris')};
const pathVisible=i=>trace[i?'Bottom':'Top']&&(!$('Region').value?show.Skin:['lips',i?'bottomLip':'topLip'].includes($('Region').value));
let gl,pr,vertex,index,edges,uM,uColor,uShade,uMax,uLine,uLight,uStroke,ink=true;
let surface,whiteMap,uMap,uPaint,uNose,uAxes;
const textureCache=new Map();
function releasePaint(){
  if(!gl)return;
  for(const texture of textureCache.values())gl.deleteTexture(texture);
  textureCache.clear();
  if(surface){gl.bindBuffer(gl.ARRAY_BUFFER,surface);gl.bufferData(gl.ARRAY_BUFFER,0,gl.STATIC_DRAW)}
}
function initGL(){
  if(pr)return;
  gl=canvas.getContext('webgl2',{antialias:true,alpha:true});
  if(!gl)throw Error(T('WebGL2が必要です','WebGL2 is required'));
  function make(type,src){
    const s=gl.createShader(type); gl.shaderSource(s,'#version 300 es\n'+src);gl.compileShader(s);
    if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));
    return s;
  }
  const prog=gl.createProgram();
  gl.attachShader(prog,make(gl.VERTEX_SHADER,`
    layout(location=0) in vec3 p; layout(location=1) in vec3 normal; layout(location=2) in float amount;
    layout(location=3) in vec2 uv; layout(location=4) in vec4 rgba; layout(location=5) in vec3 nose;
    out vec2 st; out vec4 paint; out vec3 tip;
    uniform mat4 cam; out vec3 N; out float delta;
    uniform vec2 stroke;
    void main(){
      st=uv;paint=rgba;tip=nose;gl_Position=cam*vec4(p,1.); N=normal; delta=amount;
      if(stroke.x>0.){
        vec2 v=(cam*vec4(normal,0.)).xy/stroke;
        gl_Position.xy+=stroke*v/max(length(v),.00001);
        gl_Position.z+=.005;
      }
    }`));
  gl.attachShader(prog,make(gl.FRAGMENT_SHADER,`
    precision highp float; in vec3 N; in float delta;
    uniform vec3 tint; uniform vec3 eye; uniform float peak; uniform int mode; uniform bool wire;
    in vec2 st; in vec4 paint; in vec3 tip;
    uniform sampler2D imageMap;
    uniform vec4 paintInfo;
    uniform float noseStrength;
    uniform mat3 headAxes;
    out vec4 color;
    void main(){
      vec4 texel=texture(imageMap,st);
      float alpha=paint.a*(paintInfo.z>.5?1.:texel.a);
      bool painted=paintInfo.x>.5;
      if(painted && (mode==3||mode==4) && alpha<paintInfo.y)discard;
      vec3 diffuse=pow(max(paint.rgb,vec3(0.)),vec3(1./2.2))*texel.rgb;
      if(mode==4){color=vec4((painted?diffuse:tint)*.32+vec3(.13,.06,.11),1.);return;}
      vec3 n=N/max(length(N),.00001);if(dot(n,eye)<0.) n=-n;
      float v=clamp(dot(n,normalize(vec3(-.35,.7,.55)+eye*.65)),0.,1.);
      float rim=1.-abs(dot(n,eye));
      vec3 base=mode==1?vec3(.89,.87,.84):tint;
      if(mode==2){
        float k=clamp(delta/max(.001,peak),0.,1.);
        base=mix(mix(vec3(.19,.29,.48),vec3(.06,.82,.8),smoothstep(.0,.53,k)),vec3(1.,.56,.17),smoothstep(.5,1.,k));
      }
      vec3 c=base*(.67+.36*v)-.09*rim*rim;
      if(mode==3){
        if(painted)base=diffuse;
        float band=smoothstep(.335,.365,v);
        vec3 shadow=base*vec3(.935,.839,.896)+vec3(.018,.01,.02);
        c=mix(shadow,base,band);
        c*=mix(vec3(.94,.89,.945),vec3(1.),smoothstep(.07,.105,v));
      }
      if(mode==3 && noseStrength>0.){
        vec3 view=normalize(transpose(headAxes)*eye);
        vec2 d=abs(vec2(tip.x-3.4*view.x,tip.z+1.15+3.6*view.y));
        d/=vec2(3.05-.28*abs(view.x),5.12+.6*abs(view.x));
        float shape=1.-smoothstep(.85,1.15,dot(pow(d,vec2(1.36)),vec2(1.)));
        float mask=shape*(1.-smoothstep(16.,22.,tip.y))*clamp((view.z-.21)*1.68,0.,1.);
        c*=mix(vec3(1.),vec3(.785,.533,.478),mask*noseStrength);
      }
      color=wire?vec4(.08,.18,.25,.52):vec4(c,mode==3&&paintInfo.w>.5?alpha:1.);
    }`));
  gl.linkProgram(prog);if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(prog));
  pr=prog;gl.useProgram(pr);
  uStroke=gl.getUniformLocation(pr,'stroke');
  [uM,uColor,uShade,uMax,uLine,uLight]=['cam','tint','mode','peak','wire','eye'].map(n=>gl.getUniformLocation(pr,n));
  vertex=gl.createBuffer();index=gl.createBuffer();edges=gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER,vertex);
  [3,3,1].forEach((k,i)=>{gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,k,gl.FLOAT,false,28,i*12)});
  [uMap,uPaint,uNose,uAxes]=['imageMap','paintInfo','noseStrength','headAxes'].map(k=>gl.getUniformLocation(pr,k));
  whiteMap=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,whiteMap);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([255,255,255,255]));
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
  gl.uniform1i(uMap,0);
  surface=gl.createBuffer();
  gl.enable(gl.DEPTH_TEST);gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
  gl.clearColor(0,0,0,0);
}
function snapshot(){
  const parts=viewer3D?.reviewMeshes?.()||[];
  if(!parts.length)throw Error(T('先に3DビューでGLBかVRMを開いてください','Open a GLB or VRM in the 3D view first'));
  const n=parts.reduce((a,b)=>a+b.points.length/3,0),count=parts.reduce((a,b)=>a+b.indices.length,0);
  if(n>2e6||count>12000000)throw Error(T('検査用の軽量版を読み込んでください','Use a lighter model'));
  const base=new Float32Array(n*3),indices=new Uint32Array(count),batches=[],min=[Infinity,Infinity,Infinity],max=min.map(v=>-v);
  const appearance=new Float32Array(n*9);
  let offset=0,first=0;
  for(const mesh of parts){
    const {points,wm,indices:ids,part,color}=mesh;
    for(let i=0;i<points.length;i+=3)for(let k=0;k<3;k++){
      const v=(wm[k]*points[i]+wm[4+k]*points[i+1]+wm[8+k]*points[i+2]+wm[12+k])*1000;
      base[offset*3+i+k]=v;min[k]=Math.min(min[k],v);max[k]=Math.max(max[k],v);
    }
    for(let j=0;j<ids.length;j++) indices[first+j]=offset+ids[j];
    const size=points.length/3,channels=mesh.colors?.length/size;
    for(let i=0;i<size;i++){
      const start=9*(i+offset);
      for(let k=0;k<2;k++)appearance[start+k]=mesh.uv?.[i*2+k]??0;
      for(let k=0;k<4;k++)appearance[start+2+k]=(mesh.factor?.[k]??1)*(k<channels?mesh.colors[i*channels+k]:1);
      if(mesh.nose)for(let k=0;k<3;k++)appearance[start+6+k]=mesh.nose[4*i+k];
    }
    batches.push([part,first,ids.length,color,{image:mesh.image,cut:mesh.cut,blend:mesh.blend,
      emission:mesh.emission,nose:mesh.nose?mesh.strength:0,axes:mesh.axes}]);offset+=points.length/3; first+=ids.length;
  }
  return {name:T('現在の3Dモデル · 表示中の姿勢','Snapshot of current pose'),n,base,indices,batches,appearance,
          center:max.map((v,i)=>(v+min[i])/2),span:Math.max(...max.map((v,i)=>v-min[i]))*1.16};
}
let offsetYaw=90,engine,data,mode,key,t,show,style,split,wire,play,spin,angle,pitch,zoom,pan,origin,phase,result,dirty,frame=0,last=0,request=0;
const parts={skin:[1,.845,.78],line:[.31,.105,.17],lip:[.96,.57,.58],cavity:[.39,.125,.2],upper:[1,.98,.87],lower:[.44,.9,1],tongue:[1,.37,.5],white:[.98,.98,1],iris:[.3,.47,.86],ink:[.17,.09,.17],hair:[.82,.79,.92]};
const labels={aa:'あ',ih:'い',ou:'う',ee:'え',oh:'お',happy:'笑顔',surprised:'驚き'};
parts.topLip=[.54,.18,.2];parts.bottomLip=[.76,.28,.43];
const toonParts={skin:[1,.916,.91],upper:[1,.98,.958],lower:[.98,.945,.93],cavity:[.36,.095,.16],tongue:[.89,.423,.49],topLip:[.35,.135,.18],bottomLip:[.71,.36,.39],ink:[.22,.113,.162],hair:[.93,.91,.96],iris:[.29,.39,.71]};
const flag=(k,yes)=>$(k).setAttribute('aria-pressed',String(!!yes));
function status(msg,bad=false){$('Status').textContent=msg;$('Status').classList.toggle('bad',bad)}
function stop(){play=spin=false;cancelAnimationFrame(frame);frame=0;last=0}
function resetView(){offsetYaw=90;angle=0;pitch=0;spin=false;pan=[0,0];zoom=1;origin=Array.from(data.center)}
function check(){
  if(!data?.tests?.length)return;
  const v=engine.verify();dirty=true;
  status((v.ok?T('照合一致','Matched'):T('要確認','Review'))+'  ·  '+v.count+T('回  /  最大差 ',' poses  /  max ')+v.max.toFixed(6)+' mm',!v.ok);
  draw();
}
function load(d){
  initGL();const runner=reviewEngine(binary,d);
  runner.evaluate(0,'mixed',1);
  stop();releasePaint();data=d;engine=runner;
  if(d.appearance){
    gl.bindBuffer(gl.ARRAY_BUFFER,surface);gl.bufferData(gl.ARRAY_BUFFER,d.appearance,gl.STATIC_DRAW);
    [2,4,3].forEach((size,k)=>{gl.enableVertexAttribArray(k+3);gl.vertexAttribPointer(k+3,size,gl.FLOAT,false,36,[0,8,24][k])});
    for(const [image,bmp] of d.bitmaps){
      const tex=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,tex);textureCache.set(image,tex);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,bmp);
      gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
    }
    d.appearance=null;
  }else for(let k=3;k<=5;k++)gl.disableVertexAttribArray(k);
  t=1;mode='mixed';key=0;wire=false;split=!!data.ids&&canvas.clientWidth>680;style=3;ink=true;
  show={Skin:true,Hair:!data.ids,Teeth:true,Tongue:true};
  resetView();dirty=true;result=null;
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,index);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,data.indices,gl.STATIC_DRAW);
  gl.bindBuffer(gl.ARRAY_BUFFER,vertex);gl.bufferData(gl.ARRAY_BUFFER,data.n*28,gl.DYNAMIC_DRAW);
  const ed=new Uint32Array(data.indices.length*2);
  for(let i=0;i<data.indices.length;i+=3){
    const a=data.indices[i],b=data.indices[i+1],c=data.indices[i+2];
    ed[2*i]=a;ed[2*i+1]=b;ed[2*i+2]=b;ed[2*i+3]=c;ed[2*i+4]=c;ed[2*i+5]=a;
  }
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,edges);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,ed,gl.STATIC_DRAW);
  $('Name').textContent=d.name;
  $('PathTools').hidden=!d.paths?.length;
  $('Segments').hidden=false;
  const menu=$('Region');
  menu.replaceChildren(new Option(T('すべての部位','All parts'),''));
  if(d.paths?.length)menu.add(new Option(T('上下の唇の縁','Both lip rims'),'lips'));
  for(const role of new Set(d.batches.map(b=>b[0])))menu.add(new Option(d.ids?regionNames[role]||role:role,role));
  trace.Top=trace.Bottom=trace.Bend=true;
  dlg.querySelector('.crPanel').scrollTop=0;
  for(const id of ['Rig','Pose','Check','Heat','Layers'])$(id).hidden=!d.ids;
  $('Keys').replaceChildren();
  for(const [i,name] of (d.poses||[]).entries()){
    const b=document.createElement('button');b.textContent=EN?name:labels[name]||name;
    b.onclick=()=>{key=i;dirty=true;draw()};$('Keys').appendChild(b);
  }
  $('Source').textContent=d.source?d.source+' · '+d.sha256.slice(0,10):T('表示時点の形状を固定。元の画面でポーズを変えたら再取得してください。','Frozen geometry. Capture again after changing the pose.');
  $('Help').textContent=T('ドラッグで回転  ·  Shift＋ドラッグで移動  ·  ホイールで拡大','Drag to orbit   ·   Shift + drag to pan   ·   Wheel to zoom');
  flag('Mouth',d.ids);flag('Snapshot',!d.ids);
  status(T('形状検査用の簡易表示','Geometry preview'));
  if(d.tests?.length)check();else draw();
}
function metrics(items,out=$('Metrics')){
  out.replaceChildren();
  for(const [k,v] of items){
    const label=document.createElement('span'),value=document.createElement('b');
    label.textContent=k;value.textContent=v;out.append(label,value);
  }
}
function draw(){
  if(!engine||!dlg.open)return;
  const ratio=Math.min(window.devicePixelRatio||1,2),w=Math.max(2,Math.round(canvas.clientWidth*ratio)),h=Math.max(2,Math.round(canvas.clientHeight*ratio));
  if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
  if(ctx.canvas.width!==w||ctx.canvas.height!==h){ctx.canvas.width=w;ctx.canvas.height=h}
  ctx.clearRect(0,0,w,h);
  gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  if(dirty || (data.chinPitch && result?.pitch!==pitch)){
    result=engine.evaluate(key,mode,t,pitch);result.pitch=pitch;
    gl.bindBuffer(gl.ARRAY_BUFFER,vertex);gl.bufferSubData(gl.ARRAY_BUFFER,0,result.vertices);
    const v=result.values,mm=i=>v[i].toFixed(2)+' mm';
    const bend=i=>(Math.acos(Math.max(-1,Math.min(1,v[i])))*180/Math.PI).toFixed(1)+'°';
    if(data.paths?.length)metrics([[T('口角間の直線','Chord'),mm(3)],[T('上唇の長さ','Upper length'),mm(8)],[T('下唇の長さ','Lower length'),mm(12)],[T('左右差 上 / 下','Asymmetry U / L'),v[9].toFixed(2)+' / '+mm(13)],[T('最大折れ角 上 / 下','Peak turn U / L'),bend(10)+' / '+bend(14)]],$('Readout'));
    metrics(data.ids?[[T('顎角度','Jaw'),result.degrees.toFixed(2)+'°'],[T('開口の増分','Opening Δ'),mm(2)],[T('口幅','Width'),mm(3)],[T('顎先の移動','Chin'),mm(4)],[T('上歯の移動','Upper teeth'),mm(5)],[T('下歯の移動','Lower teeth'),mm(6)],[T('下歯追従誤差','Tracking error'),v[7].toFixed(5)+' mm']]:
      [[T('頂点','Vertices'),data.n.toLocaleString()],[T('三角形','Triangles'),(data.indices.length/3).toLocaleString()],[T('描画単位','Primitives'),data.batches.length]]);
    $('Value').textContent=Math.round(t*100)+'%';$('Amount').value=Math.round(t*100);
    dirty=false;
  }
  $('Legend').textContent=style===3?(data.ids?T('口と顎の検査用配色。','Jaw inspection palette.'):T('モデルの色・テクスチャと検査用のセル影。','Model colors and textures with inspection toon shading.')):style===2?T('変位量  青 0 → 橙 ','Displacement  0 → ')+result.values[0].toFixed(2)+' mm':
      data.ids?T('検査用配色。上歯は白、下歯は水色、舌は赤。','Parts mode uses white upper teeth, cyan lower teeth and red tongue.'):T('形状確認用の簡易配色。テクスチャなし。','Inspection colors without textures.');
  $('Explain').textContent=mode==='mixed'?T('顎の回転と口形補正を同時に適用。','Jaw rotation and shape correction.'):mode==='shape'?T('顎を固定して口形の差分を表示。','Jaw fixed. Shape delta only.'):T('口形補正を切り、顎骨で開閉。','Hinge motion without shape correction.');
  for(const id of ['Bone','Shape','Mixed'])flag(id,mode===id.toLowerCase());
  for(const [i,id] of ['Color','Clay','Heat','Toon'].entries())flag(id,style===i);
  flag('Ink',style===3&&ink);
  for(const id in show)flag(id,show[id]);
  for(const id in trace)flag(id,trace[id]);
  const region=$('Region').value;
  $('Layers').hidden=!data.ids||!!region;
  for(const [i,b] of Array.from($('Keys').children).entries())b.setAttribute('aria-pressed',String(key===i));
  flag('Wire',wire);flag('Orbit',spin);flag('Split',split);flag('Play',play);
  $('Play').textContent=play?T('停止','Pause'):T('▶ 往復','▶ Loop');
  $('Divider').hidden=$('Label2').hidden=!split;
  gl.uniform1i(uShade,style);gl.uniform1f(uMax,result.values[0]);
  const first=split?Math.floor(w/2):w;
  function paint(x,width,yaw,el){
    const r=yaw*Math.PI/180,p=pitch*Math.PI/180;
    const center=origin.map((v,i)=>v+[Math.cos(r)*pan[0],pan[1],-Math.sin(r)*pan[0]][i]);
    const aspect=width/h,span=data.span/zoom/Math.min(1,aspect);
    gl.viewport(x,0,width,h);
    gl.uniform3f(uLight,Math.sin(r)*Math.cos(p),Math.sin(p),Math.cos(r)*Math.cos(p));
    const M=engine.camera(yaw,pitch,center,span,aspect,data.span*10);
    gl.uniformMatrix4fv(uM,false,M);
    el.textContent=Math.round(yaw)+'°   /   '+Math.round(pitch)+'°   ·   '+zoom.toFixed(1)+'×';
    gl.enable(gl.SCISSOR_TEST);gl.scissor(x,0,width,h);
    for(let pass=style===3&&ink?-1:0;pass<=(wire?1:0);pass++){
      const l=pass===1;
      gl.uniform1i(uLine,+l);gl.uniform1i(uShade,pass<0?4:style);
      gl.uniform2f(uStroke,pass<0?3.6*ratio/width:0,pass<0?3.6*ratio/h:0);
      if(wire&&!l){gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1,1)}else gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,l?edges:index);
      for(const batch of data.batches){
        const [role,i,n,rgb]=batch;
        const info=data.ids?null:batch[4];
        if(region?(region==='lips'?!['topLip','bottomLip'].includes(role):region!==role):
           !show.Skin&&['skin','line','lip','topLip','bottomLip','cavity','iris','white','ink'].includes(role)||
           !show.Teeth&&(role==='upper'||role==='lower')||!show.Hair&&role==='hair'||!show.Tongue&&role==='tongue')continue;
        gl.uniform3fv(uColor,style===3&&toonParts[role] instanceof Array?toonParts[role]:parts[role] instanceof Array?parts[role]:rgb||[.8,.78,.77]);
        if(info?.blend && pass<0)continue;
        gl.bindTexture(gl.TEXTURE_2D,textureCache.get(info?.image)||whiteMap);
        gl.uniform4f(uPaint,info?1:0,info?.cut??-1,info?.emission?1:0,info?.blend?1:0);
        gl.uniform1f(uNose,info?.nose||0);
        if(info?.nose)gl.uniformMatrix3fv(uAxes,false,info.axes);
        gl.depthMask(!(info?.blend&&style===3&&!l));
        gl.drawElements(l?gl.LINES:gl.TRIANGLES,l?2*n:n,gl.UNSIGNED_INT,(l?8:4)*i);
      }
    }
    gl.depthMask(true);gl.disable(gl.SCISSOR_TEST);
    ctx.save();ctx.beginPath();ctx.rect(x,0,width,h);ctx.clip();
    (data.paths||[]).forEach((path,k)=>{
      if(!pathVisible(k))return;
      const screen=path.map(j=>{
        const p=result.vertices,i=7*j;
        const axis=r=>M[r]*p[i]+M[r+4]*p[i+1]+M[r+8]*p[i+2]+M[r+12];
        return [x+(1+axis(0))*width/2,(1-axis(1))*h/2];
      });
      ctx.beginPath();ctx.lineJoin='round';screen.forEach(p=>ctx.lineTo(...p));
      ctx.strokeStyle='#17213a';ctx.lineWidth=3.8*ratio;ctx.stroke();
      ctx.strokeStyle=k?'#60ddff':'#ffb347';ctx.lineWidth=2.1*ratio;ctx.stroke();
      if(trace.Bend){
        ctx.beginPath();ctx.arc(...screen[result.values[11+k*4]],4*ratio,0,2*Math.PI);
        ctx.fillStyle='#fff';ctx.fill();ctx.strokeStyle='#17213a';ctx.lineWidth=1.5*ratio;ctx.stroke();
      }
    });
    ctx.restore();
  }
  paint(0,first,angle,$('Label'));
  if(split)paint(first,w-first,angle+offsetYaw,$('Label2'));
}
function tick(time){
  frame=0;if(!dlg.open||!data)return;
  const dt=last?Math.min(.1,(time-last)/1000):0;last=time;
  if(play){phase+=dt*2.6;t=(1-Math.cos(phase))/2;dirty=true}
  if(spin)angle=90*Math.sin((spin+=dt*.67));
  draw();if(play||spin)frame=requestAnimationFrame(tick);
}
function animate(){if(!frame){last=0;frame=requestAnimationFrame(tick)}}
function setAmount(v){play=false;t=v;dirty=true;draw()}
function aim(a,p=0){spin=false;offsetYaw=a>0?-90:90;angle=a;pitch=p;pan=[0,0];draw()}
function command(id,action){$(id).onclick=()=>{if(engine)action()}}
$('Region').onchange=()=>draw();
for(const id in trace)command(id,()=>{trace[id]=!trace[id];draw()});
for(const id of ['Bone','Shape','Mixed'])command(id,()=>{mode=id.toLowerCase();dirty=true;draw()});
for(const id of ['Skin','Hair','Teeth','Tongue'])command(id,()=>{show[id]=!show[id];draw()});
for(const [i,id] of ['Color','Clay','Heat','Toon'].entries())command(id,()=>{style=i;draw()});
command('Ink',()=>{ink=style!==3||!ink;style=3;draw()});
command('Wire',()=>{wire=!wire;draw()});
command('Split',()=>{split=!split;draw()});
command('Play',()=>{play=!play;phase=Math.acos(1-2*t);animate()});
command('Orbit',()=>{spin=spin?false:Math.asin(Math.max(-1,Math.min(1,angle/90)))||1e-8;animate()});
command('Reset',()=>{resetView();draw()});
command('Check',check);
command('Front',()=>aim(0));command('Obl',()=>aim(45));command('Side',()=>aim(90));command('High',()=>aim(0,35));command('Low',()=>aim(0,-35));
command('Flip',()=>aim(angle?-angle:-45));
for(const [i,id] of ['Zero','Half','Full'].entries())command(id,()=>setAmount(i*.5));
$('Amount').oninput=e=>{if(engine)setAmount(+e.target.value*.01)};
let drag;
canvas.onpointerdown=e=>{if(!engine)return;spin=false;canvas.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,e.shiftKey||e.button===2]};
canvas.oncontextmenu=e=>e.preventDefault();
canvas.onlostpointercapture=()=>drag=null;
canvas.onpointermove=e=>{
  if(!drag)return;
  const dx=e.clientX-drag[0],dy=e.clientY-drag[1];
  if(drag[2]){
    const scale=data.span/zoom/Math.min(canvas.clientWidth/(split?2:1),canvas.clientHeight);
    pan[0]-=dx*scale;pan[1]+=dy*scale;
  }else{angle=(angle-dx*.46+540)%360-180;pitch=Math.max(-85,Math.min(85,pitch+dy*.42))}
  drag[0]=e.clientX;drag[1]=e.clientY;draw();
};
canvas.onwheel=e=>{if(engine){e.preventDefault();zoom=Math.min(12,Math.max(.18,zoom*Math.exp(-e.deltaY*.001)));draw()}};
canvas.ondblclick=()=>{if(engine){resetView();draw()}};
new ResizeObserver(()=>{if(dlg.open)draw()}).observe(canvas);
async function select(kind,file){
  const decoded=new Map();
  const id=++request;endMovie();stop();status(T('読み込み中…','Loading…'));
  try{
    let d;
    if(kind==='snapshot'){
      d=snapshot();d.bitmaps=decoded;
      for(const image of new Set(d.batches.map(b=>b[4].image).filter(Boolean))){
        if(id!==request || !dlg.open)return;
        decoded.set(image,await image());
      }
      d.batches.sort((a,b)=>Number(!!a[4].blend)-Number(!!b[4].blend));
    }
    else{
      let buf;
      if(file)buf=await file.arrayBuffer();
      else{
        if(!BRIDGE)throw Error(T('検査用 .jaw を選択してください','Choose a .jaw file'));
        const response=await fetch('/api/mouth-review',{headers:{'X-Bridge-Token':BRIDGE.token},cache:'no-store'});
        if(!response.ok)throw Error(T('口の検査データがありません。検査用 .jaw を開いてください。','No mouth data. Open a .jaw file.'));
        buf=await response.arrayBuffer();
      }
      d=jawData(buf);
      if(!file&&globalThis.crypto?.subtle)d.cacheSHA=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',buf)),v=>v.toString(16).padStart(2,'0')).join('');
    }
    if(id===request&&dlg.open){load(d);watch.hidden=!d.cacheSHA}
  }catch(e){
    if(id!==request)return;
    status(e.message,true);
    if(!engine)$('Help').textContent=T('表示するモデルを上のボタンで選択してください','Choose a model above.');
  }finally{
    for(const bmp of decoded.values())bmp.close?.();
    decoded.clear();
  }
}
$('Load').onclick=()=>$('File').click();
$('File').onchange=e=>{const f=e.target.files[0];if(f)select('mouth',f);e.target.value=''};
$('Mouth').onclick=()=>select('mouth');
$('Snapshot').onclick=()=>select('snapshot');
$('Close').onclick=()=>dlg.close();
dlg.onclose=()=>{viewer3D?.resize?.();++request;endMovie();watch.hidden=true;stop();releasePaint();engine=data=result=null;drag=null;if(gl)gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)};
run.onclick=()=>{
  dlg.showModal();
  $('Name').textContent='';$('Metrics').replaceChildren();$('Source').textContent='';
  $('Label').textContent='';$('Divider').hidden=$('Label2').hidden=true;
  ctx.clearRect(0,0,ctx.canvas.width,ctx.canvas.height);
  for(const id of ['Rig','Pose','Check','Heat','Layers','PathTools','Segments'])$(id).hidden=true;
  select(state.activeStep===8&&state.step8Sub==='8-1B'?'mouth':'snapshot');
};
