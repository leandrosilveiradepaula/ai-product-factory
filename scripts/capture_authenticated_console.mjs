import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";
import {WCAG_TAGS,sanitizeAxeScan,finishAxeAudit,canonicalMobileWcagRoute,buildSafeAxeIncompleteDiagnostic} from "./console_wcag_audit.mjs";
import {verifyLiveConsoleAccess} from "./verify_block1_b2_live_console_access.mjs";
import {verifyLiveSupabaseBoundaries} from "./verify_block1_b2_live_supabase.mjs";
import {verifyConsoleStatesReadOnly} from "./verify_block1_b3_live_console_states.mjs";
import {collectBoundedB3Fixture} from "./b3_optional_fixture_capture.mjs";
import {verifyLiveConsoleStateReadOnly} from "./verify_block1_b3_live_console_state.mjs";
import {verifyRealConsoleStateMatrix} from "./verify_block1_b3_real_console_state_matrix.mjs";
import {safeB2Witness,safeBrowserError,safeConsoleError,safeHttpFailure} from "./block1_b2_b3_sanitized_witness.mjs";
import fs from "node:fs/promises";
import path from "node:path";
import {validateProjectLifecycleReadOnly} from "./project_control_readonly_contract.mjs";
import {collectAccessibilitySnapshot,verifyAccessibilitySnapshot} from "./console_accessibility_contract.mjs";
import {CONSOLE_ROUTES,verifyConsoleSurfaceCoverage} from "./console_surface_coverage_contract.mjs";

const required = [
  "FACTORY_CONSOLE_URL",
  "FACTORY_VISUAL_EMAIL",
  "FACTORY_VISUAL_PASSWORD",
  "FACTORY_VISUAL_EVIDENCE_DIR",
  "FACTORY_VISUAL_TARGET_COMMIT",
];
for (const name of required) {
  if (!process.env[name]) throw new Error(`missing ${name}`);
}

const consoleUrl = process.env.FACTORY_CONSOLE_URL.replace(/\/$/, "");
const email = process.env.FACTORY_VISUAL_EMAIL;
const password = process.env.FACTORY_VISUAL_PASSWORD;
const outDir = process.env.FACTORY_VISUAL_EVIDENCE_DIR;
const runId = process.env.GITHUB_RUN_ID || "local";
const targetCommit = process.env.FACTORY_VISUAL_TARGET_COMMIT;
const workflowSourceCommit = process.env.GITHUB_SHA || "unknown";
const consoleErrors = [];
const pageErrors = [];
const badResponses = [];

await fs.mkdir(outDir, {recursive:true});
const browser = await chromium.launch({headless:true});
try {
  const trustedOidc=process.env.FACTORY_VERCEL_TRUSTED_OIDC_TOKEN;
  const context = await browser.newContext({
    viewport:{width:1296,height:900},
    deviceScaleFactor:1,
    extraHTTPHeaders:trustedOidc?{"x-vercel-trusted-oidc-idp-token":trustedOidc}:{},
  });
  const page = await context.newPage();
  page.on("console", msg => {
    if (msg.type() === "error") consoleErrors.push(safeConsoleError(msg.text(),page.url()));
  });
  page.on("pageerror", err => pageErrors.push(safeBrowserError(err,page.url())));
  page.on("response", response => {
    if (response.status() >= 400) {
      badResponses.push(safeHttpFailure({status:response.status(),requestUrl:response.url(),pageUrl:page.url()}));
    }
  });

  const login = await page.goto(`${consoleUrl}/login`, {waitUntil:"networkidle", timeout:60000});
  if (!login || login.status() >= 400) throw new Error(`login page status ${login?.status()}`);
  const emailInput=page.locator('input[name="email"]');
  const passwordInput=page.locator('input[name="password"]');
  try {
    await emailInput.waitFor({state:"visible",timeout:60000});
    await passwordInput.waitFor({state:"visible",timeout:60000});
  } catch (error) {
    const bodySample=(await page.locator("body").innerText().catch(()=>"")).replace(/\\s+/g," ").slice(0,500);
    throw new Error(`login form unavailable at ${page.url()} title=${await page.title()} body=${bodySample}: ${error}`);
  }
  await emailInput.fill(email);
  await passwordInput.fill(password);
  const submitResponsePromise=page.waitForResponse(response => {
    try {
      const url=new URL(response.url());
      return response.request().method()==="POST" && url.pathname==="/login";
    } catch {
      return false;
    }
  }, {timeout:60000});
  await page.getByRole("button", {name:"Entrar"}).click();
  const submitResponse=await submitResponsePromise;
  if (submitResponse.status() >= 400) throw new Error(`login submit status ${submitResponse.status()}`);
  const landing=await page.goto(`${consoleUrl}/`, {waitUntil:"networkidle", timeout:60000});
  if (!landing || landing.status() >= 400) throw new Error(`authenticated landing status ${landing?.status()}`);
  if (new URL(page.url()).pathname.startsWith("/login")) {
    const bodySample=(await page.locator("body").innerText().catch(()=>"")).replace(/\\s+/g," ").slice(0,500);
    throw new Error(`authenticated landing redirected to login at ${page.url()} body=${bodySample}`);
  }

  // Execute real, read-only HTTP authorization denials with the ephemeral
  // operator and a separate anonymous browser context. Do not retain tokens.
  const b2AccessEvidence=await verifyLiveConsoleAccess({
    browser,operatorContext:context,baseUrl:consoleUrl,trustedOidc,
  });
  // Persist only allowlisted route/status booleans before the independent B3
  // visual gate. A later hydration error must still fail capture and expire
  // the operator, but must not erase the bounded, non-certifying B2 witness.
  const b2Witness=safeB2Witness({
    observation:b2AccessEvidence,runId,sourceCommit:workflowSourceCommit,
    targetCommit,
  });
  await fs.writeFile("block1-b2-live-boundary-witness.json",
    JSON.stringify(b2Witness,null,2),{mode:0o600,flag:"wx"});
  console.log(JSON.stringify({status:"b2_live_boundary_witness_recorded",
    runId:b2Witness.runId,targetCommit:b2Witness.targetCommit,
    scope:b2Witness.scope,authorizationBoundaryCertified:false,
    visualAuditPassed:false}));

  // Real signed JWT, self-only RLS and anonymous/user data-plane denials.
  // The modern sb_publishable_ key is deliberately PUBLIC; service and
  // Github/OIDC tokens are never passed to this browser probe.
  if (process.env.FACTORY_B2_SUPABASE_PUBLISHABLE_KEY?.trim()) {
    const b2Live=await verifyLiveSupabaseBoundaries({
      operatorContext:context,consoleOrigin:consoleUrl+"/",
      brokerUrl:process.env.FACTORY_VISUAL_BROKER_URL,
      publishableKey:process.env.FACTORY_B2_SUPABASE_PUBLISHABLE_KEY,
      expectedUserId:process.env.FACTORY_VISUAL_USER_ID,
      runId,sourceCommit:workflowSourceCommit,targetCommit,
    });
    await fs.writeFile("block1-b2-supabase-security.json",
      JSON.stringify(b2Live,null,2),{mode:0o600,flag:"wx"});
    console.log(JSON.stringify({status:"b2_signed_jwt_rls_boundary_verified",
      runId:b2Live.runId,tableCount:b2Live.checkedTables.length,
      dataRetained:false,productionWrites:0}));

  } else {
    // B3 remains independent of optional B2 provisioning. No forged PASS.
    console.log(JSON.stringify({status:"b2_signed_provider_source_unavailable",
      independentlyCertified:false,productionWrites:0,personalDataRetained:false}));
  }

  // Preserve one real, authenticated state observation separately from the
  // synthetic transition suite below.  The witness has no body, project key,
  // cookie, or count; it cannot overstate complete backend-state coverage.
  const b3LiveStateWitness=await verifyLiveConsoleStateReadOnly({
    context,baseUrl:consoleUrl,runId,
    sourceCommit:workflowSourceCommit,targetCommit,
  });
  await fs.writeFile("block1-b3-live-state-witness.json",
    JSON.stringify(b3LiveStateWitness,null,2),{mode:0o600,flag:"wx"});
  console.log(JSON.stringify({status:"b3_live_state_observed",
    runId:b3LiveStateWitness.runId,targetCommit:b3LiveStateWitness.targetCommit,
    state:b3LiveStateWitness.state,countClass:b3LiveStateWitness.countClass,
    fullUserExperienceCertified:false}));

  // Bounded intercepted-GET state scenarios are a *separate* criterion.
  // The live B2 and B3 observations above are mandatory; a synthetic DOM
  // transition timeout must not prevent the real 44-scan WCAG/keyboard audit.
  // Missing synthetic witness stays MISSING, never a PASS. Authentication,
  // HTTP navigation, unexpected browser or persistence errors still abort.
  const b3StateWitness=await collectBoundedB3Fixture({
    observe:()=>verifyConsoleStatesReadOnly({
      context,baseUrl:consoleUrl,runId,
      sourceCommit:workflowSourceCommit,targetCommit,
    }),
    save:witness=>fs.writeFile("block1-b3-console-state-witness.json",
      JSON.stringify(witness,null,2),{mode:0o600,flag:"wx"}),
    report:message=>console.log(JSON.stringify({runId:Number(runId),...message})),
  });
  if(b3StateWitness){
    console.log(JSON.stringify({status:"b3_bounded_state_witness_recorded",
      runId:b3StateWitness.runId,targetCommit:b3StateWitness.targetCommit,
      actualBackendStateCertified:false,visualAuditPassed:false}));
  }

  // B3 full-states proof is separate from bounded fixtures and is optional
  // for other certified criteria. Only ACTUAL authenticated backend traffic,
  // real first-party 404/denial and Chrome transport changes are allowed.
  // Absence is a blocker for states, NEVER silently a PASS or a reason to
  // corrupt the independent existing WCAG/surface capture.
  try {
    const realStateProof=await verifyRealConsoleStateMatrix({
      context,baseUrl:consoleUrl+"/",runId,sourceCommit:workflowSourceCommit,
      targetCommit,
    });
    await fs.writeFile("block1-b3-real-states-witness.json",
      JSON.stringify(realStateProof,null,2),{mode:0o600,flag:"wx"});
    console.log(JSON.stringify({status:"b3_full_real_state_matrix_observed",
      runId:Number(runId),targetCommit,checks:Object.keys(realStateProof.checks),
      source:"actual_chromium_and_first_party_backend",
      certificationGranted:false,productionWrites:0}));
  }catch(error){
    const reason=typeof error?.message==="string"&&
      /^b3_real_states_[a-z_]+$/.test(error.message)
        ?error.message:"b3_real_states_unexpected_browser_failure";
    console.log(JSON.stringify({status:"b3_real_state_matrix_not_complete",
      reason,independentCriterionCertified:false,productionWrites:0,
      paidCalls:0,credentialsRetained:false}));
  }

  // The visual quality gate covers the authenticated Console routes below.
  // Keep protection/login bootstrap diagnostics as evidence, but do not mix
  // Vercel Preview/Toolbar bootstrap errors into the application route gate.
  // The landing route is captured again as the first gated route, so real
  // application errors on "/" remain fail-closed.
  const bootstrapDiagnostics = {
    consoleErrors:[...consoleErrors],
    pageErrors:[...pageErrors],
    badResponses:[...badResponses],
  };
  consoleErrors.length=0;
  pageErrors.length=0;
  badResponses.length=0;

  const routes = CONSOLE_ROUTES;
  const wcagScans=[];
  const scanCurrentPage=async (route,viewport)=>{
    const results=await new AxeBuilder({page}).withTags([...WCAG_TAGS]).analyze();
    if(results.incomplete.length){
      // Axe targets are resolved only inside the browser and are never returned.
      // The page callback emits a fixed technical schema: no selectors, text,
      // attributes, URLs, HTML, accessible names, screenshots or user data.
      const targets=results.incomplete.slice(0,8).flatMap(rule=>(Array.isArray(rule?.nodes)?rule.nodes:[])
        .slice(0,8).map(node=>node?.target));
      const nodeSignals=await page.evaluate(rawTargets=>{
        const allowedClasses=new Set(["topbar","topbarTrail","topbarMeta","topbarAttention","topbarEnvironment","homeFocus","homeFocusContent","homeFocusEyebrow","homeProjects","homeSectionLink","homeProjectCard","homeProjectHeading","homeProjectStage","homeProjectFooter","homeSummary","homeSummaryItem","homeAttention","homeQuietStatus","attentionGrid","attentionCard","attentionBanner","attentionFooter","homeTechnicalDetails","overviewActivityDetails","overviewActivityBody","section","card","muted","mono","pageHeader","eyebrow","title","subtitle","metricCard","metricLabel","metric","metricNote","pill","linkButton","sectionHeader","emptyState","table","tableRow","tableHeader","timeline","timelineItem","timelineMeta","badgeLine","technicalDetails","compactRow","compactList","panelHeading","valueList","valueRow","projectTechnicalBody","projectTechnicalDetails","denseStack","stack","readinessDomain","readinessDomainHeading","detailItem","detailGrid","macroStage","macroLifecycle","projectMoreActions","projectMoreActionsMenu","mobileQuickNav","projectOrientation"]);
        const tags=new Set(["a","article","b","button","details","div","h1","h2","h3","li","main","nav","p","section","small","span","strong","summary","table","td","th","tr"]);
        const classes=element=>[...element.classList].filter(name=>allowedClasses.has(name)).slice(0,4);
        const tag=element=>tags.has(element.tagName.toLowerCase())?element.tagName.toLowerCase():"other";
        const style=element=>{const s=getComputedStyle(element),r=element.getBoundingClientRect();return {width:r.width,height:r.height,color:s.color,backgroundColor:s.backgroundColor,backgroundImage:s.backgroundImage==="none"?"none":"present",opacity:s.opacity,filter:s.filter!=="none",backdropFilter:s.backdropFilter!=="none",mixBlendMode:s.mixBlendMode};};
        const pseudo=(element,name)=>{const s=getComputedStyle(element,name);return {present:s.display!=="none",backgroundColor:s.backgroundColor,backgroundImage:s.backgroundImage==="none"?"none":"present",contentPresent:s.content!=="none"&&s.content!==""};};
        return rawTargets.map(target=>{
          let element=null;
          for(const selector of Array.isArray(target)?target:[]){try{element=document.querySelector(selector);if(element)break;}catch{}}
          if(!element)return {resolved:false};
          const ancestors=[];
          for(let parent=element.parentElement;parent&&ancestors.length<4;parent=parent.parentElement){const s=getComputedStyle(parent);ancestors.push({tag:tag(parent),classes:classes(parent),backgroundColor:s.backgroundColor,backgroundImage:s.backgroundImage==="none"?"none":"present",opacity:s.opacity});}
          return {resolved:true,tag:tag(element),classes:classes(element),style:style(element),ancestors,pseudo:{before:pseudo(element,"::before"),after:pseudo(element,"::after")}};
        });
      },targets);
      const diagnostic=buildSafeAxeIncompleteDiagnostic({results,route,viewport,nodeSignals});
      await fs.writeFile("block1-b3-wcag-incomplete-diagnostic.json",JSON.stringify(diagnostic,null,2),{mode:0o600,flag:"wx"});
      console.log(JSON.stringify({status:"b3_wcag_incomplete_diagnostic_recorded",route,viewport,
        rules:diagnostic.unresolved.map(entry=>({rule:entry.rule,nodeCount:entry.nodes.length})),visualAuditPassed:false}));
    }
    wcagScans.push(sanitizeAxeScan({results,route,viewport}));
  };

  const captured = [];
  const accessibilityRoutes = [];
  for (const route of routes) {
    await page.setViewportSize({width:route.width,height:900});
    const response = await page.goto(`${consoleUrl}${route.path}`, {waitUntil:"networkidle", timeout:60000});
    if (!response || response.status() >= 400) throw new Error(`${route.path} returned ${response?.status()}`);
    if (new URL(page.url()).pathname.startsWith("/login")) throw new Error(`${route.path} redirected to login`);
    await page.screenshot({path:path.join(outDir,`${route.name}.png`), fullPage:true});
    const size = await page.evaluate(() => ({
      width:document.documentElement.scrollWidth,
      height:document.documentElement.scrollHeight,
    }));
    captured.push({...route,status:response.status(),finalUrl:page.url(),documentSize:size});
    // Browser-executed DOM checks. Persist safe numeric counts only:
    // never capture accessible names, field contents or operator identity.
    const metrics=await page.evaluate(collectAccessibilitySnapshot);
    accessibilityRoutes.push({route:route.name,
      ...verifyAccessibilitySnapshot(metrics,route.name)});
    await scanCurrentPage(route.name,"desktop");

  }

  const interactionEvidence = {
    navigation: [],
    operatorRbac: null,
    intakeEdit: null,
    projectDetail: null,
    mobile: [],
    accessibility:{routes:accessibilityRoutes,keyboardSkip:null},
  };

  await page.setViewportSize({width:1296,height:900});
  await page.goto(`${consoleUrl}/`, {waitUntil:"networkidle", timeout:60000});
  // Real Tab + Enter verification. A forced focus() can hide a broken
  // keyboard skip link and must not count as accessible navigation.
  await page.keyboard.press("Tab");
  const skipFocused=await page.evaluate(() =>
    document.activeElement?.matches('a.skipToMain[href="#main-content"]')===true);
  if(!skipFocused)throw new Error("accessibility:overview:keyboard_skip_not_first");
  const keyboardSkipVisible=await page.locator('a.skipToMain[href="#main-content"]').evaluate(el=>{
    const rect=el.getBoundingClientRect();
    return rect.bottom>0 && rect.height>=44 && getComputedStyle(el).visibility!=="hidden";
  });
  if(!keyboardSkipVisible)throw new Error("accessibility:overview:keyboard_skip_not_visible");
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.activeElement?.id==="main-content",
                             null,{timeout:5000});
  interactionEvidence.accessibility.keyboardSkip={
    reachedWithTab:true,visibleOnFocus:true,landedOnMain:true,
  };
  // Daily navigation must be limited to the three operator destinations.
  // Advanced tools are still real links, accessible after opening disclosure.
  const primaryNavHrefs = await page.locator(".desktopSidebarContent .sidebarNav > .navGroup a").evaluateAll(links =>
    links.map(link => new URL(link.href).pathname)
  );
  if (JSON.stringify(primaryNavHrefs) !== JSON.stringify(["/","/projects","/gates"])) {
    throw new Error(`unexpected primary navigation: ${JSON.stringify(primaryNavHrefs)}`);
  }
  const advancedMenu = page.locator(".desktopSidebarContent .navAdvanced");
  if (await advancedMenu.count() !== 1 || await advancedMenu.getAttribute("open") !== null) {
    throw new Error("advanced navigation must start collapsed on overview");
  }
  await advancedMenu.locator("summary").click();
  const advancedRoutes = await advancedMenu.locator("a").evaluateAll(links => links.map(link => new URL(link.href).pathname));
  for (const href of ["/runs","/queue","/agents","/orchestration","/evals","/deployments","/usage","/audit","/configuration","/admin/operators"]) {
    if (!advancedRoutes.includes(href)) throw new Error(`advanced route missing: ${href}`);
  }
  interactionEvidence.navigationArchitecture = {primaryNavHrefs,advancedRoutes,advancedInitiallyCollapsed:true};
  const navHrefs = await page.locator("nav.sidebarNav a").evaluateAll(links =>
    [...new Set(links.map(link => new URL(link.href).pathname))]
  );
  for (const href of navHrefs) {
    const response = await page.goto(`${consoleUrl}${href}`, {waitUntil:"networkidle", timeout:60000});
    if (!response || response.status() >= 400) throw new Error(`navigation ${href} returned ${response?.status()}`);
    const finalPath = new URL(page.url()).pathname;
    if (href === "/admin/operators") {
      if (finalPath !== "/unauthorized") throw new Error("operator unexpectedly reached admin operators page");
      interactionEvidence.operatorRbac = {href, finalPath, status:response.status()};
    } else {
      if (finalPath.startsWith("/login") || finalPath === "/unauthorized") {
        throw new Error(`navigation ${href} ended at ${finalPath}`);
      }
      interactionEvidence.navigation.push({href, finalPath, status:response.status()});
    }
  }

  await page.goto(`${consoleUrl}/projects`, {waitUntil:"networkidle", timeout:60000});
  const projectLink = page.locator('a[href^="/projects/"]:not([href="/projects/new"])').first();
  if (await projectLink.count()) {
    const href = await projectLink.getAttribute("href");
    if (href && href !== "/projects/new") {
      const response = await page.goto(`${consoleUrl}${href}`, {waitUntil:"networkidle", timeout:60000});
      if (!response || response.status() >= 400) throw new Error(`project detail ${href} returned ${response?.status()}`);
      await page.screenshot({path:path.join(outDir,"project-detail.png"), fullPage:true});
      interactionEvidence.projectDetail = {href, status:response.status(), finalUrl:page.url()};
    }
  }

  // Read-only lifecycle contract: reject any mutation attempt to project detail.
  if (!interactionEvidence.projectDetail) {
    throw new Error("lifecycle audit requires an existing accessible project");
  }
  const detailUrl = new URL(interactionEvidence.projectDetail.finalUrl);
  const expectedProjectKey = detailUrl.pathname.split("/").filter(Boolean)[1] || "";
  const blockedProjectMutations = [];
  const projectMutationGuard = async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin === detailUrl.origin && request.method() !== "GET" &&
        (url.pathname === `/projects/${expectedProjectKey}` ||
         url.pathname.startsWith(`/projects/${expectedProjectKey}/`))) {
      blockedProjectMutations.push({method:request.method(),path:url.pathname});
      await route.abort("blockedbyclient");
      return;
    }
    await route.continue();
  };
  const mutationGuardPattern = "**/projects/**";
  const readProjectControl = async () => {
    const region = page.getByRole("region", {name:"Controle de execução do projeto"});
    if (await region.count() !== 1) throw new Error("project lifecycle control section missing");
    const heading = await region.locator("strong").first().innerText();
    const forms = await region.locator("form").evaluateAll(nodes => nodes.map(form => ({
      command:form.querySelector('input[name="command"]')?.value,
      version:form.querySelector('input[name="version"]')?.value,
      projectKey:form.querySelector('input[name="project_key"]')?.value,
      commandId:form.querySelector('input[name="command_id"]')?.value,
      label:form.querySelector('button[type="submit"]')?.textContent?.trim(),
    })));
    return validateProjectLifecycleReadOnly({
      heading,forms,expectedProjectKey,
      controlState:await region.getAttribute("data-control-state"),
      workObservation:await region.getAttribute("data-work-observation"),
      recoveryEligibility:await region.getAttribute("data-recovery-eligibility"),
    });
  };
  await page.route(mutationGuardPattern,projectMutationGuard);
  const detailResponse = await page.goto(detailUrl.toString(), {waitUntil:"networkidle",timeout:60000});
  if (!detailResponse || detailResponse.status() >= 400) throw new Error("lifecycle detail unavailable");
  const lifecycleDesktop = await readProjectControl();
  await scanCurrentPage("project-detail","detail-desktop");
  await page.unroute(mutationGuardPattern,projectMutationGuard);
  if (blockedProjectMutations.length) throw new Error("blocked project mutation request in read-only audit");
  interactionEvidence.projectLifecycleReadOnly = {
    projectHref:interactionEvidence.projectDetail.href,
    ...lifecycleDesktop,
    mutationRequestsBlocked:blockedProjectMutations.length,
  };

  await page.goto(`${consoleUrl}/projects/new`, {waitUntil:"networkidle", timeout:60000});
  const auditName = `Audit sem persistência ${runId}`;
  const auditSummary = "Validar revisão e edição do intake sem iniciar Descoberta nem criar projeto real.";
  await page.locator('input[name="name"]').fill(auditName);
  await page.locator('textarea[name="summary"]').fill(auditSummary);
  // Inspect the actual server-action outcome instead of reporting an opaque navigation timeout.
  // Only report HTTP status and allowlisted form-error presence; never log intake data or credentials.
  const actionResponses=[];
  const observeAction=response=>{
    const request=response.request();
    if(request.method()==="POST" && new URL(response.url()).pathname==="/projects/new")
      actionResponses.push({status:response.status(),redirected:response.headers()["location"]?.startsWith("/projects/new/review")===true});
  };
  page.on("response",observeAction);
  try {
    await page.getByRole("button", {name:"Revisar e iniciar Descoberta"}).click();
    await page.waitForURL(url => url.pathname === "/projects/new/review" && url.searchParams.has("intake"), {timeout:15000});
  } catch(error) {
    const alerts=await page.locator('[role="alert"]').count().catch(()=>-1);
    const pending=await page.getByRole("button", {name:/Preparando Descoberta/}).count().catch(()=>-1);
    const route=new URL(page.url()).pathname;
    throw new Error("intake_review_navigation_failed: route="+route+
      " actionResponses="+JSON.stringify(actionResponses)+
      " formAlertCount="+alerts+" pendingButtonCount="+pending+
      " browserErrorCount="+pageErrors.length+" httpFailureCount="+badResponses.length);
  } finally {
    page.off("response",observeAction);
  }
  if (!(await page.getByText(auditName, {exact:true}).count())) throw new Error("review did not preserve project name");
  await page.getByRole("link", {name:"Editar"}).click();
  await page.waitForURL(url => url.pathname === "/projects/new" && url.searchParams.has("intake"), {timeout:60000});
  const restoredName = await page.locator('input[name="name"]').inputValue();
  const restoredSummary = await page.locator('textarea[name="summary"]').inputValue();
  if (restoredName !== auditName || restoredSummary !== auditSummary) throw new Error("intake edit did not restore values");
  interactionEvidence.intakeEdit = {reviewed:true, edited:true, valuesRestored:true};

  // Exercise the same complete surface inventory on phones, not only the
  // three easy landing pages. Any overflow or broken operator navigation
  // fails the authenticated browser capture before evidence is accepted.
  for (const route of routes.map(({name,path})=>({name:name+"-mobile",path}))) {
    await page.setViewportSize({width:390,height:844});
    const response = await page.goto(`${consoleUrl}${route.path}`, {waitUntil:"networkidle", timeout:60000});
    if (!response || response.status() >= 400) throw new Error(`mobile ${route.path} returned ${response?.status()}`);
    const layout = await page.evaluate(() => ({
      innerWidth:window.innerWidth,
      scrollWidth:document.documentElement.scrollWidth,
      height:document.documentElement.scrollHeight,
    }));
    if (layout.scrollWidth > layout.innerWidth + 2) {
      // Diagnostic only: never mask the failure with body overflow-x:hidden.
      // Element names and CSS classes are safe to log; do not include text,
      // attributes, field values or any operator/session information.
      const offenders = await page.evaluate(() => [...document.body.querySelectorAll("*")]
        .map(el => {
          const rect = el.getBoundingClientRect();
          return {tag:el.tagName.toLowerCase(), cssClass:typeof el.className === "string" ? el.className.slice(0,90) : "",
            right:Math.ceil(rect.right),width:Math.ceil(rect.width)};
        })
        .filter(item => item.width > 0 && item.right > window.innerWidth + 2)
        .sort((a,b) => b.right - a.right)
        .slice(0,12));
      throw new Error(`mobile horizontal overflow on ${route.path}: ${layout.scrollWidth} > ${layout.innerWidth}; offenders=${JSON.stringify(offenders)}`);
    }
    // Re-run the same semantic/label/landmark contract after switching to
    // the mobile viewport, because responsive menus and hidden desktop controls
    // change the accessibility tree. No text or operator data are retained.
    const mobileAccessibility=verifyAccessibilitySnapshot(
      await page.evaluate(collectAccessibilitySnapshot),route.name);
    await scanCurrentPage(canonicalMobileWcagRoute(route.name,route.path),"mobile");
    // Executed layout and touch readability, not screenshots alone. Record
    // metrics only: never include operator content, cookie or form fields.
    const readability = await page.evaluate(() => {
      const px = element => Number.parseFloat(getComputedStyle(element).fontSize);
      const main = document.querySelector("main.main");
      const mobileMenu = document.querySelector(".mobileNav > summary");
      const skip = document.querySelector('a.skipToMain[href="#main-content"]');
      const quickTargets = [...document.querySelectorAll("nav.mobileQuickNav a")].map(el => ({
        fontPx:px(el), heightPx:Math.round(el.getBoundingClientRect().height)
      }));
      return {bodyPx:px(document.body),mainPx:main?px(main):0,
        mainLandmark:main?.id==="main-content"&&main?.tabIndex===-1,
        keyboardSkipPresent:Boolean(skip),
        menuHeightPx:mobileMenu?Math.round(mobileMenu.getBoundingClientRect().height):0,
        quickTargets};
    });
    if (readability.bodyPx < 14 || readability.mainPx < 14 || !readability.mainLandmark ||
        !readability.keyboardSkipPresent || readability.menuHeightPx < 44 ||
        readability.quickTargets.length !== 3 ||
        readability.quickTargets.some(target => target.fontPx < 12 || target.heightPx < 44)) {
      throw new Error(`mobile readability/touch audit failed on ${route.path}: ${JSON.stringify(readability)}`);
    }
    const quickNavHrefs = await page.locator("nav.mobileQuickNav a").evaluateAll(links =>
      links.map(link => new URL(link.href).pathname)
    );
    if (JSON.stringify(quickNavHrefs) !== JSON.stringify(["/","/projects","/gates"])) {
      throw new Error(`mobile quick navigation is incomplete on ${route.path}: ${JSON.stringify(quickNavHrefs)}`);
    }
    const expectedCurrent = route.path.startsWith("/projects") ? "/projects" : route.path === "/" ? "/" : null;
    if (expectedCurrent) {
      const active = await page.locator('nav.mobileQuickNav a[aria-current="page"]').getAttribute("href");
      if (active !== expectedCurrent) throw new Error(`mobile active navigation mismatched on ${route.path}`);
    }
    const menuSummary = page.locator(".mobileNav > summary");
    await menuSummary.click();
    if (await page.locator(".mobileNav .navAdvanced > summary").count() !== 1) {
      throw new Error("mobile full menu does not retain advanced routes");
    }
    const expandedLayout = await page.evaluate(() => ({
      width:document.documentElement.scrollWidth,
      viewport:window.innerWidth,
    }));
    if (expandedLayout.width > expandedLayout.viewport + 2) {
      throw new Error(`mobile full menu overflow on ${route.path}: ${expandedLayout.width} > ${expandedLayout.viewport}`);
    }
    if (route.path === "/") {
      await page.screenshot({path:path.join(outDir,"overview-mobile-menu.png"),fullPage:true});
    }
    await scanCurrentPage(canonicalMobileWcagRoute(route.name,route.path),"mobile-menu");
    await menuSummary.click();
    await page.screenshot({path:path.join(outDir,`${route.name}.png`), fullPage:true});
    interactionEvidence.mobile.push({...route,status:response.status(),layout,readability,quickNavHrefs,expandedLayout,accessibility:mobileAccessibility});
  }

  // A real project-detail route must remain usable on a phone, not just /projects.
  await page.setViewportSize({width:390,height:844});
  await page.route(mutationGuardPattern,projectMutationGuard);
  const mobileDetailResponse = await page.goto(detailUrl.toString(), {waitUntil:"networkidle",timeout:60000});
  if (!mobileDetailResponse || mobileDetailResponse.status() >= 400) {
    throw new Error("mobile project detail unavailable");
  }
  const lifecycleMobile = await readProjectControl();
  await scanCurrentPage("project-detail","detail-mobile");
  const mobileDetailLayout = await page.evaluate(() => ({
    innerWidth:window.innerWidth,
    scrollWidth:document.documentElement.scrollWidth,
    height:document.documentElement.scrollHeight,
  }));
  if (mobileDetailLayout.scrollWidth > mobileDetailLayout.innerWidth + 2) {
    throw new Error("mobile project detail horizontal overflow: " +
      mobileDetailLayout.scrollWidth + " > " + mobileDetailLayout.innerWidth);
  }
  if (JSON.stringify(lifecycleMobile) !== JSON.stringify(lifecycleDesktop)) {
    throw new Error("mobile/desktop lifecycle controls disagree");
  }
  const readinessDomains = await page.locator(".readinessDomainChecklist [role='listitem']").count();
  if (readinessDomains !== 6) {
    throw new Error(`project readiness requires six visible audit domains, found ${readinessDomains}`);
  }
  const keyboardSkip = page.locator('a.skipToMain[href="#main-content"]');
  await keyboardSkip.focus();
  const skipVisible = await keyboardSkip.evaluate(el => {
    const bounds = el.getBoundingClientRect();
    return bounds.y >= 0 && bounds.height >= 44 && getComputedStyle(el).visibility !== "hidden";
  });
  if (!skipVisible) throw new Error("keyboard skip link does not become visible on focus");
  await keyboardSkip.blur();
    await page.screenshot({path:path.join(outDir,"project-detail-mobile.png"),fullPage:true});
  await page.unroute(mutationGuardPattern,projectMutationGuard);
  if (blockedProjectMutations.length) throw new Error("blocked project mutation request in mobile audit");
  interactionEvidence.mobile.push({
    name:"project-detail-mobile",
    status:mobileDetailResponse.status(),
    layout:mobileDetailLayout,
    lifecycle:lifecycleMobile,
    readinessDomains,
    skipVisible,
    verifiedWithoutMutation:true,
  });

  // The pure, hostile-input-tested validator requires every real desktop,
  // mobile, accessibility, keyboard and project-detail observation. This
  // bounded receipt does not claim full error/loading/empty-state coverage.
  interactionEvidence.surfaceCoverage=verifyConsoleSurfaceCoverage({
    captured,accessibilityRoutes,mobile:interactionEvidence.mobile,
    keyboardSkip:interactionEvidence.accessibility.keyboardSkip,
  });

  await fs.writeFile(path.join(outDir,"manifest.json"), JSON.stringify({
    status:"success",
    workflowRunId:runId,
    targetCommit,
    targetUrl:consoleUrl,
    workflowSourceCommit,
    captured,
    interactionEvidence,
    b2AccessEvidence,
    bootstrapDiagnostics,
    consoleErrors,
    pageErrors,
    badResponses,
  }, null, 2));

  if (consoleErrors.length || pageErrors.length || badResponses.length) {
    console.error(JSON.stringify({
      status:"browser_error_diagnostic",
      consoleErrorCount:consoleErrors.length,
      pageErrorCount:pageErrors.length,
      consoleErrors:consoleErrors.slice(0,20),
      pageErrors:pageErrors.slice(0,20),
      badResponses:badResponses.slice(0,40)
    }));
    throw new Error(`browser errors: console=${consoleErrors.length} page=${pageErrors.length} failedResources=${badResponses.length}`);
  }

  const wcag=finishAxeAudit({scans:wcagScans,runId,
    sourceCommit:workflowSourceCommit,targetCommit,
    keyboardSkip:interactionEvidence.accessibility.keyboardSkip});
  await fs.writeFile("block1-b3-wcag-accessibility-witness.json",
    JSON.stringify(wcag,null,2),{mode:0o600,flag:"wx"});

  // Only after a complete, error-free authenticated browser audit. The
  // artifact is a fixed, nonpersonal route/viewport receipt; screenshots
  // stay encrypted and cannot be promoted to certificates by themselves.
  const completedCoverage=interactionEvidence.surfaceCoverage;
  const b3CompleteReceipt={
    schema:"factory-b3-completed-surface-witness-v1",
    runId:Number(runId),sourceCommit:workflowSourceCommit,targetCommit,
    desktopRoutes:completedCoverage.desktopRoutes,
    mobileRoutes:completedCoverage.mobileRoutes,
    accessibleRoutes:completedCoverage.accessibleRoutes,
    routeNames:completedCoverage.routeNames,
    mobileDetailVerified:completedCoverage.verifiedRealProjectDetailOnMobile,
    keyboardSkipVerified:completedCoverage.keyboardSkipTested,
    browserErrors:0,pageErrors:0,failedResources:0,
    productionWrites:0,paidCalls:0,
    fullStatesCertified:false,fullAccessibilityCertified:false,
    criticalE2eCertified:false,
  };
  await fs.writeFile("block1-b3-completed-surface-witness.json",
    JSON.stringify(b3CompleteReceipt,null,2),{mode:0o600,flag:"wx"});

  console.log(JSON.stringify({
    status:"success",
    captured:captured.map(x=>x.name),
    interactionEvidence,
    bootstrapDiagnostics:{
      consoleErrorCount:bootstrapDiagnostics.consoleErrors.length,
      pageErrorCount:bootstrapDiagnostics.pageErrors.length,
      badResponseCount:bootstrapDiagnostics.badResponses.length,
    },
  }));
} finally {
  await browser.close();
}
