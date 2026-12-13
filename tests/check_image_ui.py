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
source=source.replace('function bindToon(role,cfg,sin,cos) {',
                      'window.testSurface = toonSurface; function bindToon(role,cfg,sin,cos) {')
test=r"""
(async()=>{
 const el=id=>document.getElementById(id);
 function check(cond,msg){if(!cond)throw Error(msg)}
 if(window.testSurface){
   for(const name of ["水晶体.L","EyeLens_R","Lens.L","Cornea.R","L2 | Glass"]){
     const s=window.testSurface(name,"","",false);
     check(s.lens && s.role==="Clear" && !s.shell,"lens surface "+name);
   }
   check(!window.testSurface("Sclera.L","","",false).lens,"opaque eye");
   check(!window.testSurface("L4 | Glint","","",false).lens,"highlight");
 }else if(location.hash==="#webgl")throw Error("WebGL2 unavailable");
 function set(id,value,type="input"){let t=el(id);t.value=value;t.dispatchEvent(new Event(type,{bubbles:true}))}
 const m="外部MCPサービス（Higgsfield等）";
 state=defaultState();goStep(1);
 set("designModelSel",m,"change");set("mcpServiceInput","Test-MCP");set("mcpNoteInput","model-X");
 set("creditLimitMcp","95");
 state=mergeState(JSON.parse(JSON.stringify(state)));
 applyCodexAutoModel({is_codex:true});
 check(state.tripo.creditLimitInfheart==="", "blank restored as cap");
 for(const [n,k] of [[1],[3],[4,"4-1"],[4,"4-2"],[4,"4-3"],[5],[6],[7],[8,"8-1"],[8,"8-2"],[9]]){
   state.underwearModeling=true;state.nailDesign=true;goStep(n,k);
   check(!el("designModelRow").hidden && !el("extMcpWrap").hidden && el("designModelSel").value===m,"selection "+(k||n));
   check(el("mcpServiceInput").value==="Test-MCP" && el("mcpNoteInput").value==="model-X","fields "+n);
   const text=buildRequestText();
   check(text.includes("Test-MCP") && text.includes("model-X") && text.includes("上限なし") && text.includes("事前承認不要"),"text "+n);
   let body=null; BRIDGE={}; api=async(path,payload)=>{if(path==="/api/request")body=payload;return {}};
   pollState=()=>{}; await el("sendBtn").onclick();BRIDGE=null;
   check(body?.design_config?.mcp_service==="Test-MCP" && body.plan.design_config.mcp_note==="model-X","request "+n);
   check(body.credit_limit===null && body.credit_limit_infheart===null && body.credit_limit_mcp===95,"limits "+n);
   if(n===4)check(body.plan.step4_sub===k,"sub");
   if(k==="4-2"){
     check(!body.plan.mouthTopology && !text.includes("mouth-topology.md"),"mouth default off");
     el("chkMouthTopology").click();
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
   if(n===8)check(body.plan.mouthTopology && text.includes("再減面はしない"),"mouth review");
   if(n===9)check(body.plan.toonBuild==="model_specific" && body.plan.refs.includes("model-toon.md")
       && text.includes("lida_model_toon.py") && !text.includes("lida_cel_toon.py"),"custom toon");
   if(n===5||n===7)check(body.plan.underwearImageModel===m,"underwear");
 }
 goStep(4,"4-1");set("mcpNoteInput","model-Y");goStep(9);check(el("mcpNoteInput").value==="model-Y","inherit change");
 goStep(3);check(el("mcpNoteInput").value==="model-X","earlier field");
 goStep(8,"8-1");set("designModelSel","Codex（画像生成）","change");goStep(9);
 check(getActiveDesignConfig(9).mcp_service==="" && el("extMcpWrap").hidden,"inactive MCP");
 goStep(8,"8-1");el("inheritImage").click();check(el("mcpNoteInput").value==="model-Y","reset");
 state.underwearModeling=false;goStep(5);check(el("designModelRow").hidden,"autorig");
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
 document.body.innerHTML="<pre>STUDIO_PASS</pre>";
})().catch(e=>document.body.innerHTML="<pre>STUDIO_FAIL "+e.stack+"</pre>");
"""
with tempfile.TemporaryDirectory() as t:
    path=Path(t)/'test.html'
    path.write_text(source.replace('</body>','<script>'+test+'</script></body>'),encoding='utf8')
    exe=Path(sys.argv[1]).resolve(strict=True)
    graphics = ['--use-angle=swiftshader'] if '--webgl' in sys.argv else ['--disable-gpu']
    url = path.as_uri() + ('#webgl' if '--webgl' in sys.argv else '')
    r=subprocess.run([str(exe),'--headless','--user-data-dir='+t+'/profile','--disable-background-networking',*graphics,'--dump-dom','--virtual-time-budget=2200',url],capture_output=True,timeout=30)
    out=r.stdout.decode('utf8',errors='replace')
    m=re.search('<pre>(STUDIO_.*?)</pre>',out,re.S)
    print(m.group(1)[:600] if m else r.stderr.decode(errors='ignore')[-750:])
    if not m or m.group(1)!='STUDIO_PASS':
        print('\n'.join(l[:260] for l in r.stderr.decode(errors='ignore').splitlines() if 'CONSOLE' in l)[:500])
        raise SystemExit(1)
