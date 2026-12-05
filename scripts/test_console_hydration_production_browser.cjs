/* Actual production Next.js 15 + React 19 hydration, with STRICTLY local, inert
 * Supabase API fixture. No operator provision, production access, model, DB
 * connection or mutation. Detects HTML #418 (not just a green Next build).
 * This is isolated reproduction/regression evidence, NOT a real B2/B3 PASS.
 */
"use strict";
const {test,before,after}=require("node:test");
const assert=require("node:assert/strict");
const {spawn}=require("node:child_process");
const http=require("node:http");
const path=require("node:path");
const fs=require("node:fs");
const root=path.resolve(__dirname,"..");
const consoleDir=path.join(root,"apps","console");
const {chromium}=require(path.join(consoleDir,"node_modules","playwright"));
const UUID="11111111-1111-4111-8111-111111111111";
const AUTH_TOKEN="offline-fixture-auth-token";
const FRESH_TOKEN="offline-fixture-renewed-access";
const EXPIRED_TOKEN="offline-fixture-expired-access";
const REFRESH_TOKEN="offline-fixture-refresh";
let refreshCalls=0;
let fixtureRecoveryEligible=false;
let fixtureRecoveryReceipt=null;
let fixturePendingWork=false;
const MOCK_KEY="sb_secret_offline_fixture_not_real";
const PUB_KEY="offline-fixture-publishable";
const B3_RUN_ID="93fd8cdc-f000-4a01-978e-463798628e4e";
const B3_TASK_ID="11111111-2222-4333-8444-555555555555";
const B3_PROJECT_ID="11111111-3333-4444-8555-666666666666";
const PENDING_TASK_ID="22222222-1111-4111-8111-111111111111";
const PENDING_RUN_ID="22222222-2222-4222-8222-222222222222";
const REQUEST_ID="33333333-1111-4111-8111-111111111111";
const ATTACHMENT_ID="33333333-2222-4222-8222-222222222222";
const PENDING_TITLE="Reconciliar projeto existente antes da continuidade";
const ATTACHMENT_NAME="fixture-"+ "LongUnbrokenFilename".repeat(8)+".pdf";
const pendingTask={id:PENDING_TASK_ID,project_id:B3_PROJECT_ID,journey_id:null,
 title:PENDING_TITLE,status:"failed",complexity:"medium",external_key:null,
 created_at:"2026-11-25T12:49:00Z",updated_at:"2026-11-25T12:49:54Z"};
const pendingRun={id:PENDING_RUN_ID,task_id:PENDING_TASK_ID,journey_id:null,status:"failed",
 execution_route:"direct",candidate_commit:null,branch_name:null,metadata:{},
 created_at:"2026-11-25T12:49:01Z",started_at:"2026-11-25T12:49:02Z",
 finished_at:"2026-11-25T12:49:54Z",attempt_count:1,lease_owner:null,
 lease_expires_at:null,last_error:"Synthetic historical technical failure"};
let mock,nextProcess,browser,appOrigin,mockOrigin;
const violations=[];
const driverErrors=[];
const fixtureProjects=[{
  id:B3_PROJECT_ID,created_at:"2026-10-01T12:00:00Z",updated_at:"2026-11-01T12:00:00Z",
  project_key:"ai-product-factory",name:"AI Product Factory",
  repository:"leandrosilveiradepaula/ai-product-factory",
  project_kind:"existing",lifecycle_stage:"validation",
  is_active:true,manifest:{preview:{mode:"github"}},
}];

const fixtureAgents=[
  ["development","direct",null,"on_demand"],
  ["operations","deterministic","primary","disabled"],
  ["product","direct",null,"manual"],
  ["qa","deterministic","primary","disabled"],
  ["security","direct",null,"on_demand"],
  ["ui","direct",null,"on_demand"],
].map(([key,preferred,fallback,codex],i)=>({
  id:"11111111-4444-4444-8444-"+String(i+1).padStart(12,"0"),
  agent_key:key,name:"Synthetic specialist "+(i+1),role:key,
  description:"Read-only browser fixture; no real operator or API data",
  capabilities:["safe-analysis","test"],allowed_tools:["read-only"],
  model_policy:{preferred,...(fallback?{fallback}:{}),codex},
  max_concurrency:2,cost_budget_usd:0.5,is_active:true,health_status:"healthy",
}));

function send(res,code,value){
 res.writeHead(code,{"Content-Type":"application/json; charset=utf-8","Cache-Control":"no-store"});
 res.end(JSON.stringify(value));
}
function requireLocalAuth(req,route){
 if(route.pathname==="/auth/v1/user"){
  return req.headers.apikey===PUB_KEY&&(req.headers.authorization==="Bearer "+AUTH_TOKEN||
   req.headers.authorization==="Bearer "+FRESH_TOKEN);
 }
 if(route.pathname==="/rest/v1/factory_console_operators"){
  return req.headers.apikey===PUB_KEY&&
    (req.headers.authorization==="Bearer "+AUTH_TOKEN||req.headers.authorization==="Bearer "+FRESH_TOKEN);
 }
 return req.headers.apikey===MOCK_KEY;
}
function localApi(req,res){
 let u;
 try{u=new URL(req.url,"http://127.0.0.1");}
 catch {violations.push("invalid_internal_route");send(res,400,{});return;}
 // The only allowed POSTs are the exact, inert Auth renewal and status/eligibility RPCs.
 // All other POSTs are rejected; none can mutate fixture or real project data.
 if(req.method==="POST"&&u.pathname==="/auth/v1/token"&&
    u.searchParams.get("grant_type")==="refresh_token"){
  if(req.headers.apikey!==PUB_KEY){violations.push("invalid_refresh_key");send(res,403,{});return;}
  let raw="";
  req.on("data",chunk=>{raw+=chunk.toString();if(raw.length>1024)req.destroy();});
  req.on("end",()=>{
   let payload;
   try{payload=JSON.parse(raw);}catch{payload=null;}
   if(payload?.refresh_token!==REFRESH_TOKEN){
    violations.push("invalid_refresh_token");send(res,403,{});return;
   }
   refreshCalls++;
   send(res,200,{access_token:FRESH_TOKEN,refresh_token:REFRESH_TOKEN,
    expires_in:3600,user:{id:UUID,email:"browser-fixture@example.invalid"}});
  });
  return;
 }
 if(req.method==="POST"&&u.pathname==="/rest/v1/rpc/factory_get_github_app_status"&&req.headers.apikey===MOCK_KEY){
  // Read-only status RPC, not a write; no external GitHub or database access.
  send(res,200,{configured:false,status:"unavailable"});return;
 }
 if(req.method==="POST"&&["/rest/v1/rpc/factory_project_recovery_eligibility_v3","/rest/v1/rpc/factory_project_recovery_receipt_v3"].includes(u.pathname)){
  if(!requireLocalAuth(req,u)){violations.push("unauthorized_eligibility_read");send(res,403,{});return;}
  let raw="";
  req.on("data",chunk=>{raw+=chunk.toString();if(raw.length>1024)req.destroy();});
  req.on("end",()=>{
   let payload;
   try{payload=JSON.parse(raw);}catch{payload=null;}
   if(!payload||Object.keys(payload).length!==1||payload.p_project_id!==B3_PROJECT_ID){
    violations.push("invalid_eligibility_read");send(res,400,{});return;
   }
   // Inert, read-only result. The real SQL dry-run and ACL are tested separately.
   if(u.pathname.endsWith("factory_project_recovery_receipt_v3")){
    send(res,200,fixtureRecoveryReceipt);return;
   }
   send(res,200,fixtureRecoveryEligible?{status:"eligible",kind:"journey_planning_checkpoint",target_id:"22222222-2222-4222-8222-222222222222"}:{status:"not_eligible",reason:"no_resumable_repair"});
  });
  return;
 }
 if(req.method!=="GET"){
  violations.push("mutation_attempt:"+req.method+":"+u.pathname);send(res,405,{});return;
 }
 if(u.pathname==="/auth/v1/user"&&
    req.headers.authorization==="Bearer "+EXPIRED_TOKEN&&req.headers.apikey===PUB_KEY){
  send(res,401,{message:"expired_fixture_token"});return;
 }
 if(!requireLocalAuth(req,u)){violations.push("unauthorized_internal_fetch");send(res,403,{});return;}
 if(u.pathname==="/auth/v1/user"){
  send(res,200,{id:UUID,email:"browser-fixture@example.invalid"});
 }else if(u.pathname==="/rest/v1/factory_console_operators"){
  send(res,200,[{role:"operator",is_active:true}]);
 }else if(u.pathname==="/rest/v1/factory_projects"){
  send(res,200,fixturePendingWork?fixtureProjects.map(project=>({...project,manifest:{
   ...project.manifest,continuation_request:{id:REQUEST_ID,summary:"Pedido anterior preservado na jornada.",
    requested_at:"2026-11-25T12:00:00Z",attachment_count:1}}})):fixtureProjects);
 }else if(u.pathname==="/rest/v1/factory_agents"){
  send(res,200,fixtureAgents);
 }else if(u.pathname==="/rest/v1/factory_runs"){
  // All ordinary inventories are empty. Only the fixed, synthetic run detail
  // fixture is present, so the canonical run-detail route can render without
  // contacting or copying any real Control Plane record.
  if(u.searchParams.get("id")==="eq."+B3_RUN_ID)
    send(res,200,[{id:B3_RUN_ID,task_id:B3_TASK_ID,status:"completed",
      execution_route:"direct",candidate_commit:null,branch_name:null,
      metadata:{},created_at:"2026-11-01T12:00:00Z",attempt_count:1,
      lease_owner:null,lease_expires_at:null,last_error:null}]);
  else if(fixturePendingWork && (u.searchParams.get("order")==="created_at.desc,id.desc"||
    (u.searchParams.get("task_id")||"").includes(PENDING_TASK_ID)))send(res,200,[pendingRun]);
  else send(res,200,[]);
 }else if(u.pathname==="/rest/v1/factory_tasks"){
  if(u.searchParams.get("id")==="eq."+B3_TASK_ID)
    send(res,200,[{id:B3_TASK_ID,project_id:B3_PROJECT_ID,
      title:"Synthetic read-only regression task",status:"completed",
      complexity:"low"}]);
  else if(fixturePendingWork && (u.searchParams.get("order")==="created_at.desc,id.desc"||
    u.searchParams.get("project_id")==="eq."+B3_PROJECT_ID))send(res,200,[pendingTask]);
  else send(res,200,[]);
 }else if(u.pathname==="/rest/v1/factory_project_attachments"&&fixturePendingWork){
  send(res,200,[{id:ATTACHMENT_ID,original_name:ATTACHMENT_NAME,mime_type:"application/pdf",size_bytes:1024}]);
 }else if(u.pathname==="/rest/v1/factory_project_execution_controls"){
  // Isolated fixture must actually render the project control submit form.
  // Otherwise a project-detail "hydration PASS" misses the former
  // non-deterministic random command_id on that route entirely.
  send(res,200,u.searchParams.get("project_id")==="eq."+B3_PROJECT_ID
    ?[{state:"running",version:1,generation:1}]:[]);
 }else if(u.pathname==="/rest/v1/factory_primary_cost_policy"){
  send(res,200,[{policy_key:"primary",budget_usd:"10.0000",reserve_usd:"0.5000",
    version:1,updated_at:"2026-10-30T15:44:00Z",updated_by:null}]);
 }else if(u.pathname==="/rest/v1/factory_audit_events"||
          u.pathname==="/rest/v1/factory_tool_usage"||
          u.pathname==="/rest/v1/factory_human_gates"||
          u.pathname==="/rest/v1/factory_release_reports"||
          u.pathname==="/rest/v1/factory_project_github_access"){
  send(res,200,[]);
 }else if(/^\/rest\/v1\/factory_[a-z_]+$/.test(u.pathname)){
  // Completely empty, READ-ONLY fake Supabase inventory. Fixture only.
  // Keeps strict rejection of mutation, arbitrary origins and non-factory
  // routes while exercising real Next + React + CSS across all 14 surfaces.
  send(res,200,[]);
 }else{
  violations.push("unmocked_internal_route:"+req.method+":"+u.pathname);
  send(res,404,{error:"not_available"});
 }
}
async function freePort(){
 const server=http.createServer();
 await new Promise((resolve,reject)=>{server.once("error",reject);server.listen(0,"127.0.0.1",resolve);});
 const port=server.address().port;
 await new Promise(resolve=>server.close(resolve));
 return port;
}
async function waitForNext(origin,child){
 const start=Date.now();
 while(Date.now()-start<50000){
  if(child.exitCode!==null)throw Error("isolated_next_died_before_ready");
  try{const response=await fetch(origin+"/login",{signal:AbortSignal.timeout(1000)});
   if(response.status===200)return;
  }catch{}
  await new Promise(r=>setTimeout(r,400));
 }
 throw Error("isolated_next_start_timeout");
}
before(async()=>{
 // This runner requires a successfully built, exact local production tree.
 assert.ok(fs.existsSync(path.join(consoleDir,".next","BUILD_ID")),"run npm run build first");
 mock=http.createServer(localApi);
 await new Promise((resolve,reject)=>{mock.once("error",reject);mock.listen(0,"127.0.0.1",resolve);});
 mockOrigin="http://127.0.0.1:"+mock.address().port;
 const appPort=await freePort();
 appOrigin="http://127.0.0.1:"+appPort;
 nextProcess=spawn(process.execPath,
  [path.join(consoleDir,"node_modules","next","dist","bin","next"),"start",
   "-H","127.0.0.1","-p",String(appPort)],{
  cwd:consoleDir,stdio:["ignore","pipe","pipe"],
  env:{
    ...process.env,NODE_ENV:"production",NEXT_TELEMETRY_DISABLED:"1",
    SUPABASE_URL:mockOrigin,
    SUPABASE_SECRET_KEY:MOCK_KEY,
    SUPABASE_PUBLISHABLE_KEY:PUB_KEY,
    FACTORY_BOOTSTRAP_ADMIN_EMAIL:"",
    FACTORY_PRIMARY_MODEL_ENABLED:"false",
    FACTORY_CODEX_ENABLED:"false",
  },
 });
 let lines=0;
 const collect=chunk=>{const s=chunk.toString();if(/error|failure|failed/i.test(s)&&lines++<10){
   driverErrors.push("next_server_error_detected");
 }};
 nextProcess.stdout.on("data",collect);nextProcess.stderr.on("data",collect);
 await waitForNext(appOrigin,nextProcess);
 browser=await chromium.launch({headless:true,executablePath:
   process.env.FACTORY_BROWSER_EXECUTABLE_PATH||"/usr/bin/google-chrome",
   args:["--no-sandbox"]});
});
after(async()=>{
 await browser?.close();
 if(nextProcess){
  nextProcess.kill("SIGTERM");
  await new Promise(resolve=>{
   if(nextProcess.exitCode!==null||nextProcess.signalCode!==null)return resolve();
   const tid=setTimeout(()=>{nextProcess.kill("SIGKILL");resolve();},3500);
   nextProcess.once("exit",()=>{clearTimeout(tid);resolve();});
  });
 }
 if(mock)await new Promise(resolve=>mock.close(resolve));
 assert.deepEqual(violations,[],"local-only fake backend must have no unauthorized, mutating or unmocked calls");
 assert.deepEqual(driverErrors,[],"isolated Next server must be free of runtime errors");
});
async function hydrationRound({throttled=false,repeats=3}={}){
 const context=await browser.newContext({
  viewport:{width:1280,height:900},locale:"pt-BR",
  timezoneId:"America/Sao_Paulo",
 });
 await context.addCookies([{name:"factory_access_token",value:AUTH_TOKEN,url:appOrigin}]);
 const browserErrors=[];
 await context.route("**/*",async route=>{
  const url=new URL(route.request().url());
  const request=route.request();
  if(url.origin!==appOrigin || request.method()!=="GET"){
    violations.push(url.origin===appOrigin?"browser_mutation":"external_browser_origin");
    await route.abort("blockedbyclient");return;
  }
  if(url.pathname==="/api/human-attention"){
    await route.fulfill({status:200,contentType:"application/json",
      body:JSON.stringify({status:"ok",count:0,pendingHumanGateCount:0,pendingIntegrationActionCount:0,projects:[]})});return;
  }
  await route.continue();
 });
 const page=await context.newPage();
 page.on("pageerror",err=>browserErrors.push(
  /Minified React error #418/.test(String(err))?"react_418_hydration":"other_page_error"));
 page.on("console",msg=>{
  if(msg.type()==="error")browserErrors.push(
   /hydration|#418/i.test(msg.text())?"react_418_console":"other_console_error");
 });
 let cdp;
 if(throttled){
  cdp=await context.newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.emulateNetworkConditions",{
   offline:false,latency:20,downloadThroughput:192000,uploadThroughput:192000,
   connectionType:"cellular4g",
  });
 }
 try{
  for(let i=0;i<repeats;i++){
   // Cache the actual Next client bundles, then reload full SSR documents;
   // this is the same network/browser sequence that surfaced #418.
   const response=await page.goto(appOrigin+"/configuration",{
    waitUntil:"networkidle",timeout:45000});
   assert.equal(response?.status(),200,"actual protected configuration route must return 200");
   assert.equal(new URL(page.url()).pathname,"/configuration");
   assert.equal(await page.locator("h1.title").innerText(),"Configuração");
   assert.equal(await page.locator("#orcamento").count(),1);
   assert.equal(await page.locator("nav.configTabs").count(),1);
   assert.equal(browserErrors.length,0,
    "real React/Next server HTML must hydrate cleanly (no #418 or console errors)");
  }
 }finally{
  await cdp?.detach();
  await context.close();
 }
 return repeats;
}
test("real Next production SSR hydration of authenticated /configuration is clean with cached JS",async()=>{
 const n=await hydrationRound({repeats:4});assert.equal(n,4);
});
test("real Next production SSR hydration remains clean under streaming network throttling",async()=>{
 const n=await hydrationRound({throttled:true,repeats:4});assert.equal(n,4);
});

test("B3: actual local Next app verifies missing run via authenticated HTTP 404 and UI",async()=>{
 const context=await browser.newContext({viewport:{width:1280,height:900}});
 await context.addCookies([{name:"factory_access_token",value:AUTH_TOKEN,url:appOrigin}]);
 const missing="00000000-0000-4000-8000-000000000000";
 try{
  const notFound=await context.request.get(appOrigin+"/api/runs/"+missing,{maxRedirects:0});
  assert.equal(notFound.status(),404,"real first-party API must distinguish missing resource");
  assert.deepEqual(await notFound.json(),{status:"not_found"});
  const known=await context.request.get(appOrigin+"/api/runs/"+B3_RUN_ID,{maxRedirects:0});
  assert.equal(known.status(),200,"actual fixture row must be found");
  assert.deepEqual(await known.json(),{status:"ok"});
  const page=await context.newPage();
  const response=await page.goto(appOrigin+"/runs/"+missing,{waitUntil:"networkidle",timeout:45000});
  assert.ok(response&&[200,404].includes(response.status()),"streamed notFound may be HTTP 200");
  await page.getByRole("heading",{name:"Não encontramos esta página",exact:true})
    .waitFor({state:"visible",timeout:10000});
  assert.equal(await page.getByRole("link",{name:"Voltar para a visão geral"}).count(),1);
 }finally{await context.close();}
});

test("B3: real Next client navigation renders loading then true offline error and recovery",async()=>{
 const context=await browser.newContext({viewport:{width:1296,height:900},locale:"pt-BR"});
 await context.addCookies([{name:"factory_access_token",value:AUTH_TOKEN,url:appOrigin}]);
 const page=await context.newPage();
 const pageErrors=[];
 const mutating=[];
 let loadingRouteGets=0;
 let offline=false,cdp=null;
 page.on("pageerror",()=>pageErrors.push("browser_page_error"));
 page.on("request",request=>{
  const url=new URL(request.url());
  if(url.origin!==appOrigin)return;
  if(!["GET","HEAD","OPTIONS"].includes(request.method()))mutating.push("mutation");
  if(url.pathname==="/runs"&&request.method()==="GET")loadingRouteGets++;
 });
 const openRuns=async()=>{
  const drawer=page.locator(".desktopSidebarContent details.navAdvanced");
  if(await drawer.getAttribute("open")===null)
   await drawer.locator("summary").click();
  const link=page.locator('.desktopSidebarContent a[href="/runs"]');
  await link.waitFor({state:"visible",timeout:10000});
  return link;
 };
 try{
  await page.goto(appOrigin+"/",{waitUntil:"networkidle",timeout:45000});
  await page.getByRole("heading",{name:"Visão geral",exact:true}).waitFor({state:"visible",timeout:10000});
  const loadingLink=await openRuns();
  cdp=await context.newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.setCacheDisabled",{cacheDisabled:true});
  await cdp.send("Network.emulateNetworkConditions",{
   offline:false,latency:1800,downloadThroughput:51200,uploadThroughput:51200,
  });
  await Promise.all([
   page.locator(".consoleRouteLoading[role='status']:visible,.consoleNavigationLoading[role='status']:visible").first().waitFor({state:"visible",timeout:15000}),
   loadingLink.click({timeout:15000}),
  ]);
  await page.getByRole("heading",{name:"Execuções",exact:true})
   .waitFor({state:"visible",timeout:30000});
  assert.equal(new URL(page.url()).pathname,"/runs");
  assert.ok(loadingRouteGets>0,"a real first-party /runs GET must occur during client navigation");
  await cdp.send("Network.emulateNetworkConditions",{
   offline:false,latency:0,downloadThroughput:-1,uploadThroughput:-1,
  });

  // New page document clears client-side router cache; the menu's Link has
  // prefetch=false. Offline navigation must retain the current document and show
  // the shell's transport alert rather than a failed browser document.
  await page.goto(appOrigin+"/",{waitUntil:"networkidle",timeout:45000});
  const offlineLink=await openRuns();
  await context.setOffline(true);offline=true;
  await page.waitForFunction(()=>navigator.onLine===false);
  await offlineLink.click({timeout:10000});
  assert.equal(new URL(page.url()).pathname,"/","offline navigation must preserve the current document");
  const transportError=page.locator(".consoleRouteError[role='alert']");
  await transportError.waitFor({state:"visible",timeout:20000});
  await transportError.getByRole("button",{name:"Tentar novamente",exact:true})
   .waitFor({state:"visible",timeout:10000});
  await context.setOffline(false);offline=false;
  await page.waitForFunction(()=>navigator.onLine===true);
  await Promise.all([
   page.waitForResponse(r=>new URL(r.url()).origin===appOrigin&&new URL(r.url()).pathname==="/runs"&&r.request().method()==="GET"&&r.ok()),
   transportError.getByRole("button",{name:"Tentar novamente",exact:true}).click(),
  ]);
  await page.getByRole("heading",{name:"Execuções",exact:true})
   .waitFor({state:"visible",timeout:30000});
  assert.equal(new URL(page.url()).pathname,"/runs");
  assert.deepEqual(mutating,[],"B3 client loading/offline check must not mutate first-party state");
  assert.deepEqual(pageErrors,[],"B3 real client loading/offline/recovery must have no page errors");
 }finally{
  if(offline)await context.setOffline(false).catch(()=>{});
  if(cdp)await cdp.detach().catch(()=>{});
  await context.close();
 }
});

test("B3: real Next project detail hydration and command identity are stable across reloads",async()=>{
 const context=await browser.newContext({
  viewport:{width:1280,height:900},locale:"pt-BR",timezoneId:"America/Sao_Paulo",
 });
 await context.addCookies([{name:"factory_access_token",value:AUTH_TOKEN,url:appOrigin}]);
 const page=await context.newPage();
 const errors=[];
 page.on("pageerror",err=>errors.push(/#418/.test(String(err))?"react_418":"runtime_page_error"));
 page.on("console",msg=>{
  if(msg.type()==="error")errors.push(/#418|hydration/i.test(msg.text())?"react_418":"runtime_console_error");
 });
 try{
  await context.route("**/api/human-attention",async route=>
    route.fulfill({status:200,contentType:"application/json",
      body:JSON.stringify({status:"ok",count:0,pendingHumanGateCount:0,pendingIntegrationActionCount:0,projects:[]})}));
  for(let index=0;index<4;index++){
   const response=await page.goto(appOrigin+"/projects/ai-product-factory",{
    waitUntil:"networkidle",timeout:45000});
   assert.equal(response?.status(),200);
   assert.equal(await page.locator("h1.title").innerText(),"AI Product Factory");
   const pause=page.getByRole("button",{name:"Pausar",exact:true});
   assert.equal(await pause.count(),1,"real running control must render submit form");
   const control=pause.locator("xpath=ancestor::form");
   const commandId=control.locator('input[name="command_id"]');
   assert.equal(await commandId.count(),1);
   assert.equal(await commandId.inputValue(),"","SSR must never emit a random key");
   assert.deepEqual(errors,[],"project detail hydration should not produce page errors");
  }
  // Prevent every server-action POST before the React submit dispatcher.
  // Only the browser's id generation is exercised, not the API or real DB.
  await page.evaluate(()=>{
   const button=[...document.querySelectorAll("button")].find(b=>b.textContent?.trim()==="Pausar");
   if(!button)throw Error("fixture_pause_control_missing");
   const form=button.closest("form");
   if(!form)throw Error("fixture_form_missing");
   form.addEventListener("submit",event=>event.preventDefault(),true);
  });
  const pause=page.getByRole("button",{name:"Pausar",exact:true});
  const field=pause.locator("xpath=ancestor::form").locator('input[name="command_id"]');
  await pause.click();
  const first=await field.inputValue();
  assert.match(first,/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i);
  await pause.click();
  assert.equal(await field.inputValue(),first,"same submission intent reuses idempotency key");
  // The local fixture intercepts every form submit before any real mutation.
  await field.evaluate(el=>{el.value="";});
  await pause.focus();
  await pause.press("Enter");
  assert.match(await field.inputValue(),/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i,
    "keyboard submits require an idempotency key");
  await field.evaluate(el=>{el.value="";});
  await field.evaluate(el=>el.closest("form").requestSubmit());
  assert.match(await field.inputValue(),/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i,
    "requestSubmit must create an idempotency key");
  assert.deepEqual(errors,[],"no project-detail browser errors after real client submits");
 }finally{await context.close();}
});

test("B2: expired token refresh reaches same-request Server Components without unauthorized redirect",async()=>{
 const context=await browser.newContext({viewport:{width:1280,height:900}});
 await context.addCookies([
  {name:"factory_access_token",value:EXPIRED_TOKEN,url:appOrigin},
  {name:"factory_refresh_token",value:REFRESH_TOKEN,url:appOrigin},
 ]);
 // The refresh occurs server-side via the strict local auth fixture.
 const beforeCount=refreshCalls;
 const page=await context.newPage();
 const errors=[];
 page.on("pageerror",()=>errors.push("pageerror"));
 try{
  const response=await page.goto(appOrigin+"/configuration",{waitUntil:"domcontentloaded",timeout:45000});
  assert.equal(response?.status(),200);
  assert.equal(new URL(page.url()).pathname,"/configuration");
  assert.equal(await page.locator("h1.title").innerText(),"Configuração");
  assert.ok(refreshCalls>beforeCount,"middleware must renew expired access");
  // Production cookies are Secure; Chromium intentionally does not persist
  // Secure Set-Cookie on this isolated plain-HTTP origin. Verify the server
  // emitted the renewed cookie instead of weakening production cookie flags.
  const setCookies=(await response.headersArray()).filter(h=>h.name.toLowerCase()==="set-cookie").map(h=>h.value);
  assert.ok(setCookies.some(v=>v.startsWith("factory_access_token=")&&v.includes(FRESH_TOKEN)&&/;\s*secure/i.test(v)),
    "middleware must emit the fresh Secure access cookie");
  assert.deepEqual(errors,[]);
 }finally{await context.close();}
});

test("B3: actual React shell exposes loading, pending, unavailable, retry, cleared and malformed states",async()=>{
 const context=await browser.newContext({viewport:{width:1280,height:900},locale:"pt-BR"});
 await context.addCookies([{name:"factory_access_token",value:AUTH_TOKEN,url:appOrigin}]);
 let firstRoute=null,mode="pending",observations=0,mutations=0;
 const pageErrors=[];
 await context.route("**/*",async route=>{
   const req=route.request(),u=new URL(req.url());
   if(u.origin!==appOrigin || req.method()!=="GET"){
     mutations++;violations.push("b3_state_mutation_or_external_origin");
     await route.abort("blockedbyclient");return;
   }
   if(u.pathname!=="/api/human-attention"){await route.continue();return;}
   observations++;
   if(firstRoute===null&&observations===1){firstRoute=route;return;}
   const cases={
     pending:{status:200,body:{status:"ok",count:2,pendingHumanGateCount:2,pendingIntegrationActionCount:0,projects:[]}},
     unavailable:{status:503,body:{status:"unavailable"}},
     cleared:{status:200,body:{status:"ok",count:0,pendingHumanGateCount:0,pendingIntegrationActionCount:0,projects:[]}},
     malformed:{status:200,body:{status:"ok",count:-1,pendingHumanGateCount:0,pendingIntegrationActionCount:0,projects:[]}},
   };
   const res=cases[mode];
   assert.ok(res,"unexpected B3 control state");
   await route.fulfill({status:res.status,contentType:"application/json",
     headers:{"Cache-Control":"no-store"},body:JSON.stringify(res.body)});
 });
 const page=await context.newPage();
 page.on("pageerror",()=>pageErrors.push("pageerror"));
 try{
   const response=await page.goto(appOrigin+"/configuration",{waitUntil:"domcontentloaded",timeout:45000});
   assert.equal(response?.status(),200);
   await page.locator(".topbarAttention.loading").waitFor({state:"visible",timeout:15000});
   assert.equal(await page.locator(".topbarAttention.loading").innerText(),"Carregando aprovações…");
   await page.waitForFunction(()=>document.querySelector("nav.sidebarNav")!==null);
   for(let i=0;i<60&&!firstRoute;i++)await new Promise(res=>setTimeout(res,50));
   assert.ok(firstRoute,"one real browser GET must be pending during loading");
   await firstRoute.fulfill({status:200,contentType:"application/json",
     body:JSON.stringify({status:"ok",count:2,pendingHumanGateCount:2,pendingIntegrationActionCount:0,projects:[]})});
   firstRoute=null;
   try{
     await page.waitForFunction(()=>
       document.querySelector('a.topbarAttention.active[href="/gates"]')?.textContent?.trim()==="2 decisões pendentes"&&
       document.querySelector(".desktopSidebarContent .humanAttentionCount")?.textContent?.trim()==="2",
       null,{timeout:10000});
   }catch{
     // Fixed enums only. Never retain page HTML, response bodies, selectors,
     // credentials, identifiers, text or URLs from real authenticated runs.
     const rendered=await page.evaluate(()=>{
       const loading=!!document.querySelector(".topbarAttention.loading");
       const unavailable=!!document.querySelector(".topbarAttentionRecovery");
       const pending=!!document.querySelector('a.topbarAttention.active[href="/gates"]');
       const count=!!document.querySelector(".desktopSidebarContent .humanAttentionCount");
       return {loading,unavailable,pending,count};
     });
     throw Error("B3_REAL_UI_PENDING_MISMATCH:"+JSON.stringify({
       ...rendered,apiRequestClass:observations===1?"single":"multiple",
       pageErrors:pageErrors.length,
     }));
   }
   mode="unavailable";
   await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
   await page.getByRole("button",{name:"Tentar novamente"}).waitFor({state:"visible",timeout:15000});
   assert.equal(await page.locator(".topbarAttentionRecovery [role=status]").innerText(),
     "Aprovações indisponíveis");
   assert.equal(await page.locator(".desktopSidebarContent .humanAttentionCount").count(),0);
   mode="cleared";
   await page.getByRole("button",{name:"Tentar novamente"}).click();
   await page.waitForFunction(()=>
     document.querySelector(".visuallyHiddenStatus[role=status]")?.textContent?.trim()==="Nenhuma aprovação pendente" &&
     !document.querySelector(".desktopSidebarContent .humanAttentionCount"),null,{timeout:20000});
   mode="malformed";
   await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
   await page.getByRole("button",{name:"Tentar novamente"}).waitFor({state:"visible",timeout:15000});
   assert.equal(pageErrors.length,0,"all state transitions must preserve genuine React integrity");
   assert.equal(mutations,0,"all B3 controls must remain GET-only");
   assert.ok(observations>=4);
 }finally{
   if(firstRoute)await firstRoute.fulfill({status:200,contentType:"application/json",
     body:JSON.stringify({status:"ok",count:0,pendingHumanGateCount:0,pendingIntegrationActionCount:0,projects:[]})}).catch(()=>{});
   await context.close();
 }
});

test("B3: stale attention request cannot overwrite a newer successful operator snapshot",async()=>{
 const context=await browser.newContext({viewport:{width:1280,height:900}});
 await context.addCookies([{name:"factory_access_token",value:AUTH_TOKEN,url:appOrigin}]);
 let calls=0;
 let pending=null;
 const violationsBefore=violations.length;
 await context.route("**/*",async route=>{
  const req=route.request(),url=new URL(req.url());
  if(url.origin!==appOrigin||req.method()!=="GET"){
   violations.push("browser_mutation_or_external_origin");
   await route.abort("blockedbyclient");return;
  }
  if(url.pathname==="/api/human-attention"){
   calls++;
   if(calls===1){pending=route;return;}
   await route.fulfill({status:200,contentType:"application/json",
    body:JSON.stringify({status:"ok",count:2,pendingHumanGateCount:2,pendingIntegrationActionCount:0,projects:[]})});return;
  }
  await route.continue();
 });
 const page=await context.newPage();
 const errors=[];
 page.on("pageerror",()=>errors.push("pageerror"));
 try{
  const response=await page.goto(appOrigin+"/configuration",{waitUntil:"domcontentloaded",timeout:45000});
  assert.equal(response?.status(),200);
  await page.waitForFunction(()=>document.querySelector("h1.title")?.textContent==="Configuração");
  await page.waitForFunction(()=>document.querySelector("a.skipToMain")!==null);
  // First request must be pending; the second event must commit newer data.
  await page.waitForFunction(()=>document.querySelector("nav.sidebarNav")!==null);
  for(let i=0;i<100&&calls<1;i++)await new Promise(r=>setTimeout(r,50));
  assert.equal(calls,1,"initial snapshot should be pending");
  await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
  await page.waitForFunction(()=>document.querySelector(".desktopSidebarContent .humanAttentionCount")?.textContent?.trim()==="2",null,{timeout:15000});
  await pending.fulfill({status:200,contentType:"application/json",
   body:JSON.stringify({status:"ok",count:0,pendingHumanGateCount:0,pendingIntegrationActionCount:0,projects:[]})});
  pending=null;
  await page.waitForTimeout(150);
  assert.equal(await page.locator(".desktopSidebarContent .humanAttentionCount").innerText(),"2");
  assert.deepEqual(errors,[]);
  assert.equal(violations.length,violationsBefore);
 }finally{
  if(pending)await pending.fulfill({status:200,contentType:"application/json",
   body:JSON.stringify({status:"ok",count:0,pendingHumanGateCount:0,pendingIntegrationActionCount:0,projects:[]})}).catch(()=>{});
  await context.close();
 }
});

test("B2: expired token without refresh stays denied, never accesses protected Console",async()=>{
 const context=await browser.newContext({viewport:{width:1280,height:900}});
 await context.addCookies([{name:"factory_access_token",value:EXPIRED_TOKEN,url:appOrigin}]);
 const page=await context.newPage();
 const count=refreshCalls;
 try{
  const response=await page.goto(appOrigin+"/configuration",{waitUntil:"networkidle",timeout:45000});
  assert.equal(response?.status(),200,"safe login destination");
  assert.equal(new URL(page.url()).pathname,"/login");
  assert.equal(await page.locator("h1.title").innerText(),"Entrar na Factory");
  assert.equal(await page.locator("#orcamento").count(),0);
  assert.equal(refreshCalls,count,"no refresh credential means no refresh call");
 }finally{await context.close();}
});

test("B2: public login prefix never bypasses authentication middleware",async()=>{
 const context=await browser.newContext({viewport:{width:1280,height:900}});
 const page=await context.newPage();
 try{
  const response=await page.goto(appOrigin+"/login-unprotected-canary",{
   waitUntil:"networkidle",timeout:45000});
  assert.equal(response?.status(),200);
  const u=new URL(page.url());
  assert.equal(u.pathname,"/login");
  assert.equal(u.searchParams.get("next"),"/login-unprotected-canary");
  assert.equal(await page.locator("h1.title").innerText(),"Entrar na Factory");
 }finally{await context.close();}
});

test("B2/B3: real authenticated intake advances to review without a server action or backend mutation",async()=>{
 const context=await browser.newContext({viewport:{width:1280,height:900}});
 await context.addCookies([{name:"factory_access_token",value:AUTH_TOKEN,url:appOrigin}]);
 const page=await context.newPage();
 const blocked=[];
 await context.route("**/*",async route=>{
  const request=route.request(),url=new URL(request.url());
  if(url.origin!==appOrigin||request.method()!=="GET"){
   blocked.push(request.method()+":"+url.pathname);
   await route.abort("blockedbyclient");return;
  }
  if(url.pathname==="/api/human-attention"){
   await route.fulfill({status:200,contentType:"application/json",body:JSON.stringify({status:"ok",count:0,pendingHumanGateCount:0,pendingIntegrationActionCount:0,projects:[]})});return;
  }
  await route.continue();
 });
 try{
  const response=await page.goto(appOrigin+"/projects/new",{waitUntil:"networkidle",timeout:45000});
  assert.equal(response?.status(),200);
  await page.locator('input[name="name"]').fill("Offline intake regression");
  await page.locator('textarea[name="summary"]').fill("Verify review without privileged storage access");
  await page.getByRole("button",{name:"Revisar e iniciar Descoberta"}).click();
  await page.waitForURL(url=>url.pathname==="/projects/new/review"&&url.searchParams.has("intake"),{timeout:15000});
  assert.ok(await page.getByText("Offline intake regression",{exact:true}).count());
  assert.deepEqual(blocked,[],"review navigation must not POST or contact external services");
  await page.getByRole("link",{name:"Editar"}).click();
  await page.waitForURL(url=>url.pathname==="/projects/new"&&url.searchParams.has("intake"),{timeout:15000});
  assert.equal(await page.locator('input[name="name"]').inputValue(),"Offline intake regression");
 }finally{await context.close();}
});

test("B3: login and unauthorized routes never poll privileged attention API",async()=>{
 const context=await browser.newContext({viewport:{width:1280,height:900}});
 const page=await context.newPage();
 const requests=[];
 await context.route("**/api/human-attention",async route=>{
  requests.push(route.request().url());
  await route.fulfill({status:503,contentType:"application/json",body:'{"status":"unavailable"}'});
 });
 try{
  for(const route of ["/login","/unauthorized"]){
   const response=await page.goto(appOrigin+route,{waitUntil:"networkidle",timeout:45000});
   assert.equal(response?.status(),200);
   assert.equal(new URL(page.url()).pathname,route);
   assert.equal(requests.length,0,"auth-only route must not fetch operator attention");
   assert.equal(await page.locator(".topbarAttention").count(),0);
  }
 }finally{await context.close();}
});


test("B3: the real /runs sidebar color-contrast is determinable in an isolated Chromium + axe-core",async()=>{
 // The browser executes actual Next/React CSS/layout and the same axe family,
 // with only fabricated local backend records. NO operator or production data.
 const context=await browser.newContext({viewport:{width:1296,height:900},locale:"pt-BR"});
 await context.addCookies([{name:"factory_access_token",value:AUTH_TOKEN,url:appOrigin}]);
 const page=await context.newPage();
 try{
  await context.route("**/api/human-attention",async route=>
   route.fulfill({status:200,contentType:"application/json",
    body:JSON.stringify({status:"ok",count:0,pendingHumanGateCount:0,pendingIntegrationActionCount:0,projects:[]})}));
  const response=await page.goto(appOrigin+"/runs",{waitUntil:"networkidle",timeout:45000});
  assert.equal(response?.status(),200,"isolated real /runs must load");
  assert.equal(new URL(page.url()).pathname,"/runs");
  assert.equal(await page.locator("h1.title").innerText(),"Execuções");
  assert.equal(await page.locator(".desktopSidebarContent .navAdvanced[open]").count(),1);
  await page.addScriptTag({path:path.join(consoleDir,"node_modules","axe-core","axe.min.js")});
  const scan=()=>page.evaluate(async()=>{
    const root=document.querySelector(".desktopSidebarContent .sidebarNav");
    if(!root)throw Error("sidebar_nav_missing");
    const r=await window.axe.run(root,{runOnly:{type:"rule",values:["color-contrast"]}});
    const known=new Set(["/","/projects","/gates","/runs","/queue","/agents","/orchestration",
      "/evals","/deployments","/usage","/audit","/configuration","/admin/operators"]);
    const reasonNames=new Set(["bgOverlap","elmPartiallyObscured","elmPartiallyObscuring",
     "outsideViewport","pseudoContent","bgImage","bgGradient","shortTextContent","nonBmp","equalRatio"]);
    const navRect=root.getBoundingClientRect();
    const findings=r.incomplete.flatMap(rule=>(rule.nodes||[]).slice(0,15).map(node=>{
      let element=null;
      for(const selector of Array.isArray(node.target)?node.target:[]){
        try{element=document.querySelector(selector);if(element)break}catch{}
      }
      const anchor=element?.closest("a"),href=anchor?.getAttribute("href")||"";
      const rect=element?.getBoundingClientRect();
      return {rule:rule.id,link:known.has(href)?href:"unclassified",
       checks:["any","all","none"].flatMap(key=>node[key]||[]).map(check=>({
        id:check.id,
        reason:reasonNames.has(check.data?.messageKey)?check.data.messageKey:
          reasonNames.has(check.data?.reason)?check.data.reason:"unknown"})),
       elementRect:rect?{top:Math.round(rect.top),bottom:Math.round(rect.bottom)}:null};
    }));
    return {incomplete:r.incomplete.reduce((sum,rule)=>sum+rule.nodes.length,0),
      violations:r.violations.reduce((sum,rule)=>sum+rule.nodes.length,0),
      navRect:{top:Math.round(navRect.top),bottom:Math.round(navRect.bottom)},
      navScroll:{height:root.clientHeight,content:root.scrollHeight},
      findings};
  });
  // Only fixed /runs, static nav routes, bounds and enum reason codes leave
  // the browser; HTML, selectors, text, private IDs and tokens never do.
  // Regression from the trusted run #78 and the isolated axe reproduction.
  // Actual product stylesheet (no runtime override) must paint all nav labels
  // with a single scrollable sidebar instead of nested clipping.
  const model=await page.evaluate(()=>{
    const outer=document.querySelector(".sidebar");
    const nav=document.querySelector(".desktopSidebarContent .sidebarNav");
    return {outer:getComputedStyle(outer).overflowY,inner:getComputedStyle(nav).overflowY,
      innerClient:nav.clientHeight,innerScroll:nav.scrollHeight};
  });
  assert.equal(model.outer,"auto","Sidebar itself must scroll on desktop");
  assert.equal(model.inner,"visible","Nested sidebarNav must not clip the operator link");
  assert.equal(model.innerClient,model.innerScroll,"Navigation text must have no clipped internal overflow");
  const result=await scan();
  assert.equal(result.violations,0,
    "Real isolated sidebar cannot have WCAG contrast violations: "+JSON.stringify(result));
  assert.equal(result.incomplete,0,
    "Real isolated sidebar must have zero axe inconclusive nodes: "+JSON.stringify(result));
  const last=page.locator('.desktopSidebarContent a[href="/admin/operators"]');
  await last.focus();
  const visible=await page.evaluate(()=>{
    const outer=document.querySelector(".sidebar").getBoundingClientRect();
    const link=document.querySelector('.desktopSidebarContent a[href="/admin/operators"]').getBoundingClientRect();
    return {inside:link.top>=outer.top&&link.bottom<=outer.bottom,linkHeight:link.height};
  });
  assert.ok(visible.inside,"Keyboard focus must scroll operator navigation link fully into view");
  assert.ok(visible.linkHeight>=42,"Operator link must preserve minimum target height");
 }finally{await context.close();}
});


test("B3 #79: full six-agent cards keep lengthy model policies nonoverlapping and WCAG contrast decidable",async()=>{
 const context=await browser.newContext({viewport:{width:1296,height:900},locale:"pt-BR"});
 await context.addCookies([{name:"factory_access_token",value:AUTH_TOKEN,url:appOrigin}]);
 const page=await context.newPage();
 try{
  await context.route("**/api/human-attention",async route=>
   route.fulfill({status:200,contentType:"application/json",body:JSON.stringify({status:"ok",count:0,pendingHumanGateCount:0,pendingIntegrationActionCount:0,projects:[]})}));
  const response=await page.goto(appOrigin+"/agents",{waitUntil:"networkidle",timeout:45000});
  assert.equal(response?.status(),200);
  assert.equal(await page.locator("h1.title").innerText(),"Agentes da Factory");
  assert.equal(await page.locator("article.card .agentPolicyRow").count(),6,"Six synthetic agent cards must render");
  const rows=await page.locator("article.card .agentPolicyRow").evaluateAll(items=>items.map(row=>{
   const [label,value]=[...row.querySelectorAll(":scope > span")];
   const a=label.getBoundingClientRect(),b=value.getBoundingClientRect();
   const card=row.closest("article.card").getBoundingClientRect();
   return {labelBottom:Math.round(a.bottom),valueTop:Math.round(b.top),
     valueLeft:Math.round(b.left),valueRight:Math.round(b.right),
     cardLeft:Math.round(card.left),cardRight:Math.round(card.right),
     overflow:row.scrollWidth>row.clientWidth+1};
  }));
  for(const row of rows){
   assert.ok(row.labelBottom<=row.valueTop+1,"Model-policy value must not paint over its label");
   assert.ok(row.valueLeft>=row.cardLeft-1&&row.valueRight<=row.cardRight+1,"Model policy text must stay inside its card");
   assert.equal(row.overflow,false,"No policy row horizontal overflow");
  }
  await page.addScriptTag({path:path.join(consoleDir,"node_modules","axe-core","axe.min.js")});
  const result=await page.evaluate(async()=>{
   const report=await window.axe.run(document,{runOnly:{type:"rule",values:["color-contrast"]}});
   return {violations:report.violations.map(r=>({id:r.id,nodes:r.nodes.length})),
     incomplete:report.incomplete.map(r=>({id:r.id,nodes:r.nodes.length}))};
  });
  assert.deepEqual(result,{violations:[],incomplete:[]},
   "Actual Chromium axe must determine all contrast with six populated cards");
 }finally{await context.close();}
});

test("B3: sweep the complete Console surface inventory with actual axe on inert desktop/mobile DOM",async()=>{
  // This regression exercises real Next/React-rendered paths and backgrounds
  // BEFORE the costly, trusted 44-scan authenticated Preview run. All Supabase
  // responses are local fake GET inventories; this is not certification.
  const {CONSOLE_ROUTES}=await import(path.join(root,"scripts","console_surface_coverage_contract.mjs"));
  assert.equal(CONSOLE_ROUTES.length,14,"Use exact production surface contract, not a cherry-picked subset");
  const context=await browser.newContext({viewport:{width:1296,height:900},locale:"pt-BR"});
  await context.addCookies([{name:"factory_access_token",value:AUTH_TOKEN,url:appOrigin}]);
  const page=await context.newPage();
  const results=[];
  const tags=["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"];
  const ruleSummaries=items=>items.map(item=>({rule:item.id,nodes:item.nodes.length}));
  try{
    await context.route("**/api/human-attention",async route=>
      route.fulfill({status:200,contentType:"application/json",
        body:JSON.stringify({status:"ok",count:0,pendingHumanGateCount:0,pendingIntegrationActionCount:0,projects:[]})}));
    const scan=async(name,mode)=>{
      await page.addScriptTag({path:path.join(consoleDir,"node_modules","axe-core","axe.min.js")});
      const diagnostic=["overview:mobile","overview:mobile-menu","new-project:desktop",
        "runs:mobile-menu","run-detail:desktop","deployments:desktop",
        "project-detail:detail-mobile","configuration:mobile","configuration:mobile-menu"].includes(name+":"+mode);
      const found=await page.evaluate(async ({tags,diagnostic})=>{
        const report=await window.axe.run(document,{runOnly:{type:"tag",values:tags}});
        const getNodes=(rule)=>({rule:rule.id,nodes:rule.nodes.length,
          samples:diagnostic?rule.nodes.slice(0,4).map(node=>{
            let el=null;
            for(const selector of Array.isArray(node.target)?node.target:[]){
              try{el=document.querySelector(selector);if(el)break}catch{}
            }
            const elements=[];
            for(let x=el;x&&elements.length<4;x=x.parentElement){
              const style=getComputedStyle(x);
              elements.push({
                tag:x.tagName.toLowerCase(),
                classes:[...x.classList].filter(c=>/^[a-zA-Z][a-zA-Z0-9_-]{0,50}$/.test(c)).slice(0,4),
                color:style.color,background:style.backgroundColor,
                overflowY:style.overflowY,
                position:style.position,
                top:Math.round(x.getBoundingClientRect().top),
                bottom:Math.round(x.getBoundingClientRect().bottom)
              });
            }
            return {tree:elements,checks:["any","all","none"].flatMap(key=>node[key]||[]).map(check=>({
              id:check.id,
              reason:typeof check.data?.messageKey==="string"&&
                /^[a-zA-Z]+$/.test(check.data.messageKey)?check.data.messageKey:"unknown",
              ratio:Number.isFinite(check.data?.contrastRatio)?
                Math.round(check.data.contrastRatio*100)/100:null
            }))};
          }):[]});
        return {incomplete:report.incomplete.map(getNodes),
          violations:report.violations.map(getNodes)};
      },{tags,diagnostic});
      results.push({route:name,mode,...found});
    };
    for(const route of CONSOLE_ROUTES){
      for(const width of [route.width,390]){
        await page.setViewportSize({width,height:width===390?844:900});
        const response=await page.goto(appOrigin+route.path,{waitUntil:"networkidle",timeout:45000});
        assert.equal(response?.status(),200,"read-only fixture route unavailable: "+route.name+" width="+width);
        assert.equal(new URL(page.url()).pathname,route.path,"unexpected public login redirect: "+route.name);
        assert.equal(await page.locator("h1.title").count(),1,
          "real protected screen must render a title: "+route.name);
        if(route.name==="overview"){
          assert.equal(await page.locator(".homeFocus").count(),0,"generic next-step banner must not duplicate the project grid");
          assert.equal(await page.getByText("Onde começar",{exact:true}).count(),0);
          assert.equal(await page.getByText("Escolha um produto para acompanhar",{exact:true}).count(),0);
          assert.equal(await page.locator("section.factoryCertification + section.homeProjects").count(),1,"project grid must immediately follow certification when no human decision is needed");
          const summary=page.locator("section.homeSummary");
          for(const [label,count] of [["Projetos em acompanhamento","1"],["Execuções com reserva vigente","0"],["Decisões humanas pendentes","0"],["Tarefas a reconciliar","0"]]){
            const item=summary.locator(".homeSummaryItem").filter({hasText:label});
            assert.equal(await item.count(),1,"portfolio metric missing: "+label);
            assert.equal(await item.locator("strong").innerText(),count,"portfolio metric inconsistent: "+label);
          }
          const project=page.locator(".homeProjectCard").filter({hasText:"AI Product Factory"});
          assert.equal(await project.count(),1,"real portfolio card missing");
          assert.equal(await project.locator(".homeControlLabel").innerText(),"Sem execução ativa");
          assert.equal(await page.locator(".homeAttention .attentionCard.danger").count(),0);
        }
        await scan(route.name,width===390?"mobile":"desktop");
        if(width===390){
          const menu=page.locator(".mobileNav > summary");
          assert.equal(await menu.count(),1,"mobile disclosure absent: "+route.name);
          await menu.click();
          assert.equal(await page.locator(".mobileNav[open]").count(),1);
          await scan(route.name,"mobile-menu");
        }
      }
    }
    // The canonical project detail is a separate real route in the official
    // authenticated coverage contract. This fixture uses the synthetic
    // existing project record and does not perform a real mutation.
    for(const width of [1296,390]){
      await page.setViewportSize({width,height:width===390?844:900});
      const response=await page.goto(appOrigin+"/projects/ai-product-factory",{waitUntil:"networkidle",timeout:45000});
      assert.equal(response?.status(),200,"synthetic project detail unavailable");
      const region=page.getByRole("region",{name:"Controle de execução do projeto"});
      const {validateProjectLifecycleReadOnly}=await import("./project_control_readonly_contract.mjs");
      const observe=async()=>validateProjectLifecycleReadOnly({
        heading:await region.locator("strong").first().innerText(),
        expectedProjectKey:"ai-product-factory",
        controlState:await region.getAttribute("data-control-state"),
        workObservation:await region.getAttribute("data-work-observation"),
        recoveryEligibility:await region.getAttribute("data-recovery-eligibility"),
        forms:await region.locator("form").evaluateAll(nodes=>nodes.map(form=>({
          command:form.querySelector('input[name="command"]')?.value,
          version:form.querySelector('input[name="version"]')?.value,
          projectKey:form.querySelector('input[name="project_key"]')?.value,
          commandId:form.querySelector('input[name="command_id"]')?.value,
          label:form.querySelector('button[type="submit"]')?.textContent?.trim(),
        }))),
      });
      const idle=await observe();
      assert.equal(idle.stateLabel,"Sem execução ativa");
      assert.deepEqual(idle.availableCommands,["pause","stop"]);
      if(width===390){
        const geometry=await page.evaluate(()=>{
          const nav=document.querySelector("nav.mobileQuickNav");
          const sidebar=document.querySelector(".sidebar");
          const workspace=document.querySelector(".workspace");
          const n=nav.getBoundingClientRect(),s=sidebar.getBoundingClientRect(),w=workspace.getBoundingClientRect();
          return {position:getComputedStyle(nav).position,navAfterHeader:n.top>=s.bottom-1,
            workspaceAfterNav:w.top>=n.bottom-1,links:nav.querySelectorAll("a").length};
        });
        assert.deepEqual(geometry,{position:"static",navAfterHeader:true,workspaceAfterNav:true,links:3},
          "Mobile navigation must not paint over project text or controls");
      }
      await scan("project-detail",width===390?"detail-mobile":"detail-desktop");
      // Inspect the real rendered controls without submitting a command.
      fixtureRecoveryEligible=true;
      try{
        await page.reload({waitUntil:"networkidle",timeout:45000});
        const eligible=await observe();
        assert.equal(eligible.recoveryEligibility,"eligible");
        assert.equal(eligible.stateLabel,"Desenvolvimento interrompido");
        assert.deepEqual(eligible.availableCommands,["pause","restart","stop"]);
        await page.addScriptTag({path:path.join(consoleDir,"node_modules","axe-core","axe.min.js")});
        const eligibleAudit=await page.evaluate(async(tags)=>{
          const report=await window.axe.run(document,{runOnly:{type:"tag",values:tags}});
          return {violations:report.violations.map(r=>r.id),incomplete:report.incomplete.map(r=>r.id)};
        },tags);
        assert.deepEqual(eligibleAudit,{violations:[],incomplete:[]},"Recovery eligibility must remain accessible");
        fixtureRecoveryEligible=false;
        fixtureRecoveryReceipt={status:"queued",kind:"journey_planning_checkpoint",historical:false,reason:null,production_release_authorized:false};
        await page.reload({waitUntil:"networkidle",timeout:45000});
        const pending=await observe();
        assert.equal(pending.recoveryEligibility,"not_eligible");
        assert.deepEqual(pending.availableCommands,["pause","stop"]);
        assert.match(await page.locator('[data-recovery-receipt="queued"]').innerText(),/ainda não assumida/);
        fixtureRecoveryReceipt={status:"blocked",kind:"journey_planning_checkpoint",historical:true,reason:"recovery_epoch_inactive",production_release_authorized:false};
        await page.reload({waitUntil:"networkidle",timeout:45000});
        assert.match(await page.locator('[data-recovery-receipt="blocked"]').innerText(),/Histórico de retomada/);
        await page.addScriptTag({path:path.join(consoleDir,"node_modules","axe-core","axe.min.js")});
        const blockedAudit=await page.evaluate(async(tags)=>{
          const report=await window.axe.run(document,{runOnly:{type:"tag",values:tags}});
          return {violations:report.violations.map(r=>r.id),incomplete:report.incomplete.map(r=>r.id)};
        },tags);
        assert.deepEqual(blockedAudit,{violations:[],incomplete:[]},"Historical blocked recovery must remain accessible");
      }finally{fixtureRecoveryEligible=false;fixtureRecoveryReceipt=null;}
    }
    // The former empty project-detail fixture never painted the production
    // failure: a long reason in an auto grid column reduced the task title
    // to 0px at 390px. Exercise the real page with actual nonempty rows.
    fixturePendingWork=true;
    try{
      for(const width of [1296,768,390,320]){
        await page.setViewportSize({width,height:844});
        const response=await page.goto(appOrigin+"/projects/ai-product-factory",{waitUntil:"networkidle",timeout:45000});
        assert.equal(response?.status(),200);
        const pending=page.locator("#technical-pendencies .compactRow");
        const attachments=page.locator("#latest-request .compactRow");
        assert.equal(await pending.count(),1,"Pending history must really render");
        assert.equal(await attachments.count(),1,"Finalized attachment must really render");
        assert.equal(await pending.locator("strong").innerText(),PENDING_TITLE);
        assert.match(await pending.innerText(),/Há uma tarefa sem encerramento confirmado/);
        assert.equal(await pending.getByRole("link",{name:"Ver execução"}).count(),1);
        assert.equal(await attachments.locator("strong").innerText(),ATTACHMENT_NAME);
        assert.equal(await attachments.getByRole("link",{name:"Baixar"}).count(),1);
        const geometry=await page.evaluate(()=>{
          const rows=[...document.querySelectorAll("#technical-pendencies .compactRow,#latest-request .compactRow")];
          return {viewport:innerWidth,scroll:document.documentElement.scrollWidth,rows:rows.map(row=>{
            const box=row.getBoundingClientRect(),title=row.querySelector("strong"),t=title.getBoundingClientRect();
            const range=document.createRange();range.selectNodeContents(title);
            const lines=[...range.getClientRects()];
            return {rowWidth:box.width,titleWidth:t.width,
              textContained:lines.length>0&&lines.every(r=>r.left>=t.left-2&&r.right<=t.right+2),
              childrenContained:[...row.children].every(child=>{
                const r=child.getBoundingClientRect();return r.left>=box.left-2&&r.right<=box.right+2;
              })};
          })};
        });
        assert.equal(geometry.rows.length,2);
        assert.ok(geometry.scroll<=width+2,JSON.stringify(geometry));
        for(const row of geometry.rows){
          assert.ok(row.titleWidth>=row.rowWidth*(width <= 860 ? .9 : .25),JSON.stringify(geometry));
          assert.ok(row.textContained&&row.childrenContained,JSON.stringify(geometry));
        }
        await page.addScriptTag({path:path.join(consoleDir,"node_modules","axe-core","axe.min.js")});
        const evidenceAudit=await page.evaluate(async(tags)=>{
          const report=await window.axe.run(document,{runOnly:{type:"tag",values:tags}});
          return {violations:report.violations.map(r=>r.id),incomplete:report.incomplete.map(r=>r.id)};
        },tags);
        if(evidenceAudit.incomplete.length)console.error("Nonempty evidence axe detail",JSON.stringify(await page.evaluate(async(tags)=>{
          const report=await window.axe.run(document,{runOnly:{type:"tag",values:tags}});
          return report.incomplete.map(rule=>({id:rule.id,nodes:rule.nodes.map(node=>({target:node.target,summary:node.failureSummary}))}));
        },tags)));
        assert.deepEqual(evidenceAudit,{violations:[],incomplete:[]},"Nonempty evidence at "+width+"px");
      }
    }finally{fixturePendingWork=false;}
    assert.equal(results.length,44,"Must exercise the same 44 surface/viewport modes as trusted audit");
    const problems=results.filter(x=>x.incomplete.length||x.violations.length);
    assert.deepEqual(problems,[],"Real Chromium/axe WCAG issues on inert fixture: "+JSON.stringify(problems));
  }finally{await context.close();}
});
