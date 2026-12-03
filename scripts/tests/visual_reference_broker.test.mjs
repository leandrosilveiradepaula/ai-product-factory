import test from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readVisualReference} from "../../supabase/functions/factory-runtime-control-plane/visual-reference.ts";
const origin="https://fixture.supabase.co";
const identity={workflow_ref:"leandrosilveiradepaula/ai-product-factory/.github/workflows/autonomous-runner.yml@refs/heads/main",environment:"openai-api"};
const uid=n=>"00000000-0000-0000-0000-"+String(n).padStart(12,"0");
const payload={job_id:uid(1),claim_token:uid(2),attachment_id:uid(3)};
const bytes=new Uint8Array([1,2,3,4]);
const receipt={attachment_id:uid(3),bucket:"factory-project-files",path:"fixture/reference.png",
 sha256:createHash("sha256").update(bytes).digest("hex"),media_type:"image/png",size_bytes:bytes.length};
function req(body=payload){return new Request(origin+"/functions/v1/factory-runtime-control-plane/visual-reference/read",{method:"POST",body:JSON.stringify(body)});}
test("exact bound reference read; check lease before and after bytes",async()=>{
 const calls=[];
 const response=await readVisualReference(req(),identity,origin,new Headers(),async(url,init)=>{
  calls.push({url,init});
  return url.includes("/rpc/")?Response.json(receipt):new Response(bytes);
 });
 assert.equal(response.status,200);assert.deepEqual(new Uint8Array(await response.arrayBuffer()),bytes);
 assert.equal(calls.length,3);assert.equal(calls[0].url,calls[2].url);
 assert.equal(calls[1].url,origin+"/storage/v1/object/factory-project-files/fixture/reference.png");
 assert.deepEqual(JSON.parse(calls[0].init.body),{p_job_id:uid(1),p_token:uid(2),p_attachment_id:uid(3)});
 assert.ok(calls.every(c=>c.init.redirect==="error"));
});
test("wrong workflow and caller supplied storage path denied before transport",async()=>{
 for(const [who,body] of [[{...identity,environment:"other"},payload],[identity,{...payload,path:"private.png"}]]){
  let n=0;
  const response=await readVisualReference(req(body),who,origin,new Headers(),()=>{n++;throw Error("unexpected transport");});
  assert.equal(response.status,403);assert.equal(n,0);
 }
});
test("denied metadata, changed object hash or revoked lease never returns pixels",async()=>{
 for(const mode of ["denied","wrong-path","wrong-hash","revoked"]){
  let n=0;
  const response=await readVisualReference(req(),identity,origin,new Headers(),async(url)=>{
   n++;
   if(mode==="denied"||mode==="revoked"&&n===3)return new Response("",{status:403});
   if(url.includes("/rpc/"))return Response.json(mode==="wrong-path"?{...receipt,path:"../secret"}:receipt);
   return new Response(mode==="wrong-hash"?new Uint8Array([0,2,3,4]):bytes);
  });
  assert.equal(response.status,403);assert.equal(n,mode==="denied"||mode==="wrong-path"?1:mode==="wrong-hash"?2:3);
 }
});
