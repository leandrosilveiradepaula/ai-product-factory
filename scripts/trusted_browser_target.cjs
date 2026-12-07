"use strict";
// The parent binds provider evidence and the active project policy; the child
// is only a browser worker. A nonce is correlation, not ownership proof.
const CONSOLE_TITLE="AI Product Factory";
const TEAM_SUFFIX="-leandros-projects-102e32ab.vercel.app";
const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const PROVIDER_TITLES=new Set(["sign in to vercel","log in to vercel",
  "vercel authentication","deployment protection","authentication required","login","sign in"]);
function requireTrustedBrowserTarget({previewUrl,expectedText,expectedTitle=CONSOLE_TITLE,requestId=""}={}){
  for(const value of [expectedText,expectedTitle]){
    if(typeof value!=="string" || !value.trim() || value.trim().length>120 ||
       /[\x00-\x1f\x7f]/.test(value)) throw new Error("preview identity marker invalid");
  }
  const title=expectedTitle.trim();
  if(PROVIDER_TITLES.has(title.toLowerCase()))throw new Error("provider login cannot be application identity");
  if(typeof previewUrl!=="string" || !/^https:\/\/[a-z0-9][a-z0-9-]*\.vercel\.app\/?$/.test(previewUrl))
    throw new Error("untrusted Preview origin");
  if(requestId && !UUID.test(requestId))throw new Error("invalid correlation identifier");
  const host=new URL(previewUrl).hostname;
  // Vercel truncates the project slug by one character for git-branch
  // aliases. Both prefixes identify the Factory Console project in this team.
  const consoleHost=host==="ai-product-factory-console.vercel.app" ||
    ((host.startsWith("ai-product-factory-console-") || host.startsWith("ai-product-factory-consol-git-")) &&
      host.endsWith(TEAM_SUFFIX));
  if(consoleHost){
    if(title!==CONSOLE_TITLE)throw new Error("Factory Console title override forbidden");
  }else{
    if(!host.endsWith(TEAM_SUFFIX)||!requestId||title===CONSOLE_TITLE)
      throw new Error("cross-repo Preview identity or scope missing");
  }
  return {previewUrl,expectedText:expectedText.trim(),expectedTitle:title};
}
module.exports={requireTrustedBrowserTarget};
