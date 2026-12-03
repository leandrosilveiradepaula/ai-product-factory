import test from "node:test";
import assert from "node:assert/strict";
import {collectExperienceReport,collectReviewSurfaces} from "../product_experience_browser.mjs";

const positive = {main_landmark:true,heading_hierarchy:true,named_controls:true,
 responsive_layout:true,visible_interactive_targets:true,keyboard_focus:true};
function fixture({bad=false,drift=false}={}) {
 let viewport=null;
 let count=0;
 return {
  async setViewportSize(v){viewport=v;},
  async evaluate(fn){if(fn.toString().includes("document.fonts"))return;return {...positive,responsive_layout:!(bad&&viewport.width===390)};},
  async waitForTimeout(){},
  url(){return drift&&count>0?"https://outside.invalid/":"https://preview.example/";},
  async screenshot(options){assert.equal(options.type,"png");count++;return Buffer.from("capture:"+viewport.width+"x"+viewport.height);}
 };
}
test("responsive capture has two distinct pixel digests and no visual approval",async()=>{
 const report=await collectExperienceReport(fixture(),"https://preview.example");
 assert.deepEqual(report.surfaces.map(r=>r.viewport),[[1440,900],[390,844]]);
 assert.equal(report.visual_review,"not_performed");
 assert.notEqual(report.surfaces[0].screenshot_sha256,report.surfaces[1].screenshot_sha256);
 assert.equal(report.source,"factory_trusted_chromium");
});
test("failed mobile measurements remain explicit",async()=>{
 const report=await collectExperienceReport(fixture({bad:true}),"https://preview.example");
 assert.equal(report.surfaces[1].checks.responsive_layout,false);
});
test("cross-origin screenshot drift is rejected",async()=>{
 await assert.rejects(collectExperienceReport(fixture({drift:true}),"https://preview.example"),/experience_origin_changed/);
});

const inventory=[
 {key:"home",route:"/",state:"empty",marker:"Workspace",authenticated:true},
 {key:"projects",route:"/projects",state:"populated",marker:"Projects",authenticated:true},
];
function navigationFixture(options={}){
 const page=fixture(options);
 let url="https://preview.example/";
 let visits=[];
 page.url=()=>url;
 page.goto=async target=>{visits.push(target);url=options.redirect??target;return {status:()=>200};};
 return {page,visits};
}
test("review captures the complete specified route and viewport inventory",async()=>{
 const {page,visits}=navigationFixture();
 const assertions=[],captures=[];
 await collectReviewSurfaces({page,previewOrigin:"https://preview.example",surfaces:inventory,
  assertFixture:async(p,s)=>{assert.equal(new URL(p.url()).pathname,s.route);assertions.push(s.key);},
  onCapture:async(row,png)=>{assert.ok(Buffer.isBuffer(png));captures.push(row);}});
 assert.deepEqual(visits,["https://preview.example/","https://preview.example/projects"]);
 assert.deepEqual(captures.map(c=>[c.surface_key,c.observed_state,...c.viewport]),
  [["home","empty",1440,900],["home","empty",390,844],
   ["projects","populated",1440,900],["projects","populated",390,844]]);
 assert.equal(assertions.length,6);
 assert.ok(captures.every(c=>c.authenticated_fixture));
});
test("review rejects unsafe routes before navigation",async()=>{
 for(const route of ["//outside.invalid/","/../secret","https://outside.invalid/","/search?q=x"]){
  const {page,visits}=navigationFixture();
  await assert.rejects(collectReviewSurfaces({page,previewOrigin:"https://preview.example",
   surfaces:[{...inventory[0],route}],assertFixture:async()=>{},onCapture:async()=>{}}),
   /visual_capture_surface_invalid/);
  assert.deepEqual(visits,[]);
 }
});
test("review never captures unverified authentication, state or redirected pages",async()=>{
 const {page}=navigationFixture();
 let captures=0;
 const onCapture=async()=>{captures++;};
 await assert.rejects(collectReviewSurfaces({page,previewOrigin:"https://preview.example",
  surfaces:inventory,assertFixture:async()=>{throw Error("fixture_state_mismatch");},onCapture}),
  /fixture_state_mismatch/);
 const redirected=navigationFixture({redirect:"https://outside.invalid/"});
 await assert.rejects(collectReviewSurfaces({page:redirected.page,previewOrigin:"https://preview.example",
  surfaces:inventory,assertFixture:async()=>{},onCapture}),/visual_capture_surface_unavailable/);
 assert.equal(captures,0);
});
