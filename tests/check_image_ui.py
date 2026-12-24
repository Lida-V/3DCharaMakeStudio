"""Run with python tests/check_image_ui.py PATH_TO_CHROME_OR_HEADLESS_SHELL.

Uses a fresh local profile. The API stub captures request bodies without submitting jobs.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

root=Path(__file__).resolve().parents[1]
source=(root/'3DCharaMakeStudio.html').read_text(encoding='utf8')
if '--mac' in sys.argv:
    assert '<head>' in source
    source=source.replace('<head>', '''<head><script>
Object.defineProperty(navigator, 'platform', {value:'MacIntel'});
Object.defineProperty(navigator, 'userAgentData', {value:undefined});
window.testMacLauncher=true;
</script>''',1)
source=source.replace('function bindToon(role,cfg,sin,cos) {',
                      'window.testNose = noseRestData; window.testSurface = toonSurface; function bindToon(role,cfg,sin,cos) {')
source=source.replace('  return { reviewMeshes, loadBuffer,',r'''
  window.checkClipCamera=()=>{
    const old=sceneData.review.eyeClip;
    try {
      sceneData.review.eyeClip={duration:1,tracks:[]};
      faceUI("Play").click();
      const start=faceStart;
      faceUI("Mirror").click();
      if(start===null || faceStart!==start) return false;
      faceUI("Seek").value="45";
      faceUI("Seek").dispatchEvent(new Event("input"));
      const t=faceTime;
      faceUI("Review").querySelector('[data-portrait="60"]').click();
      faceUI("Elevation").dispatchEvent(new Event("change"));
      return t>0 && faceTime===t && faceStart===null && !faceUI("Seek").hidden;
    } finally {stopStudy();sceneData.review.eyeClip=old;}
  };
  window.cameraDelta=()=>{
    Object.assign(cam,{yaw:Math.PI/4,pitch:0,tx:0,ty:0,tz:0,dist:2});
    updateDeformation();
    const mesh=meshes[0];
    return mesh.workPos[0]-mesh.basePos[0];
  };
  window.testPaint=previewPigment;
  window.samplePigment = (kind) => {
    mode=kind;showFloor=false;dirty=true;
    Object.assign(cam,{yaw:0,pitch:0,tx:0,ty:0,tz:0,dist:2});
    render(0);
    const rgba=new Uint8Array(4);
    gl.readPixels(gl.drawingBufferWidth>>1,gl.drawingBufferHeight>>1,1,1,gl.RGBA,gl.UNSIGNED_BYTE,rgba);
    if(gl.getError()!==gl.NO_ERROR) throw Error("Pigment WebGL render failed");
    return Array.from(rgba);
  };
  return { reviewMeshes, loadBuffer,''')
test=r"""
(async()=>{
 const el=id=>document.getElementById(id);
 function check(cond,msg){if(!cond)throw Error(msg)}
 const rigStep=STEPS.find(s=>s.id===5);
 check(rigStep.tools.includes("lida_rig_motion.py") && rigStep.refs.includes("rig-motion.md")
       && L(rigStep,"checks").length===9 && L(rigStep,"rule").includes("rig-motion-review"),"Step 5 motion audit");
 if(window.testMacLauncher){
   check(BRIDGE_LAUNCHER==='start-bridge.command','Mac launcher');
   el("pickFolderBtn").click();
   await Promise.resolve();
   check(el("toast").textContent.includes("start-bridge.command"),"Mac folder hint");
   check(!document.body.innerText.includes('start-bridge.cmd'),"Windows launcher on Mac");
 }
 if(window.testSurface){
   const mode=document.querySelector('[data-vmode="1"]');
   check(mode.classList.contains("on") && mode.textContent===(LANG==="en"?"Standard Toon":"標準トゥーン"),"standard mode");
   check(defaultToon().preset==="auto" && el("vpElysePanel").querySelector("[data-atpreset=auto]").classList.contains("on"),"standard preset");
   check(mergeState({elyseToon:{preset:"skin",outlineScale:1.4}}).elyseToon.outlineScale===1.4,"old slider");
   el("faceNoInk").checked=true;el("faceWidth").checked=false;el("faceNose").value=0;
   check(defaultToon().noseShadow===.79 && mergeState({elyseToon:{noseShadow:0}}).elyseToon.noseShadow===0,"shadow default and override");
   const pts=[], identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1];
   for(let i=-5;i<=5;i++)for(let j=-5;j<=5;j++)pts.push(i,j,i===0&&j===0?2:0);
   const rest=window.testNose(pts,identity,"Face");
   check(rest && rest[240]===0 && rest[241]===0 && rest[242]===0,"nose origin");
   check(!window.testNose(pts,identity,"Hair"),"hair exclusion");
   el("atResetBtn").click();
   check(Number(el("atNoseShadow").value)===.79,"reset nose shadow");
   check(!el("faceNoInk").checked && el("faceWidth").checked && el("faceNose").value==="100","reset line settings");
   for(const name of ["水晶体.L","EyeLens_R","Lens.L","Cornea.R","L2 | Glass"]){
     const s=window.testSurface(name,"","",false);
     check(s.lens && s.role==="Clear" && !s.shell,"lens surface "+name);
   }
   check(!window.testSurface("Sclera.L","","",false).lens,"opaque eye");
   check(!window.testSurface("L4 | Glint","","",false).lens,"highlight");
 }else if(location.hash==="#webgl")throw Error("WebGL2 unavailable");
 function set(id,value,type="input"){let t=el(id);t.value=value;t.dispatchEvent(new Event(type,{bubbles:true}))}
 state=defaultState();
 const base={part:"顔・頭",role:"目標・了承形",path:"/approved.png",label:"design"};
 state.refs=[base,{...base,part:"口・口内",path:"/teeth.png"},{...base,part:"目・睫毛",path:"/lids.png"},
  {...base,role:"旧版・不採用",path:"/old.png"},{...base,role:"候補",path:"/pending.png"}];
 goStep(8,"8-1A");
 const nav=el("stepList"), panel=el("refPanel");
 check(nav.children.length===10 && nav.querySelectorAll(".stepFamily .subStepPill").length===8,"group navigation");
 check(!panel.open && !el("libList").children.length,"folded");
 panel.open=true;panel.ontoggle();
 check(el("libList").querySelectorAll(".libItem").length===2,"eyes only");
 check(refRequest().map(r=>r.path).join(",")==="/approved.png,/lids.png","eye metadata");
 nav.querySelector('[data-sub="8-1B"]').click();
 check(panel.open && refStage()==="8-1B" && refRequest().length===2 && buildRequestText().includes("/teeth.png") && !/\/(old|pending|lids)\.png/.test(buildRequestText()),"mouth scope");
 nav.querySelector('[data-sub="4-4"]').click();
 check(refStage()==="4-4" && refRequest().length===1,"toon");
 goStep(6);
 check(!refRequest().length && !buildRequestText().includes("/approved.png"),"no fallback");
 el("refFilter").value="pending";el("refFilter").onchange();
 const choices=el("libList").querySelector(".roleSel");
 choices.value="検査用";choices.onchange();
 check(!refRequest().length,"other part excluded");
 el("refFilter").value="enabled";el("refFilter").onchange();
 el("libList").querySelector('.refScopes input[value="6"]').click();
 check(refRequest().length===1 && refRequest()[0].path==="/approved.png","custom scope");
 panel.open=false;panel.ontoggle();
 check(localStorage.getItem(STORE_KEY+".refOpen")==="0" && !el("libList").children.length,"fold preference");
 check(mergeState({refs:[{...base,auto:true}]}).refs[0].role==="候補","legacy");
 check(mergeState({refPolicy:1,refs:[{...base,auto:true}]}).refs[0].role==="目標・了承形","approved");
 state=defaultState();goStep(1);

 const m="外部MCPサービス（Higgsfield等）";
 lastConnData={is_codex:true};
 state=defaultState();goStep(1);
 check(!el("stylePick").hidden && el("editStyle").hidden && el("imageFields").hidden,"setup choices");
 check(getActiveDesignConfig(1).model==="Midjourney（Tripo InfHeartOS）","concept default");
 el("editImage").click();check(!el("imageFields").hidden,"open image");
 set("designModelSel",m,"change");check(el("designModelRow").classList.contains("reviewRow"),"missing service");
 const imageInput=el("mcpServiceInput");
 check(imageInput.labels[0].textContent.includes(LANG==="en"?"Image MCP service name":"画像用MCPサービス名"),"image service label");
 goStep(2);goStep(1);
 check(imageInput.offsetWidth>100 && buildRequestText().includes("画像用MCPサービスが未指定"),"image service required");
 set("mcpServiceInput","T");check(imageInput.offsetWidth>100,"image stays open while typing");
 el("inheritImage").click();check(getActiveDesignConfig(1).model===DESIGN_DEFAULT,"restore default");
 goStep(3);
 check(el("stylePick").hidden && !el("styleReadout").hidden && el("imageFields").hidden,"compact");
 el("editStyle").click();check(!el("stylePick").hidden,"edit style");
 set("expressionStyleSel","cel","change");check(el("stylePick").hidden && state.convexEye,"collapse");
 check(getActiveDesignConfig(3).model==="Gemini API（Nanobanana3）","three views default");
 state=mergeState(JSON.parse(JSON.stringify(state)));goStep(8,"8-1");
 check(getActiveDesignConfig(8).model===PRODUCTION_DEFAULT && !el("fldExpr").hidden && !el("step8OptBar").hidden,"saved production");
 check(el("winkStyleSel").value==="smile" && buildRequestText().includes("にっこり弧"),"wink default");
 set("winkStyleSel","gentle","change");state=mergeState(JSON.parse(JSON.stringify(state)));
 check(state.winkStyle==="gentle" && mergeState({winkStyle:"invalid"}).winkStyle==="smile","wink compatible");
 check(mergeState({designModel:"Codex（画像生成）",userPickedDesignModel:false}).designModel===DESIGN_DEFAULT,"old automatic provider");
 check(!mergeState({mouthTopology:false,modelOverrides:{}}).mouthTopology,"old standalone off");
 check(mergeState({expressionStyle:"auto"}).mouthTopology,"missing value uses recommended default");
 state=defaultState();goStep(2);
 check(el("chkMouthTopology").checked && !el("mouthTopologyHint").hidden && buildRequestText().includes("口周りの頂点補正 ON"),"plan default");
 el("chkMouthTopology").click();
 state=mergeState(JSON.parse(JSON.stringify(state)));goStep(4,"4-2");
 check(!el("chkMouthTopology").checked && !buildRequestText().includes("mouth-topology.md"),"manual off inherited");
 set("expressionStyleSel","preserve","change");set("expressionStyleSel","doll","change");
 check(!state.mouthTopology,"manual off stays off");
 el("resetModelPrefs").click();goStep(2);
 check(state.mouthTopology && el("mouthChoice").contains(el("chkMouthTopology")),"restore recommendation");
 const groups=[...el("designModelSel").querySelectorAll("optgroup")];
 check(groups.map(g=>g.label).join("|")===(LANG==="en"?"Tripo InfHeartOS|Agents and external MCP|API integrations":"Tripo InfHeartOS|エージェント・外部MCP|API連携"),"image groups");
 check(groups.map(g=>g.children.length).join()==="4,3,2" && el("designModelSel").options.length===9,"image choices");
 for(const opt of el("designModelSel").options){
   state=defaultState();goStep(1);
   set("designModelSel",opt.value,"change");
   check(el("gpt26KeyWrap").hidden===(opt.value!=="GPT-Image 2.6（APIキー）"),"API key visibility");
   check(el("extMcpWrap").hidden===(opt.value!==m),"MCP visibility");
   check(el("designParamsWrap").hidden===(opt.value!=="Midjourney（Tripo InfHeartOS）"),"MJ visibility");
   state=mergeState(JSON.parse(JSON.stringify(state)));goStep(3);
   check(el("designModelSel").value===opt.value && getActiveDesignConfig(3).model===opt.value,"saved provider "+opt.value);
 }
 check(document.querySelector(".recommendedAgent").textContent.includes("Astra6.3 High"),"agent");
 state=defaultState();goStep(1);
 check(!el("expressionStyleBar").hidden && !state.exprSheetMaps,"new style panel");
 set("qualitySel","高品質（アップ耐性・手指・眼球重視）","change");
 check(state.exprSheet3dMulti && state.exprSheetMaps,"high detail");
 for(const style of ["cel","anime3d","doll","semi_real"]){
   set("expressionStyleSel",style,"change");
   check(state.grayscaleClayThreeview && state.convexEye && state.exprSheetMaps && state.exprSheet3dMulti,"recommended "+style);
   check(state.irisShape.startsWith(style==="doll"?"くぼみ":style==="semi_real"?"ふくらみ":"平ら"),"iris "+style);
 }
 set("motionSel","静止画・展示用","change");
 check(!state.exprSheet3dMulti && !state.exprSheetMaps,"neutral");
 set("motionSel","配信・アバター標準","change");
 set("qualitySel","軽量優先（モバイル・Quest向け）","change");
 check(!state.exprSheetMaps && state.exprSheet3dMulti,"light");
 set("qualitySel","実用標準（全身＋表情＋破綻なし）","change");
 goStep(3);el("chkGrayscaleClayThreeview").click();
 goStep(4,"4-2");el("chkConvexEye").click();set("irisShapeSel","事前比較して選ぶ","change");
 goStep(8,"8-1");set("designModelSel","Codex（画像生成）","change");
 check(el("exprSheetMapsChk").checked && buildRequestText().includes("カメラ空間法線"),"local review");
 let captured;
 BRIDGE={};api=async(path,payload)=>{if(path==="/api/request")captured=payload;return {}};pollState=()=>{};
 await el("sendBtn").onclick();BRIDGE=null;
 check(captured.plan.localSurfaceReview && !captured.plan.exprSheetMaps,"no provider maps");
 set("designModelSel",m,"change");
 check(state.exprSheetMaps && buildRequestText().includes("ノーマル／デプス"),"provider restored");
 el("exprSheetMapsChk").click();
 state=mergeState(JSON.parse(JSON.stringify(state)));goStep(2);set("expressionStyleSel","doll","change");
 check(!state.grayscaleClayThreeview && !state.convexEye && !state.exprSheetMaps && state.irisShape.startsWith("事前"),"manual retained");
 el("resetModelPrefs").click();
 check(state.grayscaleClayThreeview && state.convexEye && state.exprSheetMaps && state.irisShape.startsWith("くぼみ"),"restore");
 set("expressionStyleSel","preserve","change");goStep(4,"4-2");
 check(!state.convexEye && el("chkConvexEye").disabled,"geometry protection");
 check(!mergeState({expressionStyle:"cel",grayscaleClayThreeview:false}).grayscaleClayThreeview,"legacy clay");

 state=defaultState();goStep(1);
 set("designModelSel",m,"change");set("mcpServiceInput","Test-MCP");set("mcpNoteInput","model-X");
 set("creditLimitMcp","95");
 state=mergeState(JSON.parse(JSON.stringify(state)));
 lastConnData={is_codex:true};
 check(state.tripo.creditLimitInfheart==="", "blank restored as cap");
 goStep(2);
 check(!el("expressionStyleBar").hidden && el("expressionStyleSel").options.length===6,"style options");
 const level=state.expression;
 set("expressionStyleSel","doll","change");
 check(state.expression===level && state.mouthTopology,"independent style");
 for(const [n,k] of [[1],[3],[4,"4-1"],[4,"4-2"],[4,"4-3"],[5],[6],[7],[8,"8-1"],[8,"8-2"],[9]]){
   state.underwearModeling=true;state.nailDesign=true;goStep(n,k);
   check(!el("designModelRow").hidden && !el("extMcpWrap").hidden && el("designModelSel").value===m,"selection "+(k||n));
   check(el("mcpServiceInput").value==="Test-MCP" && el("mcpNoteInput").value==="model-X","fields "+n);
   const text=buildRequestText();
   check(text.includes("正面・斜め前（3/4）・背面の順に同じ縮尺") === (k==="4-2"),"garment layout "+(k||n));
   if(k==="4-2")check(!el("underwearGuide").hidden && text.includes("着用範囲と型"),"garment cut");
   if(n===5||n===7)check(text.includes("採用済み下着を再利用"),"reuse garment");
   check(text.includes("Test-MCP") && text.includes("model-X") && text.includes("上限なし") && text.includes("事前承認不要"),"text "+n);
   let body=null; BRIDGE={}; api=async(path,payload)=>{if(path==="/api/request")body=payload;return {}};
   pollState=()=>{}; await el("sendBtn").onclick();BRIDGE=null;
   check(body?.design_config?.mcp_service==="Test-MCP" && body.plan.design_config.mcp_note==="model-X","request "+n);
   check(body.credit_limit===null && body.credit_limit_infheart===null && body.credit_limit_mcp===95,"limits "+n);
   check(body.library.references.filter(r=>r.path.includes("assets/underwear/")).length===(k==="4-2"?2:0),"shape guides");
   if(n===4)check(body.plan.step4_sub===k,"sub");
   if(k==="4-2"){
     check(body.plan.convexEye && text.includes("目の凸構造 ON") && body.plan.irisShape.startsWith("くぼみ"),"eye request");
     check(body.plan.mouthTopology && text.includes("mouth-topology.md") && el("chkMouthTopology").checked,"mouth default on");
     check(buildRequestText().includes("補助ループ") && buildRequestText().includes("support_candidate") && !buildRequestText().includes("mouth_candidate"),"doll");
     set("expressionStyleSel","preserve","change");
     check(!state.mouthTopology && el("chkMouthTopology").disabled,"preserve");
     state=mergeState(JSON.parse(JSON.stringify(state)));
     set("expressionStyleSel","cel","change");
     check(state.mouthTopology,"resume auto after preserve");
     check(mergeState(JSON.parse(JSON.stringify(state))).mouthTopology,"saved mouth setting");
     check(!el("mouthTopologyHint").hidden && buildRequestText().includes("lida_mouth_topology.py"),"mouth on");
     BRIDGE={}; await el("sendBtn").onclick(); BRIDGE=null;
     check(body.plan.mouthTopology && body.plan.refs.includes("mouth-topology.md"),"mouth plan");
     check(body.plan.faceFormMode==="auto" && body.plan.refs.includes("face-form.md"),"default form");
     set("faceFormModeSel","compare","change");
     check(mergeState(JSON.parse(JSON.stringify(state))).faceFormMode==="compare","saved form");
     check(buildRequestText().includes("元・半量・全量") && text.includes("眼球全体"),"face instructions");
     set("faceFormModeSel","inspect","change");
     check(buildRequestText().includes("目尻と顎幅は検品のみ"),"inspect mode");
   }
   if(k==="4-3")check(!body.plan.mouthTopology && !text.includes("mouth-topology.md"),"mouth isolated");
   if(k==="4-3"){
     state.checks[4]=Array(9).fill(true);
     el("nextStepBtn").click();
     state=mergeState(JSON.parse(JSON.stringify(state)));
     check(state.step4Sub==="4-4" && state.checks[4][8] && !state.checks[4][9],"old progress");
     check(el("designModelRow").hidden && !buildRequestText().includes("Test-MCP"),"no shader image");
     BRIDGE={};await el("sendBtn").onclick();BRIDGE=null;
     check(body.plan.outlineReview==="paired-images-v1" && body.text.includes("[outline-on]") && body.text.includes("[outline-off]"),"outline pair");
     check(body.type==="blender_only" && body.plan.toonBuild==="model_specific" && body.plan.toonBaseline.preset==="auto"
       && body.plan.toonBaseline.shadingSteps===2 && body.plan.toonBaseline.stabilizeWidth && !body.design_config &&
       body.plan.step4_sub_check_indices.join()==="9,10" && !body.plan.retopoBake && body.text.includes("lida_model_toon.py"),"shader plan");
     el("nextStepBtn").click();check(state.activeStep===5,"shader to rig");
     el("prevStepBtn").click();check(state.step4Sub==="4-4","rig to shader");
     el("prevStepBtn").click();check(state.step4Sub==="4-3","shader to retexture");
   }
   if(n===8)check(body.plan.exprSheetMaps && !body.plan.localSurfaceReview && body.plan.mouthTopology && body.plan.expressionStyle==="cel" && body.plan.reviewViews.join()==="clay,wire,toon"
       && text.includes("再減面はしない") && text.includes("専用シェーダー"),"mouth review");
   if(n===9)check(body.plan.toonBuild==="finish" && body.plan.refs.includes("model-toon.md")
       && !text.includes("lida_model_toon.py") && !text.includes("lida_cel_toon.py"),"custom toon");
   if(n===5||n===7)check(body.plan.underwearImageModel===m,"underwear");
 }
 goStep(4,"4-1");set("mcpNoteInput","model-Y");goStep(9);check(el("mcpNoteInput").value==="model-Y","inherit change");
 goStep(3);check(el("mcpNoteInput").value==="model-X","earlier field");
 goStep(8,"8-1");set("designModelSel","Codex（画像生成）","change");goStep(9);
 check(getActiveDesignConfig(9).mcp_service==="" && el("extMcpWrap").hidden,"inactive MCP");
 goStep(8,"8-1");el("inheritImage").click();check(el("mcpNoteInput").value==="model-Y","reset");
 state.underwearModeling=false;goStep(4,"4-2");check(el("underwearGuide").hidden && !buildRequestText().includes("着用範囲と型"),"garment off");goStep(5);check(el("designModelRow").hidden,"autorig");
 set("tripoMode","image_gen","change");check(!el("designModelRow").hidden,"mode");
 goStep(2);check(el("designModelRow").hidden,"plan");
 check(creditLimit("0")===0 && creditLimit("")===null,"zero");
 const old=mergeState({tripo:{creditLimit:45}});check(old.tripo.creditLimitInfheart===45 && old.tripo.creditLimitMcp===45,"legacy");
 const split=mergeState({tripo:{creditLimit:45,creditLimitInfheart:"",creditLimitMcp:"45"}});check(split.tripo.creditLimitInfheart==="","migration");
 state=defaultState();goStep(1);set("designParams","--ar 4:5");goStep(4,"4-1");
 check(getActiveDesignConfig(4).params==="--ar 4:5","MJ params");
 el("clearParamsBtn").click();goStep(9);check(getActiveDesignConfig(9).params==="","explicit clear");
 state=mergeState(JSON.parse(JSON.stringify(state)));check(getActiveDesignConfig(9).params==="","saved clear");
 state=mergeState({designModel:m,userPickedDesignModel:true,mcpService:"Old MCP",step3Model:"GPT-Image 2.6（APIキー）",exprSheetModel:"Gemini API（Nanobanana3）"});
 goStep(8,"8-1");check(getActiveDesignConfig(8).mcp_service==="Old MCP","old default migration");
 goStep(6);check(el("designModelRow").hidden,"nails disabled");
 el("chkNailDesign").click();check(!el("designModelRow").hidden,"nail design");
 BRIDGE={token:"test"};
 state=defaultState();BRIDGE=null;goStep(8,"8-1A");
 let videoBody;
 async function sendVideoTest(){
   BRIDGE={};api=async(path,payload)=>{if(path==="/api/request")videoBody=payload;return {}};
   videoBody=null;await el("sendBtn").onclick();BRIDGE=null;
   return videoBody.plan.expressionVideo;
 }
 check(!el("exprVideoOn").checked && el("exprVideoFields").hidden && !await sendVideoTest(),"video opt in");
 check(!videoBody.text.includes("estimate_video_cost"),"no video prompt by default");
 set("qualitySel","高品質（アップ耐性・手指・眼球重視）","change");set("expressionStyleSel","cel","change");
 check(!el("exprVideoOn").checked && !el("exprVideoBox").hidden,"no automatic paid generation");
 el("exprVideoOn").click();
 const service=el("exprVideoService");
 check(service.offsetWidth>100 && service.value==="Higgsfield" && service.labels[0].textContent.includes(LANG==="en"?"Video MCP service name":"動画用MCPサービス名"),"video service field");
 let v=await sendVideoTest();
 check(v.provider==="higgsfield" && v.params.model==="happy_wan" && v.params.duration===30 && v.params.resolution==="480p" && !v.params.generate_audio,"video default");
 check(videoBody.text.includes("estimate_video_cost") && videoBody.text.includes("180度") && videoBody.design_config.model===PRODUCTION_DEFAULT,"independent video");
 const actingCheck=()=>check(["正面に戻さない","固有の特徴を2点以上","セルアニメ調。目と口の線"].every(x=>videoBody.text.includes(x))&&!videoBody.text.includes("正面で開口"),"continuous character acting");
 actingCheck();
 check(["3Dビュー", "固定支点", "一定半径", "上下の平行移動", "顎と鼻の下面", "頭頂と前髪の上面", "ホッピング","左右に回り続ける","煽り","俯瞰","距離と画角"].every(x=>videoBody.text.includes(x)) && !/左横顔 [0-9]|[0-9]+往復|正面通過[0-9]+回/.test(videoBody.text),"continuous viewport orbit");
 check(el("exprCueText").textContent.includes(LANG==="en"?"constant-radius sphere":"一定半径の球面"),"orbit preview");
 check(["15–18秒 困惑","18–21秒 怒り","21–24秒 悲しみ","24–26秒 困り顔","送信した全文","欠落・判別不能"].every(s=>videoBody.text.includes(s)),"provider acting cues");
 check(!el("exprCuePreview").open && el("exprCueText").textContent.includes(LANG==="en"?"18–21 s Anger":"18–21秒 怒り"),"collapsed localized cue preview");
 for(let d=20;d<=45;d++){
   const rows=expressionCueText(d).split("\n");
   check(rows.length===9 && rows.at(-1).includes("–"+d+"秒"),"timeline scaled to "+d);
 }
 const legacy=JSON.parse(JSON.stringify(state));delete legacy.exprVideo.service;
 state=mergeState(legacy);goStep(8,"8-1A");
 check(service.value==="" && !await sendVideoTest(),"no implicit provider on restore");
 for(const name of ["", "   ", "!!!", "X".repeat(101)]){
   set("exprVideoService",name);
   state=mergeState(JSON.parse(localStorage.getItem(STORE_KEY)));goStep(8,"8-1A");
   check(!el("exprVideoWarning").hidden && el("exprVideoWarning").textContent.includes(LANG==="en"?"Enter a valid":"有効なMCP"),"invalid service warning");
   check(!await sendVideoTest() && !videoBody.text.includes("estimate_video_cost") && videoBody.text.includes("動画用の素材送信・生成・課金は禁止"),"invalid service omitted");
 }
 set("exprVideoService","  動画 Studio-X  ");
 set("designModelSel",m,"change");set("mcpServiceInput","ImageOnly");
 state=mergeState(JSON.parse(localStorage.getItem(STORE_KEY)));goStep(8,"8-1A");
 v=await sendVideoTest();
 check(service.value.trim()==="動画 Studio-X" && el("exprVideoWarning").hidden && v.provider==="動画 Studio-X" && videoBody.design_config.mcp_service==="ImageOnly","independent services");
 check(videoBody.text.includes("動画用MCPサービス「動画 Studio-X」") && !videoBody.text.includes("estimate_video_cost") && videoBody.text.includes("非対応・見積もり不可なら中止"),"custom video prompt");
 const chooseVideo=id=>set("exprVideoModel",id,"change");
 set("exprVideoSeconds","45","change");set("exprVideoResolution","720p","change");
 chooseVideo("kling_4_5_preview");
 check(el("exprVideoSeconds").options.length===43 && (await sendVideoTest()).params.draft,"Kling preview");
 set("exprVideoSeconds","12","change");await sendVideoTest();actingCheck();
 check(videoBody.text.includes("0–12秒") && el("exprCueText").textContent.includes(LANG==="en"?"confusion":"困惑") && !videoBody.text.includes("18–21秒"),"partial timeline");
 check(videoBody.text.includes("正面からすぐに動き始める") && videoBody.text.includes("斜めで開口"),"start frame mid-length arc");
 set("exprVideoResolution","1080p","change");
 check((await sendVideoTest()).params.draft===false,"Kling full");
 chooseVideo("magi_2");
 check(el("exprVideoSeconds").options.length===27 && el("exprVideoResolution").disabled && (await sendVideoTest()).params.resolution==="1080p","MAGI-2 constraint");
 set("exprVideoSeconds","4","change");
 state=mergeState(JSON.parse(JSON.stringify(state)));goStep(8,"8-1A");
 check((await sendVideoTest()).params.duration===4 && videoBody.text.includes("閉口から笑顔") && videoBody.text.includes("振り幅"),"short reference");actingCheck();
 set("expressionStyleSel","doll","change");await sendVideoTest();
 check(videoBody.text.includes("ドール調。小さな口角")&&!videoBody.text.includes("セルアニメ調。目と口の線"),"style-specific acting");
 set("expressionStyleSel","cel","change");
 chooseVideo("happy_wan");v=await sendVideoTest();
 check(v.provider==="動画 Studio-X" && v.params.duration===45 && v.params.resolution==="720p","video per-model settings");
 const migrated=JSON.parse(JSON.stringify(state));delete migrated.exprVideoStage;
 check(!mergeState(migrated).exprVideo.enabled,"legacy opt-in must not transfer");
 for(const sub of ["8-1B","8-1C"]){
   goStep(8,sub);check(el("exprVideoBox").hidden && !await sendVideoTest() && !videoBody.text.includes("estimate_video_cost"),sub+" reuses references");
   const evidence = sub==="8-1B" ? (LANG==="en"?"dental arc":"上歯の弧") : (LANG==="en"?"anger, sadness, confusion":"怒り・悲しみ・困惑");
   check(el("faceSequence").textContent.includes(evidence),"visible review steps "+sub);
   check(videoBody.text.includes("顎下の補助線") && videoBody.text.includes("唇内縁") && (sub!=="8-1C"||videoBody.text.includes("欠落・判別不能")),"oral contour and coverage review "+sub);
 }
 check(!el("viewPolicyBox").hidden && !el("viewPolicyMode").hidden && videoBody.plan.cameraReview.mode==="compare","8-1C comparison default");
 for(const mode of ["apply","base","compare"]){
   set("viewPolicyMode",mode,"change");
   state=mergeState(JSON.parse(JSON.stringify(state)));
   await sendVideoTest();
   check(videoBody.plan.cameraReview.mode===mode && videoBody.plan.refs.includes("camera-review.md") &&
         videoBody.text.includes("camera_review ("+mode+")"),"camera policy "+mode);
 }
 goStep(8,"8-1B");await sendVideoTest();
 check(el("viewPolicyMode").hidden && videoBody.plan.cameraReview.mode==="baseline","8-1B base only");
 goStep(8,"8-1A");
 check(el("viewPolicyBox").hidden && !cameraReviewPlan(state),"8-1A eye checks only");
 check(cameraReviewPlan({...state,step8Sub:"8-1C",expressionStyle:"preserve",viewPolicyMode:"apply"}).mode==="inspect","preserve camera");
 check(mergeState({...state,viewPolicyMode:"bad"}).viewPolicyMode==="compare","legacy camera mode");
 goStep(8,"8-2");check(el("exprVideoBox").hidden && !await sendVideoTest() && !videoBody.text.includes("estimate_video_cost"),"reuse only");
 goStep(9);check(!await sendVideoTest(),"no video outside expression stage");
 goStep(8,"8-1A");el("exprVideoOn").click();check(!await sendVideoTest(),"video disabled");
 check(el("exprVideoSummary").textContent.includes("動画 Studio-X") && !videoBody.text.includes("動画 Studio-X"),"disabled service summary only");
 check(!mergeState({exprVideo:{enabled:true,model:"magi_2",options:{magi_2:{resolution:"480p",duration:5}}}}).exprVideo.enabled,"invalid disabled");
 const knees=[45,75,95,110,125,135];
 check(kneeFlexMix(knees,0).length===0 && kneeFlexMix(knees,-10).length===0,"neutral knee");
 check(JSON.stringify(kneeFlexMix(knees,85))==="[[1,0.5],[2,0.5]]","knee interpolation");
 check(JSON.stringify(kneeFlexMix(knees,150))==="[[5,1]]","deep knee");
 for(const bend of [0,45,75,95,110,125,135,120,0,-10]) for(const twist of [-10,0,10]){
   const x=-bend*Math.PI/360,y=twist*Math.PI/360;
   const q=[Math.sin(x)*Math.cos(y),Math.cos(x)*Math.sin(y),Math.sin(x)*Math.sin(y),Math.cos(x)*Math.cos(y)];
   for(const sign of [1,-1]){
     const angle=kneeFlexDegrees(q.map(v=>v*sign));
     check(Math.abs(angle-Math.max(0,bend))<1e-5,"knee swing twist");
     const mix=kneeFlexMix(knees,angle);
     check(mix.length<=2 && mix.every(([i,v])=>v>0 && v<=1),"knee weights");
   }
 }
 for(const [id,sub,n] of [[4,"4-4",1],[8,"8-1A",0],[8,"8-1B",2],[8,"8-1C",2],[9,null,2],[5,null,0]]){
   goStep(id,sub);
   const guides=el("buildFigures");
   check(guides.hidden===(n===0) && guides.children.length===n,"build guide routing "+sub);
   for(const d of guides.children){
     check(!d.open,"guide starts closed");
     const img=d.querySelector("img");
     d.open=true;d.ontoggle();await img.decode();
     check(img.naturalWidth===1200 && img.naturalHeight===790,"build diagram");
     img.click();check(img.style.width==="1200px","zoom build diagram");d.open=false;
   }
 }
 const checkFigure=async()=>{
   const fig=el("stepStudyFigure"), img=fig.querySelector("img");
   fig.open=true;
   await img.decode();
   check(img.naturalWidth===1440 && img.naturalHeight===900,"offline diagram size");
   img.click();check(img.style.width==="1440px","diagram zoom");
   img.click();fig.open=false;
 };
 goStep(5);
 await checkFigure();
 check(!el("stepStudyFigure").hidden && el("stepStudyFigure").querySelector("img").alt.includes(LANG==="en"?"Knee":"膝"),"knee guide");
 goStep(4,"4-2");check(buildRequestText().includes("[eye-base]"),"eye base 4-2");
 await checkFigure();
 check(el("stepStudyFigure").querySelector("img").alt.includes(LANG==="en"?"iris":"虹彩"),"face guide");
 goStep(8,"8-1");
 const beforeMouth=JSON.stringify(state);
 goStep(8,"8-1A");check(buildRequestText().includes("[eye-lids]") && buildRequestText().includes("[eye-base]") && buildRequestText().includes("[eye-orbit]") && buildRequestText().includes("[eye-orbit-hair]"),"orbit A");check(buildRequestText().includes("[hair-off]")&&!buildRequestText().includes("[jaw] profile"),"eyes only");
 el("nextStepBtn").click();check(state.step8Sub==="8-1B" && !buildRequestText().includes("[eye-lids]") && !buildRequestText().includes("[eye-base]") && !buildRequestText().includes("[eye-orbit]") && buildRequestText().includes("[jaw] profile") && !buildRequestText().includes("[hair-off]"),"jaw only");
 el("nextStepBtn").click();check(state.step8Sub==="8-1C" && buildRequestText().includes("[eye-lids]") && buildRequestText().includes("[eye-base]") && buildRequestText().includes("[eye-orbit]") && buildRequestText().includes("[jaw] profile"),"integration");
 check(buildRequestText().includes("[hair-off]") && buildRequestText().includes("face_review"),"required eye review");
 check(el("faceSequence").children.length===3 && buildRequestText().includes("[acting-compare]") && el("stChecklist").querySelectorAll("details").length===2,"acting review");
 for(const sub of ["8-1A","8-1B","8-1C","8-2"]){goStep(8,sub);check(buildRequestText().split(EXPRESSION_REVIEW_PROMPT).length===2 && buildRequestText().includes(EXPRESSION_REVIEW_RULES),"review loop "+sub);}
 goStep(8,"8-1A");
 check(!el("faceScopeBox").hidden && el("faceScopeSel").value==="stage","fix scope default");
 {
   const whole=buildRequestText();
   set("faceScopeSel","fix","change");
   const text=buildRequestText();
   check(text.includes("部分修正の依頼") && text.includes(EXPRESSION_REVIEW_PROMPT) && !text.includes("[eye-orbit]") && text.length<whole.length/2,"short fix request");
   check(!expressionVideoPlan() && !cameraReviewPlan(state),"fix sends no video or tracking plan");
   check(!whole.includes("手指の動き補正") && whole.includes("眼球モデリング・調整"),"face diagnostics only");
   check(!("fix"===mergeState(JSON.parse(JSON.stringify(state))).faceScope),"fix scope is not restored");
   goStep(8,"8-1C");check(state.faceScope==="stage","fix scope resets");
   const names=buildRequestText().match(/参照すべきスキル章: (.*)/)[1].split(", ");
   check(new Set(names).size===names.length,"no repeated references");
 }
 goStep(8,"8-1B");check(!buildRequestText().includes("[acting-compare]") && el("faceSequence").children.length===3,"isolated mouth review");
 goStep(7);check(el("faceSequence").hidden && !buildRequestText().includes(EXPRESSION_REVIEW_PROMPT),"guide scope");
 goStep(8,"8-1");
 set("exprSel","フェイシャルリグ＋フル表情（映像・UE/Unity向け）","change");
 set("mouthRigModeSel","auto","change");
 for(const [dir,val] of ["doll","anime3d","semi_real","cel"].map(d=>[d,"bone_hybrid"])){
   set("expressionStyleSel",dir,"change");
   check(mouthPlan(state).mode===val && el("winkSummary").textContent.includes(MOUTH_MODES[val][LANG==="en"?1:0]),"auto mouth "+dir);
   check(buildRequestText().includes(MOUTH_MODES[val][0]) && el("mouthModeHint").textContent.length>6,"auto mouth prompt");
 }
 goStep(8,"8-2");check(mouthPlan(state).mode==="bone_hybrid","full rig extension");
 set("mouthRigModeSel","jaw_morph","change");
 state=mergeState(JSON.parse(JSON.stringify(state)));goStep(8,"8-2");
 check(state.mouthRigMode==="jaw_morph" && mouthPlan(state).mode==="bone_hybrid","manual on reload");
 set("expressionStyleSel","preserve","change");check(mouthPlan(state).mode==="preserve","preserve");
 check(!step8RequiresExtension() && el("mouthRigModeSel").disabled && !buildRequestText().includes("①4層ボーン基盤") && buildRequestText().includes("Step 8 検品のみ") && !buildRequestText().includes(EXPRESSION_REVIEW_PROMPT),"preserve review");
 set("expressionStyleSel","doll","change");check(mouthPlan(state).mode==="bone_hybrid","manual returns");
 set("exprSel","通常顔のみ","change");check(mouthPlan(state).mode==="neutral","rest only");
 goStep(8,"8-1");
 check(!buildRequestText().includes("上下独立の丸い歯列を配置") && buildRequestText().includes("閉口のみ"),"neutral review");
 set("exprSel","パーフェクトシンク対応（VRM / ARKit 52種）","change");
 goStep(8,"8-2");
 check(!el("arkitHint").hidden && buildRequestText().includes("lida_arkit.py") && buildRequestText().includes("eyeLook"),"ARKit plan");
 const parts=[{nodeIdx:0,targetNames:[...ARKIT52,"AFXF_Seal"],morphTargets:Array.from({length:53},(_,i)=>({pos:[i?1:0]}))},
              {nodeIdx:1,targetNames:[],morphTargets:[]}];
 const audit=inspectArkit({nodes:[{name:"Iris.L"},{name:"Sclera.L"}]},parts);
 check(audit.count===51 && audit.still[0]==="eyeBlinkLeft" && audit.gaps.length===1 && audit.gaps[0].includes("Sclera.L"),"ARKit empty and gaze gaps");
 set("expressionStyleSel","preserve","change");
 check(el("arkitHint").hidden && !buildRequestText().includes("lida_arkit.py"),"ARKit preserve");
 state=mergeState(JSON.parse(beforeMouth));renderAll();
 BRIDGE={token:"test"};
 const review=[{id:"demo",step:8,status:"done",results:["clay","wire","toon"].map(mode=>({kind:"image",name:mode+".png",label:"["+mode+"] smile 50%"}))}];
 renderRequests(review);
 const gallery=el("reqList");
 gallery.querySelector('button[value="toon"]').click();
 renderRequests(review);
 check(gallery.querySelector("[data-review=clay]").hidden && !gallery.querySelector("[data-review=toon]").hidden,"review filter");
 gallery.querySelector('button[value="all"]').click();
 check(!gallery.querySelector("[data-review][hidden]"),"all views");
 const videoReq={id:"v",status:"waiting_user",step:8,results:[{kind:"video",name:"check.mp4",label:"review"}]};
 renderRequests([videoReq,...review]);
 const player=gallery.querySelector("video"), image=gallery.querySelector("img");
 check(player && player.preload==="none" && !player.autoplay && image.loading==="lazy","lazy media");
 const obs=new MutationObserver(()=>{});
 obs.observe(gallery,{childList:true,subtree:true,attributes:true});
 for(let i=0;i<5;i++)renderRequests(JSON.parse(JSON.stringify([videoReq,...review])));
 check(obs.takeRecords().length===0,"unchanged polling must not mutate result nodes");obs.disconnect();
 videoReq.messages=[{text:"progress"}]; videoReq.status="done";
 renderRequests([videoReq,...review]);
 check(gallery.querySelector("video")===player && gallery.querySelector("img")===image && gallery.textContent.includes("progress"),"status preserves media");
 videoReq.results.unshift({kind:"image",name:"sample.png",label:"new"});
 renderRequests([{id:"other",step:4,status:"pending"},videoReq,...review]);
 check(gallery.querySelector("video")===player && player.isConnected,"append results preserves player");
 renderRequests(review);
 check(!player.isConnected && !player.hasAttribute("src"),"removed video releases source");
 BRIDGE=null;

 if(location.hash==="#webgl"){
   const pbr={baseColorFactor:[0,0,0,1]};
   const mat={pbrMetallicRoughness:pbr,emissiveFactor:[1,.52,.24],doubleSided:true};
   check(!window.testPaint({pbrMetallicRoughness:pbr}).emission,"authored black");
   check(window.testPaint({...mat,emissiveTexture:{index:4}}).map.index===4,"emission map");
   check(!window.testPaint({...mat,pbrMetallicRoughness:{baseColorFactor:[1,1,1,1]}}).emission,"ordinary albedo");
   const doc={asset:{version:"2.0"},scene:0,scenes:[{nodes:[0]}],
     nodes:[{mesh:0,name:"Hair"}],meshes:[{primitives:[{attributes:{POSITION:0},material:0}]}],
     materials:[mat],buffers:[{byteLength:36}],bufferViews:[{buffer:0,byteLength:36}],
     accessors:[{bufferView:0,componentType:5126,type:"VEC3",count:3,min:[-1,-1,0],max:[1,1,0]}]};
   const bytes=new TextEncoder().encode(JSON.stringify(doc)),size=(bytes.length+3)&~3;
   const buf=new Uint8Array(28+size+36);
   new Uint32Array(buf.buffer,0,5).set([0x46546c67,2,buf.length,size,0x4e4f534a]);
   buf.fill(32,20,20+size);buf.set(bytes,20);
   new Uint32Array(buf.buffer,20+size,2).set([36,0x004e4942]);
   new Float32Array(buf.buffer,28+size,9).set([-1,-1,0, 1,-1,0, 0,1,0]);
   await viewer3D.loadBuffer(buf.buffer,"pigment.glb",true);
   for(const mode of [0,1]){
     const p=window.samplePigment(mode);
     check(p[0]>90 && p[0]>p[2]+15 && p[3]===255,"emission preview mode "+mode+" rgba "+p);
   }
   // Snapshot-only paint must survive the second WebGL context and a full close/reopen.
   const readParts=viewer3D.reviewMeshes;
   const canvas=document.createElement("canvas");canvas.width=2;canvas.height=2;
   const ctx=canvas.getContext("2d");ctx.fillStyle="#3366ee";ctx.fillRect(0,0,2,2);
   state.activeStep=5;
   for(const textured of [false,true]){
     viewer3D.reviewMeshes=()=>readParts().map(m=>({...m,
       factor:[1,1,1,1],colors:textured?null:new Float32Array([.92,.06,.03,.92,.06,.03,.92,.06,.03]),
       image:textured?async()=>canvas:null}));
     el("openReview").click();
     await Promise.resolve();await Promise.resolve();
     el("crFront").click();
     const gl=el("crCanvas").getContext("webgl2"),pixel=new Uint8Array(4);
     gl.readPixels(gl.drawingBufferWidth>>1,gl.drawingBufferHeight>>1,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
     check(gl.getError()===0 && (textured?pixel[2]>pixel[0]+65:pixel[0]>pixel[2]+65),"C++ inspection color "+pixel);
     const done=new Promise(ok=>el("meshReview").addEventListener("close",ok,{once:true}));
     el("crClose").click();await done;
   }
   viewer3D.reviewMeshes=readParts;
   doc.asset.extras={faceReview:{version:1,pivot:[0,0,0]}};
   doc.meshes[0].extras={targetNames:["AFXF_Design45_L","AFXF_FaceDesign45_L"]};
   doc.meshes[0].primitives[0].targets=[{POSITION:0},{POSITION:0}];
   const data=new TextEncoder().encode(JSON.stringify(doc)),length=(data.length+3)&~3;
   const cameraFile=new Uint8Array(28+length+36);
   new Uint32Array(cameraFile.buffer,0,5).set([0x46546c67,2,cameraFile.length,length,0x4e4f534a]);
   cameraFile.fill(32,20,20+length);cameraFile.set(data,20);
   cameraFile.set(buf.subarray(20+size),20+length);
   state.expression="基本表情";state.expressionStyle="cel";state.viewPolicyMode="compare";
   goStep(8,"8-1B");
   await viewer3D.loadBuffer(cameraFile.buffer,"layers.glb",true);
   check(!el("faceExtra").parentElement.hidden && window.cameraDelta()===0,"base check with angles off");
   goStep(8,"8-1C");
   check(window.cameraDelta()===-1,"retains eye layer during comparison");
   el("faceExtra").click();set("faceGain","60","input");
   check(Math.abs(window.cameraDelta()+1.6)<.001,"independent 60% full-face layer");
   el("faceExtra").click();check(window.cameraDelta()===-1,"no residual extra layer");
   el("faceCorrect").click();check(window.cameraDelta()===0,"both off");
   check(window.checkClipCamera(),"camera changes retain playing and paused clips");
 }
 document.body.innerHTML="<pre>STUDIO_PASS</pre>";
})().catch(e=>document.body.innerHTML="<pre>STUDIO_FAIL "+e.stack+"</pre>");
"""
with tempfile.TemporaryDirectory() as t:
    path=Path(t)/'test.html'
    path.write_text(source.replace('</body>','<script>'+test+'</script></body>'),encoding='utf8')
    exe=Path(sys.argv[1]).resolve(strict=True)
    graphics = ['--use-angle=swiftshader'] if '--webgl' in sys.argv else ['--disable-gpu']
    url = path.as_uri() + ('?lang=en' if '--en' in sys.argv else '?lang=ja') + ('#webgl' if '--webgl' in sys.argv else '')
    r=subprocess.run([str(exe),'--headless','--user-data-dir='+t+'/profile','--disable-background-networking',*graphics,'--dump-dom','--virtual-time-budget=2200',url],capture_output=True,timeout=30)
    out=r.stdout.decode('utf8',errors='replace')
    m=re.search('<pre>(STUDIO_.*?)</pre>',out,re.S)
    print(m.group(1)[:600] if m else r.stderr.decode(errors='ignore')[-750:])
    if not m or m.group(1)!='STUDIO_PASS':
        print('\n'.join(l[:260] for l in r.stderr.decode(errors='ignore').splitlines() if 'CONSOLE' in l)[:500])
        raise SystemExit(1)
