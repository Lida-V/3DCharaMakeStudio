// Offline browser API contract checks. Run with node tests/check_webmcp.cjs
const assert = require("node:assert/strict");
const vm = require("node:vm");
const source = require("node:fs").readFileSync(require.resolve("../bridge/studio_webmcp.js"), "utf8");
async function page(mode) {
  const tools = {}, requests = [], badge = {style:{},append(){}};
  const ctx = {registerTool(tool, {signal}) {
    if (mode === "broken" && tool.name === "studio_claim") throw Error();
    tools[tool.name] = tool;
    signal.addEventListener("abort", () => delete tools[tool.name]);
  }};
  const window = { BRIDGE:{workspaceId:"scope",token:"test"}, confirm:()=>false };
  window.top = window;
  const document = {documentElement:{lang:"ja"},getElementById:()=>({after(){}}),createElement:()=>badge};
  const navigator = {};
  if (mode === "legacy") navigator.modelContext = ctx;
  else if (mode !== "none") document.modelContext = ctx;
  await vm.runInNewContext(source, {
    document, navigator, window, AbortController, sessionStorage:{getItem:()=>"a".repeat(64)},
    async fetch(url, init) {
      assert.equal(url,"/api/webmcp");
      assert.equal(init.headers["X-Bridge-Token"],"test");
      requests.push(JSON.parse(init.body));
      return {ok:true,json:async()=>({status:"pending"})};
    }
  });
  return {tools, requests, badge, window};
}

(async () => {
  for (const mode of ["legacy","modern"]) {
    const {tools, requests, window} = await page(mode);
    assert.equal(Object.keys(tools).length,8);
    const args = {id:"20260101-000001-aaaa",workspace_id:"scope",action:"claim",session:"bad"};
    await tools.studio_read.execute(args);
    assert.deepEqual(requests[0], {id:args.id,workspace_id:"scope",action:"read"});
    await assert.rejects(tools.studio_claim.execute(args));
    await assert.rejects(tools.studio_claim.execute({...args,workspace_id:"other"}));
    assert.equal(requests.length,1);
    window.confirm = ()=>true;
    await tools.studio_claim.execute(args);
    assert.equal(requests[1].session,"a".repeat(64));
    window.BRIDGE.workspaceId = "changed";
    await assert.rejects(tools.studio_progress.execute({...args,message:"noop"}));
    assert.equal(requests.length,2);
  }
  for (const mode of ["none","broken"]) assert.deepEqual((await page(mode)).tools,{});
  console.log("WebMCP browser contract passed");
})().catch(e=>{console.error(e);process.exitCode=1;});
