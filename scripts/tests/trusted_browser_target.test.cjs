"use strict";
const test=require("node:test");
const assert=require("node:assert/strict");
const {requireTrustedBrowserTarget}=require("../trusted_browser_target.cjs");
const studio={
  previewUrl:"https://dark-channel-studio-git-facto-8abd2e-leandros-projects-102e32ab.vercel.app",
  expectedText:"Dark Channel Studio",expectedTitle:"Dark Channel Studio",
  requestId:"142ba16d-cb28-44bd-8e68-88b682bdc048",
};
const consoleTarget={previewUrl:"https://ai-product-factory-console.vercel.app",
  expectedText:"Entrar na Factory",expectedTitle:"AI Product Factory"};
test("correlated Studio target supports its own application title",()=>{
  const {requestId,...expected}=studio;
  assert.deepEqual(requireTrustedBrowserTarget(studio),expected);
});
test("Console retains fixed title independently of login heading",()=>{
  assert.deepEqual(requireTrustedBrowserTarget(consoleTarget),consoleTarget);
  const alias={...consoleTarget,
    previewUrl:"https://ai-product-factory-consol-git-46f32e-leandros-projects-102e32ab.vercel.app"};
  assert.deepEqual(requireTrustedBrowserTarget(alias),alias);
  assert.throws(()=>requireTrustedBrowserTarget({...consoleTarget,expectedTitle:"Dark Channel Studio"}));
  assert.throws(()=>requireTrustedBrowserTarget({...consoleTarget,previewUrl:"https://ai-product-factory-console-any-leandros-projects-102e32ab.vercel.app",expectedTitle:"Other"}));
});
test("reject missing correlation, provider title and unrelated origins",()=>{
  for(const change of [
    {requestId:""},{expectedTitle:"AI Product Factory"},{expectedTitle:"Sign in to Vercel"},
    {expectedTitle:""},{expectedTitle:"bad\nvalue"},{expectedText:""},
    {previewUrl:"https://attacker.vercel.app"},
    {previewUrl:"https://studio-leandros-projects-102e32ab.vercel.app.evil.example"},
    {previewUrl:studio.previewUrl+"?secret=1"},{previewUrl:"http://"+studio.previewUrl.slice(8)},
  ])assert.throws(()=>requireTrustedBrowserTarget({...studio,...change}));
});
