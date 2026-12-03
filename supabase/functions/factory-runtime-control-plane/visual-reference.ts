// Exact trusted main runner only. No caller-supplied bucket, path or URL.
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const sha=/^[0-9a-f]{64}$/;
function denied(){return new Response('{"error":"visual_reference_denied"}',{status:403,headers:{"content-type":"application/json","cache-control":"no-store"}});}
async function bounded(response:Response,max:number):Promise<Uint8Array>{
  if(!response.body) throw new Error("empty response");
  const reader=response.body.getReader();
  const chunks:Uint8Array[]=[];let total=0;
  try{
    for(;;){
      const {value,done}=await reader.read();
      if(done)break;
      total+=value.length;
      if(total>max)throw new Error("response too large");
      chunks.push(value);
    }
    const out=new Uint8Array(total);let offset=0;
    for(const chunk of chunks){out.set(chunk,offset);offset+=chunk.length;}
    return out;
  }finally{await reader.cancel().catch(()=>{});}
}
export async function readVisualReference(req:Request,identity:Record<string,unknown>,origin:string,headers:Headers,transport:typeof fetch=fetch){
  try{
    const target=new URL(origin),url=new URL(req.url);
    if(identity.workflow_ref!=="leandrosilveiradepaula/ai-product-factory/.github/workflows/autonomous-runner.yml@refs/heads/main"
       ||identity.environment!=="openai-api"||req.method!=="POST"||url.search
       ||!["/functions/v1/factory-runtime-control-plane/visual-reference/read",
          "/factory-runtime-control-plane/visual-reference/read"].includes(url.pathname)
       ||target.protocol!=="https:"||!target.hostname.endsWith(".supabase.co")||target.origin!==origin)
      return denied();
    const raw=await bounded(new Response(req.body),2048);
    const body=JSON.parse(new TextDecoder().decode(raw));
    if(!body||typeof body!=="object"||Object.keys(body).sort().join(",")!=="attachment_id,claim_token,job_id"
       ||![body.job_id,body.claim_token,body.attachment_id].every(v=>typeof v==="string"&&uuid.test(v)))return denied();
    const rpc=()=>transport(origin+"/rest/v1/rpc/factory_authorize_visual_reference_read_v1",{
      method:"POST",headers,redirect:"error",body:JSON.stringify({p_job_id:body.job_id,p_token:body.claim_token,p_attachment_id:body.attachment_id})});
    const auth=await rpc();
    if(!auth.ok)return denied();
    const receipt=JSON.parse(new TextDecoder().decode(await bounded(auth,8192)));
    if(!receipt||receipt.attachment_id!==body.attachment_id||receipt.bucket!=="factory-project-files"
       ||typeof receipt.path!=="string"||!/^[A-Za-z0-9_./-]{1,512}$/.test(receipt.path)
       ||receipt.path.split("/").some((x:string)=>!x||x==="."||x==="..")
       ||typeof receipt.sha256!=="string"||!sha.test(receipt.sha256)
       ||!["image/png","image/jpeg","image/webp"].includes(receipt.media_type)
       ||!Number.isSafeInteger(receipt.size_bytes)||receipt.size_bytes<1||receipt.size_bytes>4194304)return denied();
    const objectPath=receipt.path.split("/").map(encodeURIComponent).join("/");
    const object=await transport(origin+"/storage/v1/object/"+receipt.bucket+"/"+objectPath,{
      method:"GET",headers,redirect:"error"});
    if(!object.ok)return denied();
    const bytes=await bounded(object,receipt.size_bytes);
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
    if(bytes.length!==receipt.size_bytes||digest!==receipt.sha256)return denied();
    const recheck=await rpc();
    if(!recheck.ok)return denied();
    const current=JSON.parse(new TextDecoder().decode(await bounded(recheck,8192)));
    if(Object.keys(receipt).some(k=>current?.[k]!==receipt[k]))return denied();
    return new Response(bytes,{status:200,headers:{"content-type":receipt.media_type,"cache-control":"no-store","x-content-type-options":"nosniff"}});
  }catch{return denied();}
}
