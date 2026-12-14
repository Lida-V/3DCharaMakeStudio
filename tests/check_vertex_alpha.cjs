// node tests/check_vertex_alpha.cjs [chromium-executable] (requires Playwright)
// Render small GLBs through the viewer, with the Studio bridge disconnected.
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const fixture = `
(async () => {
  if (!viewer3D) throw Error('WebGL2 unavailable');
  const results = [];
  for (const [type, mode, alpha, expected, reverse] of [
    ['none', 'BLEND', .5, 128], ['VEC3', 'BLEND', .5, 128],
    ['VEC4', 'BLEND', .5, 32], ['VEC4', 'OPAQUE', .5, 255],
    ['VEC4', 'MASK', 1, 0], ['VEC3', 'MASK', 1, 255],
    ['VEC4', 'MASK', 1, 0, true], ['VEC3', 'MASK', 1, 255, true]
  ]) {
    const data = new Uint8Array(60);
    new Float32Array(data.buffer, 0, 9).set([-1,-1,0, 1,-1,0, 0,1,0]);
    const colors = new Uint16Array(data.buffer, 36);
    colors.fill(65535);
    for (let i=3; i<12; i+=4) colors[i]=16384;
    if (reverse) new Float32Array(data.buffer, 0, 9).set([-1,-1,0, 0,1,0, 1,-1,0]);
    const attrs = {POSITION:0};
    const doc = {asset:{version:"2.0"},scene:0,scenes:[{nodes:[0]}],
      nodes:[{mesh:0,name:"Hair"}],meshes:[{primitives:[{attributes:attrs,material:0}]}],
      materials:[{alphaMode:mode,alphaCutoff:.5,pbrMetallicRoughness:{baseColorFactor:[1,1,1,alpha]}}],
      buffers:[{byteLength:60}],bufferViews:[{buffer:0,byteLength:36},{buffer:0,byteOffset:36,byteLength:24}],
      accessors:[{bufferView:0,componentType:5126,type:"VEC3",count:3,min:[-1,-1,0],max:[1,1,0]}]};
    if(type!=='none'){
      attrs.COLOR_0=1;
      doc.accessors.push({bufferView:1,componentType:5123,normalized:true,type,count:3});
    }
    const json = new TextEncoder().encode(JSON.stringify(doc));
    const size = (json.length+3)&~3;
    const buf = new Uint8Array(28+size+data.length);
    new Uint32Array(buf.buffer,0,5).set([0x46546c67,2,buf.length,size,0x4e4f534a]);
    buf.fill(32,20,20+size);buf.set(json,20);
    new Uint32Array(buf.buffer,20+size,2).set([data.length,0x004e4942]);
    buf.set(data,28+size);
    await viewer3D.loadBuffer(buf.buffer,"fixture",true);
    const actual = window.sampleAlpha();
    results.push([type,mode,reverse||false,actual]);
    if(Math.abs(actual-expected)>1) throw Error(JSON.stringify(results)+" expected "+expected);
  }
  document.body.textContent='ALPHA_TEST_OK';
})().catch(e=>document.body.textContent='ALPHA_TEST_FAIL '+e);
`;
const hook = `
  window.sampleAlpha = () => {
    mode=1;showFloor=false;dirty=true;
    Object.assign(cam,{yaw:0,pitch:0,tx:0,ty:0,tz:0,dist:2});
    render(0);
    const rgba=new Uint8Array(4);
    gl.readPixels(32,32,1,1,gl.RGBA,gl.UNSIGNED_BYTE,rgba);
    if(gl.getError()!==gl.NO_ERROR) throw Error("WebGL render failed");
    return rgba[3];
  };
`;
async function main() {
  const html = fs.readFileSync(path.resolve(__dirname, '..', '3DCharaMakeStudio.html'), 'utf8')
    .replace('  return { loadBuffer,',hook+'  return { loadBuffer,')
    .replace('Math.floor(wrap.clientWidth * dpr)','64')
    .replace('Math.floor(wrap.clientHeight * dpr)','64')
    .replace('    requestAnimationFrame(render);','');
  const browser = await chromium.launch({executablePath:process.argv[2],args:['--enable-unsafe-swiftshader']});
  try {
    const warm = await browser.newPage();
    await warm.evaluate(()=>document.createElement('canvas').getContext('webgl2').finish());
    const p = await browser.newPage();
    p.on('pageerror',e=>console.error(e.message));
    await p.route('**/*',r=>r.request().url()==='http://viewer.invalid/' ?
      r.fulfill({contentType:'text/html',body:html}) : r.abort());
    await p.goto('http://viewer.invalid/');
    await p.evaluate(fixture);
    const result = await p.evaluate(()=>document.body.textContent);
    if(result!=='ALPHA_TEST_OK') throw Error(result.slice(-500));
    console.log(result);
  } finally {
    await browser.close();
  }
}
main().catch(e=>{ console.error(e); process.exitCode=1; });
