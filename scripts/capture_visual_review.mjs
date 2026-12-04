// Trusted Factory worker only. Input over stdin; no auth state or images
// in argv, logs, artifacts, stdout, or the candidate's repository.
import {chromium} from "playwright";
import {readFileSync} from "node:fs";
import {writeFile} from "node:fs/promises";
import {join} from "node:path";
import {collectReviewSurfaces} from "./product_experience_browser.mjs";
import {firstPartyPreviewHeaders} from "./preview_first_party_headers.mjs";

function assert(ok,reason){if(!ok)throw Error(reason);}
function stateFor(state,origin,authenticated){
 if(!authenticated){
  assert(state===null,"public_surface_has_session");
  return undefined;
 }
 assert(state && typeof state==="object" && Array.isArray(state.cookies) && Array.isArray(state.origins),"fixture_session_unavailable");
 const host=new URL(origin).hostname;
 assert(state.cookies.every(c=>c && c.domain===host && c.secure===true &&
  typeof c.name==="string" && typeof c.value==="string" && typeof c.path==="string"),"fixture_cookie_scope_invalid");
 assert(state.origins.every(o=>o && o.origin===origin && Array.isArray(o.localStorage)),"fixture_storage_scope_invalid");
 assert(state.cookies.length+state.origins.reduce((n,o)=>n+o.localStorage.length,0)>0,"fixture_session_empty");
 return state;
}
async function markerVisible(page,text){
 assert(typeof text==="string" && text.trim() && text.length<=160,"fixture_marker_invalid");
 const matches=page.getByText(text,{exact:true});
 const count=await matches.count();
 assert(count>0 && count<=20,"fixture_marker_not_found");
 for(let i=0;i<count;i++)if(await matches.nth(i).isVisible())return;
 throw Error("fixture_marker_not_visible");
}
async function main(){
 const raw=readFileSync(0,"utf8");
 assert(Buffer.byteLength(raw)<=2*1024*1024,"fixture_input_too_large");
 const input=JSON.parse(raw);
 const target=new URL(input.preview_url);
 assert(target.protocol==="https:" && /^[a-z0-9][a-z0-9-]*\.vercel\.app$/.test(target.hostname) &&
  !target.username&&!target.password&&!target.port&&!target.search&&!target.hash&&target.pathname==="/","fixture_preview_origin_invalid");
 assert(Array.isArray(input.surfaces) && input.surfaces.length>=1 && input.surfaces.length<=12,"fixture_inventory_invalid");
 assert(typeof input.fixture_marker==="string" && input.fixture_marker.length<=160,"fixture_marker_invalid");
 const origin=target.origin;
 const browser=await chromium.launch({headless:true,
  ...(process.env.FACTORY_BROWSER_EXECUTABLE_PATH?{executablePath:process.env.FACTORY_BROWSER_EXECUTABLE_PATH}:{})});
 let captures=[];
 try{
  for(const entry of input.surfaces){
   const {surface,session,state_marker,auth_marker}=entry;
   const storageState=stateFor(session,origin,surface.authenticated);
   const context=await browser.newContext({
    serviceWorkers:"block",acceptDownloads:false,...(storageState?{storageState}:{}),
   });
   let blocked=false,failed=false;
   try{
    // Strict isolation for fixture data: no third-party requests, no app
    // mutations. Apps requiring external resources need a reviewed fixture
    // adapter; never quietly weaken the boundary to pass a visual test.
    await context.route("**/*",async route=>{
     const req=route.request();
     let url;
     try{url=new URL(req.url());}catch{blocked=true;return route.abort();}
     if(url.origin!==origin || !["GET","HEAD","OPTIONS"].includes(req.method())){
      blocked=true;return route.abort();
     }
     return route.continue({headers:firstPartyPreviewHeaders({
      requestUrl:req.url(),previewOrigin:origin,
      trustedOidcToken:process.env.FACTORY_VERCEL_TRUSTED_OIDC_TOKEN||"",
      currentHeaders:req.headers(),
     })});
    });
    assert(typeof context.routeWebSocket==="function","fixture_websocket_isolation_unavailable");
    await context.routeWebSocket("**/*",ws=>{blocked=true;ws.close();});
    const page=await context.newPage();
    page.on("pageerror",()=>{failed=true;});
    page.on("console",msg=>{if(msg.type()==="error")failed=true;});
    page.on("response",resp=>{if(resp.status()>=400)failed=true;});
    page.on("download",()=>{failed=true;});
    await collectReviewSurfaces({page,previewOrigin:origin,surfaces:[surface],
     assertFixture:async(p,s)=>{
      assert(!blocked&&!failed,"fixture_browser_integrity_failed");
      await markerVisible(p,input.fixture_marker);
      await markerVisible(p,s.marker);
      await markerVisible(p,state_marker);
      if(s.authenticated)await markerVisible(p,auth_marker);
      else assert(auth_marker===null,"public_surface_auth_marker_invalid");
     },
     onCapture:async(row,png)=>{
      assert(!blocked&&!failed,"fixture_browser_integrity_failed");
      assert(png.length>0&&png.length<=4*1024*1024,"fixture_capture_size_invalid");
      const filename="capture-"+String(captures.length).padStart(3,"0")+".png";
      await writeFile(join(input.output_dir,filename),png,{flag:"wx",mode:0o600});
      captures.push({...row,filename});
     },
    });
    assert(!blocked&&!failed,"fixture_browser_integrity_failed");
   }finally{await context.close();}
  }
  process.stdout.write(JSON.stringify({status:"success",captures}));
 }finally{await browser.close();}
}
main().catch(()=>{process.stdout.write(JSON.stringify({status:"blocked",reason:"trusted_visual_capture_failed"}));process.exitCode=1;});
