import { audit } from "./accessibility.mjs";
import { chromium } from "playwright";
import { createServer } from "vite";
import assert from "node:assert/strict";
assert.match(process.env.SV_PORT || "", /^\d+$/);
assert(process.env.SV_PASSWORD);
const server = await createServer({
  define: { "import.meta.env.VITE_API_URL": JSON.stringify("/api/v1") },
  server: { host: "127.0.0.1", port: 4173, strictPort: true,
    proxy: { "/api": { target: "http://127.0.0.1:" + process.env.SV_PORT } } },
});
await server.listen();
let browser;
try {
  browser = await chromium.launch();
  const page = await browser.newPage({ reducedMotion: "reduce", viewport: { width: 1440, height: 1000 } });
  page.setDefaultTimeout(process.env.SV_LOCAL_AI === "1" ? 45000 : 15000);
  const click = name => page.getByRole("button", { name, exact: true }).first().click();
  const nav = name => page.getByRole("button", { name }).first().click();
  const output = process.env.SV_SHOTS || "../docs/acceptance";
  const shot = name => page.screenshot({ path: output + "/" + name + ".png" });
  const visible = name => page.getByText(name, { exact: true }).first().waitFor();
  page.on("response", r => { if (r.status() >= 400) console.log(r.status(), new URL(r.url()).pathname); });
  page.on("pageerror", e => console.log(e.message));
  const theme = process.env.SV_THEME;
  if (theme === "light") await page.addInitScript(() => localStorage.setItem("sv-theme", "daylight"));
  await page.goto("http://127.0.0.1:4173/login");
  await page.getByLabel(/Institutional Email/).fill("demo@example.com");
  await page.getByLabel(/^Password/).fill(process.env.SV_PASSWORD);
  await click("Sign In");
  await page.getByPlaceholder(/Department of Public Health/i).fill("Example Health Council");
  await click("Provision Organization & Activate");
  await visible("Example Health Council");
  await page.reload();
  await visible("Example Health Council");
  await click("My profile");
  await page.getByLabel("Display name").fill("Example Coordinator");
  const saved = page.waitForResponse(r => r.request().method() === "PATCH" && r.url().endsWith("/auth/me"));
  await click("Save profile");
  assert.equal((await (await saved).json()).full_name, "Example Coordinator");
  await nav("Settings");
  await page.getByText("Gmail is not configured on the server.", { exact:true }).waitFor();
  await page.getByLabel("Organization name", {exact:true}).fill("Example Community Council");
  await click("Save profile");
  await visible("Organization profile saved.");
  page.once("dialog", dialog => dialog.accept());
  await click("Repair distribution permissions");
  await visible("Standard distribution permissions are up to date.");
  await page.reload();
  await visible("Example Community Council");
  await nav("Analytics & Reports");
  await page.getByText(/No distribution runs yet/).first().waitFor();
  await shot("empty-analytics");
  await nav("Audience Management");
  await click("Add contact");
  await page.getByLabel("Full name").fill("Asha Example");
  await page.getByLabel("Email address").fill("asha@example.com");
  const demographics = process.env.SANDESHVANI_DEMOGRAPHICS === "1";
  if (demographics) {
    await page.getByLabel("Age", {exact:true}).fill("32");
    await page.getByLabel("Occupation", {exact:true}).fill("Teacher");
    await page.getByLabel("Gender", {exact:true}).fill("Woman");
  }
  await click("Save contact");
  if (demographics) await visible("Teacher");
  await visible("Asha Example");
  await page.locator('input[type=file]').setInputFiles({
    name: "clinic.csv", mimeType: "text/csv",
    buffer: Buffer.from("full_name,email,phone,state_code,city\r\nArun Example,arun@example.com,+12025550123,UP,Meerut\r\n"),
  });
  await page.getByText(/1 of 1 rows processed/).waitFor({ timeout: 15000 });
  await shot("audience");
  await nav("Consent & Suppression");
  for (const [type, decision] of [["processing-basis", "established"], ["channel-events", "granted"]]) {
    await page.getByPlaceholder("Contact name or email").fill("arun@example.com");
    await click("Find contacts");
    await page.getByLabel("Event type", { exact: true }).selectOption(type);
    await page.locator("select[name=audience_member_id]").selectOption({ index: 1 });
    await page.getByPlaceholder("Campaign purpose code").fill("public_awareness");
    await page.getByLabel("Decision", { exact: true }).selectOption(decision);
    await page.getByPlaceholder("Evidence source").fill("demo_fixture");
    await page.getByPlaceholder("Evidence reference").fill("EXAMPLE-01");
    await click("Record event");
    await page.getByText(/Event saved ·/).waitFor();
  }
  async function create(workspace, name, objective) {
    await nav(workspace);
    await page.getByPlaceholder("Record name").fill(name);
    if (objective) await page.getByPlaceholder("Objective").fill(objective);
    await click("Create record");
    await visible("Record created. Save a version below to use it.");
  }
  async function save() {
    await click("Save version");
    await visible("Version saved.");
  }
  await nav("Audience Segmentation");
  await page.getByLabel("Segment name").fill("Active contacts");
  await page.getByLabel("Description").fill("Active clinic audience");
  await click("Preview matches");
  await page.getByText(/2 matches ·/).waitFor();
  await click("Save segment");
  await visible("2 matching recipients");
  await page.reload();
  await nav("Audience Segmentation");
  await visible("2 matching recipients");
  await click("View / edit");
  assert.equal(await page.getByLabel("Segment name").inputValue(),"Active contacts");
  await shot("segment");
  await create("Communication Channels", "Clinic notice");
  await page.getByPlaceholder("Message body").fill("Upcoming community clinic.");
  await save();
  await create("Campaign Management", "Clinic access", "Share clinic hours");
  const gemini = process.env.SV_GEMINI === "1";
  const localAI = gemini || process.env.SV_LOCAL_AI === "1";
  let message = "Visit the public clinic on Monday.";
  if (demographics && !localAI) message = "Visit the clinic on {{date}}.";
  if (localAI) {
    await nav("AI Campaign Assistant");
    await click("Check AI providers");
    await page.getByText(gemini ? /gemini .*reachable/ : /ollama .*reachable/).first().waitFor({ timeout: 15000 });
    for (const [label, value] of [
      [/Campaign Title/, "Clinic access"], [/Campaign Objective/, "Invite residents to a free clinic"],
      [/Event \/ Program Name/, "Open Clinic"], [/Venue \/ Location/, "Town Hall"],
      [/Official Helpline/, "1075"],
    ]) await page.getByLabel(label).first().fill(value);
    const completed = page.waitForResponse(async r => {
      if (!r.url().includes("/ai/jobs/") || !r.ok()) return false;
      return ["completed", "failed"].includes((await r.json()).status);
    }, { timeout: 210000 });
    await click("Generate AI Campaign Draft");
    const job = await (await completed).json();
    assert.equal(job.status, "completed", job.error_code || "generation failed");
    assert.equal(job.result.provider, gemini ? "gemini" : "ollama");
    assert.equal(job.result.variations.length, 3);
    await page.getByText(/Generated Variations/).first().waitFor();
    await page.screenshot({ path: output + "/generation.png", fullPage: true });
    message = job.result.text;
    console.log("Synthetic brief draft", message);
    for (const fact of ["Open Clinic", "2026-12-15", "Town Hall", "Free", "1075"]) {
      assert(message.toLowerCase().includes(fact.toLowerCase()), "Draft omitted " + fact);
    }
    assert(!/<[^>]+>/.test(message));
    assert.equal(new Set(job.result.variations.map(v => v.text)).size, 3);
    await page.getByText("Multilingual Translation", { exact: true }).first().click();
    if (gemini) {
      await page.getByLabel("Source message to translate").fill("Open Clinic at {{location}} on {{date}}. Free. Call 1075.");
    }
    const translation = page.waitForResponse(r => r.url().endsWith("/ai/translate"), {timeout: 75000});
    await click("Translate Content");
    const translationResponse = await translation;
    assert(translationResponse.ok(), "Translation HTTP " + translationResponse.status());
    const translated = await translationResponse.json();
    if (gemini) {
      assert.equal(translated.provider, "gemini");
      assert.deepEqual(translated.translated_text.match(/{{[a-z_]+}}/g)?.sort(), ["{{date}}","{{location}}"]);
    }
    assert(translated.translated_text?.trim());
    console.log("Synthetic brief translation", translated.translated_text);
    assert.match(translated.translated_text, /[\u0900-\u097f]/);
    assert.deepEqual(translated.preservation_warnings, []);
    await page.getByLabel("Translated message output").scrollIntoViewIfNeeded();
    await shot("translation");
    if (gemini) {
      const review = page.waitForResponse(r => r.url().endsWith("/ai/quality-check"));
      await page.getByRole("tab", {name:/Quality & Compliance/}).click();
      const quality = await (await review).json();
      assert(quality.checks?.length);
      console.log("Review warnings",quality.checks.filter(c=>!c.passed).map(c=>c.id));
    }
  }
  await nav("Communication Channels");
  await page.getByLabel("Organization records").selectOption({index:1});
  await page.getByPlaceholder("Message body").fill(message);
  await save();
  await nav("Campaign Management");
  await page.getByLabel("Organization records").selectOption({index:1});
  await page.locator("select[name=segment]").selectOption({ index: 1 });
  await page.locator("select[name=template]").selectOption({ index: 1 });
  if (demographics && !localAI) {
    const date = page.getByLabel(/date.*campaign value/);
    assert.equal(await date.inputValue(),"");
    await date.fill("2026-12-15");
    await visible("Visit the clinic on 2026-12-15.");
    await shot("verified-preview");
  }
  await save();
  await page.getByText(message, {exact:true}).first().waitFor();
  await click("Submit for review");
  await visible("Submitted for independent review.");
  await shot("campaign");
  await nav("AI Campaign Assistant");
  await click("Check AI providers");
  await page.getByText(gemini ? /gemini .*reachable/ : /gemini .*not configured/).first().waitFor();
  await click("My recent AI jobs");
  if (localAI) await page.getByText(/· completed ·/).first().waitFor();
  else await visible("No jobs in this organization.");
  await shot(gemini ? "gemini-providers" : localAI ? "local-providers" : "providers");
  await nav("Audit Logs");
  await click("Load latest 50 audit events");
  await page.getByText(/campaign.version_submitted/).first().waitFor();
  await shot("audit");
  await nav("User & Role Management");
  await page.getByPlaceholder("Registered account email").fill("review@example.com");
  await page.getByLabel("Initial role").selectOption({ label: "Approver" });
  await click("Add registered member");
  await page.getByText(/review@example.com · active/).waitFor();
  const reviewer = await browser.newPage({ reducedMotion: "reduce", viewport: { width: 1440, height: 1000 } });
  reviewer.setDefaultTimeout(process.env.SV_LOCAL_AI === "1" ? 45000 : 15000);
  if (theme === "light") await reviewer.addInitScript(() => localStorage.setItem("sv-theme", "daylight"));
  await reviewer.goto("http://127.0.0.1:4173/login");
  await reviewer.getByLabel(/Institutional Email/).fill("review@example.com");
  await reviewer.getByLabel(/^Password/).fill(process.env.SV_PASSWORD);
  await reviewer.getByRole("button", { name: "Sign In", exact: true }).click();
  await reviewer.getByRole("button", { name: "Approvals Queue" }).first().click();
  await reviewer.getByLabel(/Awaiting review/).check();
  const query = reviewer.getByRole("searchbox", {name:"Find a record"});
  await query.fill("unmatched review");
  await reviewer.getByText("No matching records.").waitFor();
  await query.fill("Clinic access");
  await reviewer.getByRole("button", {name:/Clinic access/}).click();
  await query.clear();
  await reviewer.getByLabel(/Awaiting review/).uncheck();
  if (theme && demographics && !localAI) {
    assert.equal(await reviewer.locator(".rail").getByRole("button", {name:"Settings"}).count(), 0);
    await reviewer.getByPlaceholder("Review rationale").fill("Please clarify the event in the campaign description.");
    await reviewer.getByRole("button", {name:"Request changes"}).click();
    await reviewer.getByText("Decision recorded.").waitFor();
    await reviewer.getByText(/Review · changes_requested/).waitFor();
    await reviewer.screenshot({path:output + "/changes-requested.png"});
    await nav("Campaign Management");
    await page.getByLabel("Organization records").selectOption({index:1});
    await page.getByPlaceholder("Campaign description").fill("Free community clinic at Town Hall");
    await page.locator("select[name=segment]").selectOption({index:1});
    await page.locator("select[name=template]").selectOption({index:1});
    await page.getByLabel(/date.*campaign value/).fill("2026-12-15");
    await save();
    await click("Submit for review");
    await visible("Submitted for independent review.");
    await reviewer.getByRole("button", {name:"Refresh records"}).click();
  }
  await reviewer.getByPlaceholder("Review rationale").fill("Checked against the clinic notice.");
  await reviewer.getByRole("button", { name: "Approve version", exact: true }).click();
  await reviewer.getByText("Decision recorded.").waitFor();
  await reviewer.getByText(/Review · approved/).waitFor();
  await reviewer.screenshot({ path: output + "/approval.png" });
  if (demographics) {
    await nav("Campaign Management");
    await page.getByLabel("Organization records").selectOption({index:1});
    await click("Refresh records");
    await click("Open hybrid simulation");
  } else await nav("Mock Distribution");
  await click("WHATSAPP");
  await click("HI");
  const result = page.waitForResponse(r => r.url().endsWith("/execute"), { timeout: 90000 });
  await click("Run Hybrid Simulation Now");
  const response = await result;
  assert(response.ok(), "Execution HTTP " + response.status());
  const execution = await response.json();
  assert.equal(execution.target_audience_size, 10000);
  await page.getByText(/created for 10,000 recipients/).first().waitFor();
  await shot("simulation");
  await click("Delivery Tracking");
  await click("Events");
  await visible("Delivery Attempts:");
  await shot("tracking");
  assert.equal(execution.status, "completed");
  await click("Analytics");
  await visible("Audience Feedback & Sentiment");
  await page.getByLabel("Select distribution execution", {exact:true}).first().waitFor();
  await page.reload();
  const analytics = page.waitForResponse(r => r.url().endsWith("/analytics/" + execution.id));
  await nav("Analytics & Reports");
  const metrics = await (await analytics).json();
  assert.equal(metrics.total_messages, 10000);
  assert(metrics.total_engagement_events > 0);
  assert(metrics.feedback_summary.total > 0);
  console.log("Persisted analytics", metrics.total_messages, metrics.delivered_count,
    metrics.permanently_failed_count, metrics.total_engagement_events, metrics.feedback_summary.total);
  assert.equal(metrics.delivered_count + metrics.permanently_failed_count, 10000);
  assert.equal(metrics.channel_breakdown[0].delivered, metrics.delivered_count);
  assert.equal(metrics.language_breakdown[0].total_messages, 10000);
  await page.getByText(metrics.delivered_count.toLocaleString() + " delivered", { exact: true }).first().waitFor();
  await page.getByText("Total Messages", { exact: true }).locator("..").getByText("10,000", { exact: true }).waitFor();
  await shot("analytics");
  const report = page.waitForEvent("download");
  await click("Export CSV");
  assert.equal(await (await report).failure(), null);
  await page.getByRole("navigation", { name: "Main Navigation" }).getByRole("button", { name: "Overview" }).click();
  await page.getByText("Simulated messages", { exact: true }).locator("..").getByText("10,000", { exact: true }).waitFor();
  await shot("overview");
  if (theme) {
    await page.getByRole("button", { name: "Toggle sidebar" }).click();
    await page.getByRole("button", { name: "Toggle sidebar" }).click();
    await nav("Audience Management");
    await page.goBack();
    await page.locator('main[data-workspace="overview"]').waitFor();
    await page.goForward();
    await page.locator('main[data-workspace="audience"]').waitFor();
    const items = page.locator(".rail nav button");
    for (const item of await items.all()) {
      const requests = [];
      const track = request => { if (request.url().includes("/api/v1/")) requests.push(request); };
      page.on("request", track);
      await item.click();
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      for (const request of requests) await request.response();
      page.off("request", track);
      await page.waitForFunction(() => !/Loading (distribution|segments|simulation|execution)|Working…/.test(document.querySelector("main").innerText));
      await page.locator("main fieldset:disabled").first().waitFor({state:"hidden"});
      await page.waitForLoadState("networkidle");
      await page.evaluate(() => window.scrollTo(0, 0));
      const id = await page.locator("main").getAttribute("data-workspace");
      if (id === "audit") {
        await click("Load latest 50 audit events");
        await page.getByRole("searchbox").first().waitFor();
      }
      for (const [width, height] of [[1280,800],[1920,1080],[1440,900]]) {
        await page.setViewportSize({width, height});
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), id + " overflow " + width);
      }
      if (id === "audience") await visible("Asha Example");
      if (id === "overview") await page.getByRole("heading", {name:"Recent simulations"}).waitFor();
      if (id === "segments") await visible("2 matching recipients");
      if (id === "analytics") await page.getByText("Total Messages", {exact:true}).first().waitFor();
      if (id === "distribution") await page.getByText("Loading distribution data…").waitFor({state:"hidden"});
      await audit(page, output + "/audit-" + id);
      await page.screenshot({path: output + "/view-" + id + ".png", fullPage:true});
    }
  }
  if (theme) {
    await nav("Audience Management");
    const row = page.getByRole("row").filter({hasText:"Asha Example"});
    await row.getByRole("button",{name:"Edit"}).click();
    await page.getByLabel("Full name").fill("Asha Updated");
    await click("Save contact");
    const updated = page.getByRole("row").filter({hasText:"Asha Updated"});
    await updated.getByRole("button",{name:"Deactivate"}).click();
    await updated.getByRole("button",{name:"Activate",exact:true}).click();
    await updated.getByRole("button",{name:"Deactivate"}).waitFor();
    await nav("Mock Distribution");
    await click("Scheduler");
    await page.getByLabel("Approved Campaign").selectOption({index:1});
    await page.locator('input[type="datetime-local"]').fill("2035-11-10T15:30");
    await click("Save Schedule");
    await click("Pause");
    await click("Resume");
    await page.getByRole("button",{name:"Pause",exact:true}).waitFor();
    await audit(page, output + "/audit-scheduler");
    await shot("scheduler");
    page.once("dialog", dialog => dialog.accept());
    await click("Cancel");
    await page.getByText(/cancelled/i).first().waitFor();
  }
  if (theme && !localAI) {
    // Exercise server-issued roles using the existing synthetic reviewer.
    await nav("User & Role Management");
    const member = page.locator("div.border-t").filter({has:page.locator("p").filter({hasText:"review@example.com"})}).last();
    async function changeRole(action, role) {
      page.once("dialog", dialog => dialog.accept());
      await member.getByRole("button", {name:action + " " + role, exact:true}).click();
      const next = action === "Assign" ? "Revoke" : "Assign";
      await member.getByRole("button", {name:next + " " + role, exact:true}).waitFor();
    }
    const rail = reviewer.locator(".rail");
    const verifyRole = async (name, expected, landing) => {
      await reviewer.reload();
      await reviewer.locator('main[data-workspace="' + landing + '"]').waitFor();
      const links = rail.locator("nav button");
      assert.deepEqual((await links.allTextContents()).sort(), [...expected].sort(), name);
      await reviewer.locator("main fieldset:disabled").first().waitFor({state:"hidden"});
      await reviewer.screenshot({path:output + "/role-" + name + ".png"});
      for (const label of expected) {
        await rail.getByRole("button",{name:label,exact:true}).click();
        await reviewer.locator(".rail [aria-current=page]").filter({hasText:label}).waitFor();
        await reviewer.locator("main fieldset:disabled").first().waitFor({state:"hidden"});
        if (label === "Audience & Contacts") {
          await reviewer.getByText("Asha Updated",{exact:true}).waitFor();
          assert.equal(await reviewer.getByRole("button",{name:"Add contact",exact:true}).count(),name === "manager" ? 1 : 0);
        }
        if (label === "Campaigns") {
          await reviewer.getByLabel("Organization records").waitFor();
          assert.equal(await reviewer.getByRole("button",{name:"Create record",exact:true}).count(),name === "manager" ? 1 : 0);
        }
      }
    };
    const shared = ["Overview","Campaigns","Delivery Analytics"];
    await verifyRole("approver", [...shared,"Approvals Queue"], "approvals");
    await changeRole("Assign","Campaign Manager");
    await changeRole("Revoke","Approver");
    const authors = [...shared,"Audience & Contacts","AI Campaign Assistant"];
    await verifyRole("manager", [...authors,"Segments","Template Library","Mock Distribution"], "campaigns");
    await changeRole("Assign","Communication Team");
    await changeRole("Revoke","Campaign Manager");
    await verifyRole("communications", [...authors,"Posts & Templates"], "content");
  }
  const loggedOut = page.waitForResponse(r => r.url().endsWith("/auth/logout"));
  await click("Sign out");
  assert((await loggedOut).ok());
  await page.getByRole("heading", { name: "Sign In", exact: true }).waitFor();
  await page.reload();
  await page.getByRole("heading", { name: "Sign In", exact: true }).waitFor();
} finally {
  await browser?.close();
  await server.close();
}
