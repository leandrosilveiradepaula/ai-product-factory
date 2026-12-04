import {createHash} from "node:crypto";

const VIEWPORTS = [{width:1440,height:900},{width:390,height:844}];

// Trusted runner only. The candidate cannot supply the verdict or screenshot.
// No credentials, customer text, screenshot bytes, or cross-origin URLs are
// returned. These are objective checks, not an assessment of aesthetics.
export async function collectExperienceReport(page, previewOrigin, {onCapture=null}={}) {
  const surfaces = [];
  for (const viewport of VIEWPORTS) {
    await page.setViewportSize(viewport);
    await page.evaluate(() => document.fonts?.ready);
    await page.waitForTimeout(200);
    if (new URL(page.url()).origin !== previewOrigin) {
      throw new Error("experience_origin_changed");
    }
    const checks = await page.evaluate(() => {
      const visible = el => {
        const css = getComputedStyle(el), r = el.getBoundingClientRect();
        return css.display !== "none" && css.visibility !== "hidden" &&
          r.width > 0 && r.height > 0 && !el.closest("[hidden],[inert],[aria-hidden=true]");
      };
      const main = [...document.querySelectorAll("main,[role=main]")].filter(visible);
      const headings = [...document.querySelectorAll("h1,h2,h3,h4,h5,h6,[role=heading]")].filter(visible);
      const level = el => Number(el.getAttribute("aria-level") || el.tagName.slice(1));
      const controls = [...document.querySelectorAll("a[href],button,input:not([type=hidden]),select,textarea,[role=button],[role=link]")].filter(visible);
      const named = el => {
        const ids = (el.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean);
        return Boolean(el.getAttribute("aria-label")?.trim() ||
          ids.some(id=>document.getElementById(id)?.textContent?.trim()) ||
          [...(el.labels || [])].some(label=>label.textContent?.trim()) ||
          el.innerText?.trim() || el.getAttribute("alt")?.trim() ||
          el.querySelector("img[alt]")?.getAttribute("alt")?.trim() ||
          (["submit","button","reset"].includes(el.type) && el.value?.trim()));
      };
      const focusable = controls.filter(el => !el.disabled &&
        el.getAttribute("aria-disabled") !== "true" && el.tabIndex >= 0);
      const usableTargets = focusable.every(el => {
        const r = el.getBoundingClientRect();
        // Inline links in prose are excluded from the minimum control-size
        // check. A visible action must otherwise be at least 24px high/wide.
        if (el.matches("a[href]") && el.closest("p,li") &&
            getComputedStyle(el).display === "inline") return true;
        return r.height >= 24 && r.width >= 24;
      });
      // A baseline for keyboard reachability; actual focus-indicator
      // appearance and complete task navigation require independent review.
      const keyboardReachable = focusable.length > 0 &&
        controls.filter(el=>!el.disabled && el.getAttribute("aria-disabled") !== "true")
          .every(el => el.tabIndex >= 0 || el.matches("[role=link],[role=button]") &&
            el.getAttribute("tabindex") === "-1" && !!el.closest("[role=menu],[role=tablist]"));
      const levels = headings.map(level);
      return {
        main_landmark:main.length === 1,
        heading_hierarchy:levels.length > 0 && levels[0] === 1 &&
          levels.filter(n=>n===1).length === 1 &&
          levels.every((n,i)=>Number.isInteger(n) && n>=1 && n<=6 &&
            (i===0 || n<=levels[i-1]+1)),
        named_controls:controls.every(named),
        responsive_layout:document.documentElement.scrollWidth<=document.documentElement.clientWidth+1,
        visible_interactive_targets:usableTargets,
        keyboard_focus:keyboardReachable,
      };
    });
    // Capture actual rendered pixels at each viewport. Retain only a digest.
    // A later authorized private evidence pipeline will retain visual inputs.
    const png = await page.screenshot({type:"png", animations:"disabled",timeout:10000});
    if (new URL(page.url()).origin !== previewOrigin) throw new Error("experience_origin_changed");
    const record={viewport:[viewport.width,viewport.height],
      screenshot_sha256:createHash("sha256").update(png).digest("hex"),checks};
    if (onCapture) await onCapture(record, png);
    surfaces.push(record);
  }
  return {version:1,source:"factory_trusted_chromium",surfaces,visual_review:"not_performed"};
}

/**
 * Capture the exact approved route/state inventory inside a trusted session.
 * The caller owns the private byte sink and the verified fixture/session.
 * Never use candidate-provided paths, tokens, arbitrary URLs, screenshots or
 * an unverified login redirect. This adapter performs no application writes.
 */
export async function collectReviewSurfaces({page, previewOrigin, surfaces, assertFixture, onCapture}) {
  const origin = new URL(previewOrigin);
  if (origin.protocol !== "https:" || origin.origin !== previewOrigin ||
      !Array.isArray(surfaces) || !surfaces.length || surfaces.length>4 ||
      typeof assertFixture!=="function" || typeof onCapture!=="function")
    throw new Error("visual_capture_contract_invalid");
  const keys = new Set();
  for (const s of surfaces) {
    if (!s || typeof s.key!=="string" || !/^[a-z][a-z0-9_-]{0,79}$/.test(s.key) || keys.has(s.key) ||
        typeof s.route!=="string" || !/^\/(?:[A-Za-z0-9_~.-]+\/)*[A-Za-z0-9_~.-]*$/.test(s.route) ||
        s.route.split("/").some(p=>p==="."||p==="..") ||
        typeof s.state!=="string" || !/^[a-z][a-z0-9_-]{0,79}$/.test(s.state) ||
        typeof s.marker!=="string" || !s.marker.trim() || s.marker.length>160 ||
        typeof s.authenticated!=="boolean")
      throw new Error("visual_capture_surface_invalid");
    keys.add(s.key);
  }
  for (const s of surfaces) {
    const target=new URL(s.route,previewOrigin);
    if (target.origin!==previewOrigin || target.pathname!==s.route)
      throw new Error("visual_capture_route_outside_origin");
    const response=await page.goto(target.href,{waitUntil:"domcontentloaded",timeout:45000});
    if (!response || response.status()>=400 || new URL(page.url()).origin!==previewOrigin ||
        new URL(page.url()).pathname!==s.route)
      throw new Error("visual_capture_surface_unavailable");
    // This assertion MUST inspect independently established fixture state,
    // authentication and expected semantic marker, not a model's self-report.
    await assertFixture(page,s);
    await collectExperienceReport(page,previewOrigin,{onCapture:async(record,png)=>{
      const url=new URL(page.url());
      if(url.origin!==previewOrigin || url.pathname!==s.route ||
         !Object.values(record.checks).every(v=>v===true))
        throw new Error("visual_capture_objective_checks_failed");
      await assertFixture(page,s);
      await onCapture({surface_key:s.key,observed_route:s.route,observed_state:s.state,
        authenticated_fixture:s.authenticated,...record},png);
    }});
  }
}
