import test from "node:test";
import assert from "node:assert/strict";
import {collectExperienceReport} from "../product_experience_browser.mjs";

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
