// Capture harness: opens the BANXUM admin console (preview build, fixture data) on every screen and
// dialog that the manual shows, saves one screenshot for each card or dialog (2x), and records the
// position and text of every element that a figure can point at. Output: figures/<id>.png and
// figures/manifest.json.
//
// Use: serve a preview build (VITE_PREVIEW=true), start Chrome with --remote-debugging-port, then
//   MANUAL_APP_URL=http://127.0.0.1:4173 node scripts/capture.mjs <browser websocket URL>
// The console keeps the open section and record in the address (/admin/<section>/<id>/...), so each
// figure opens its own address. Dialogs that have no address are opened with a click.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.resolve(here, "../figures");
fs.mkdirSync(outDir, { recursive: true });
for (const file of fs.readdirSync(outDir)) if (file.endsWith(".png")) fs.rmSync(path.join(outDir, file));

const APP = (process.env.MANUAL_APP_URL || "http://localhost:5173").replace(/\/$/, "");
const VIEWPORT_W = 1340;
const VIEWPORT_H = 1200;
const SCALE = 2;

const browserWs = process.argv[2];
const ws = new WebSocket(browserWs);
let nextId = 1;
const pending = new Map();
ws.addEventListener("message", (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
});
const send = (method, params = {}, sid) => new Promise((res) => {
  const id = nextId++; pending.set(id, res);
  ws.send(JSON.stringify({ id, method, params, ...(sid ? { sessionId: sid } : {}) }));
});
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

await new Promise((r) => ws.addEventListener("open", r));
const { result: { targetId } } = await send("Target.createTarget", { url: "about:blank" });
const { result: { sessionId: sid } } = await send("Target.attachToTarget", { targetId, flatten: true });
await send("Page.enable", {}, sid);
await send("Runtime.enable", {}, sid);
await send("Emulation.setDeviceMetricsOverride", { width: VIEWPORT_W, height: VIEWPORT_H, deviceScaleFactor: 1, mobile: false }, sid);

const evaluate = async (expression) => {
  const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true }, sid);
  if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 400));
  return r.result?.result?.value;
};
let currentWidth = VIEWPORT_W;
const setWidth = async (width) => {
  if (width === currentWidth) return;
  currentWidth = width;
  await send("Emulation.setDeviceMetricsOverride", { width, height: VIEWPORT_H, deviceScaleFactor: 1, mobile: false }, sid);
};
const open = async (address, wait = 1500) => {
  await send("Page.navigate", { url: APP + address }, sid);
  await sleep(wait);
  await evaluate("window.scrollTo(0, 0)");
};

// In-page helpers: the elements of a figure, with positions relative to the figure (CSS px).
// Only elements that are fully inside the figure are kept (a long dialog scrolls inside itself).
const HELPERS = `
  const vis = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el); return r.width > 4 && r.height > 4 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const txt = (el) => (el.getAttribute('aria-label') || el.textContent || el.placeholder || '').replace(/\\s+/g, ' ').trim().slice(0, 90);
  const collect = (root, clip) => {
    const items = []; const seen = new Set();
    const add = (node, role) => {
      if (!node || seen.has(node) || !vis(node)) return;
      const nr = node.getBoundingClientRect();
      const x = nr.left - clip.left, y = nr.top - clip.top;
      if (y < 0 || x < 0 || y + nr.height > clip.height + 1 || x + nr.width > clip.width + 1) return;
      seen.add(node);
      const t = txt(node);
      if (!t && role !== 'input') return;
      items.push({ role, text: t, x: Math.round(x), y: Math.round(y), w: Math.round(nr.width), h: Math.round(nr.height) });
    };
    root.querySelectorAll('.eyebrow').forEach((n) => add(n, 'eyebrow'));
    root.querySelectorAll('h1,h2,h3,h4').forEach((n) => add(n, 'heading'));
    root.querySelectorAll('.admin-manage-option-title').forEach((n) => add(n, 'action'));
    root.querySelectorAll('thead th').forEach((n) => add(n, 'column'));
    root.querySelectorAll('.field > label, label.field-label, .field-label').forEach((n) => add(n, 'field'));
    root.querySelectorAll('label.check-row, label.admin-checkbox-line, label.admin-switch').forEach((n) => add(n, 'check'));
    root.querySelectorAll('select').forEach((n) => add(n, 'input'));
    root.querySelectorAll('button').forEach((n) => add(n, 'button'));
    root.querySelectorAll('.chip, .pill, .tag, .badge, .admin-pill').forEach((n) => add(n, 'status'));
    root.querySelectorAll('.banner .banner-title, .banner h4, .banner strong').forEach((n) => add(n, 'banner'));
    root.querySelectorAll('.admin-context-bar > span, .admin-context-bar > strong, .admin-review-row > span').forEach((n) => add(n, 'label'));
    root.querySelectorAll('.stat-label, .admin-kpi-label, .kpi-label').forEach((n) => add(n, 'label'));
    return items;
  };`;

const EXTRACT_SCREEN = `(() => { ${HELPERS}
  const content = document.querySelector('.admin-content') || document.querySelector('.admin-main') || document.body;
  const figures = [];
  const push = (el, kind, title) => {
    if (!el || !vis(el)) return;
    const r = el.getBoundingClientRect();
    figures.push({ kind, title: title || '', x: Math.round(r.left + window.scrollX), y: Math.round(r.top + window.scrollY), w: Math.round(r.width), h: Math.round(r.height), items: collect(el, r) });
  };
  const kpi = content.querySelector('.admin-kpi-grid');
  if (kpi) push(kpi, 'kpi', 'Key metrics');
  const queue = content.querySelector('.admin-queue-layout');
  if (queue) push(queue, 'queue', 'Daily dashboard queues');
  [...content.querySelectorAll('.card')].filter((c) => !c.parentElement.closest('.card')).forEach((c) => {
    const h = c.querySelector('h1,h2,h3');
    push(c, 'card', h ? h.textContent.trim() : '');
  });
  return figures;
})()`;

const EXTRACT_MODAL = `(() => { ${HELPERS}
  const all = [...document.querySelectorAll('[role="dialog"].modal, .modal[role="dialog"], .modal')].filter(vis);
  const root = all[all.length - 1];
  if (!root) return null;
  const r = root.getBoundingClientRect();
  return { x: Math.round(r.left + window.scrollX), y: Math.round(r.top + window.scrollY), w: Math.round(r.width), h: Math.round(r.height), items: collect(root, r) };
})()`;

const slugify = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 44);
const manifest = [];
const usedIds = new Set();
const uniqueId = (base) => { let id = base; let n = 2; while (usedIds.has(id)) id = `${base}-${n++}`; usedIds.add(id); return id; };
const section = (key, label) => {
  let s = manifest.find((item) => item.key === key);
  if (!s) { s = { key, label, figures: [] }; manifest.push(s); }
  return s;
};
const shoot = async (id, rect, beyond = true) => {
  const shot = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: beyond, clip: { x: rect.x, y: rect.y, width: rect.w, height: rect.h, scale: SCALE } }, sid);
  if (!shot.result?.data) return false;
  fs.writeFileSync(path.join(outDir, id + ".png"), Buffer.from(shot.result.data, "base64"));
  return true;
};

// A table has a minimum width: a screen with a wide table is captured wider, so that no column is cut.
const captureScreen = async (key, label, address, width = VIEWPORT_W) => {
  await setWidth(width);
  await open(address, 1800);
  const figures = await evaluate(EXTRACT_SCREEN);
  const s = section(key, label);
  for (const f of figures) {
    if (f.w < 40 || f.h < 24) continue;
    const id = uniqueId(`${key}-${slugify(f.title) || f.kind}`);
    if (await shoot(id, f)) s.figures.push({ id, kind: f.kind, title: f.title, cssWidth: f.w, cssHeight: f.h, scale: SCALE, items: f.items });
  }
  console.log(`captured ${key}: ${s.figures.length} figures`);
};

// A dialog: open its address, run the clicks that open it (when it has no address of its own),
// optionally scroll it so that a heading or label is at its top, then capture it.
const captureDialog = async (key, slug, title, address, steps = [], scrollTo = null, width = VIEWPORT_W) => {
  await setWidth(width);
  await open(address, 1600);
  for (const step of steps) { await evaluate(step); await sleep(700); }
  if (scrollTo) {
    await evaluate(`(() => { const all = [...document.querySelectorAll('.modal')]; const m = all[all.length - 1]; if (!m) return false;
      const t = [...m.querySelectorAll('h2,h3,h4,label,legend,strong,th,.se-label')].find((n) => n.textContent.trim().startsWith(${JSON.stringify(scrollTo)}));
      if (!t) return false; m.scrollTop = t.getBoundingClientRect().top - m.getBoundingClientRect().top + m.scrollTop - 70; return true; })()`);
    await sleep(400);
  }
  // Wait until the dialog stops moving (a form can scroll itself into view after it opens).
  let last = "";
  for (let i = 0; i < 10; i++) {
    const now = await evaluate(`(() => { const all = [...document.querySelectorAll('.modal')]; const m = all[all.length - 1];
      return m ? m.scrollTop + ':' + m.scrollHeight + ':' + Math.round(m.getBoundingClientRect().top) : ''; })()`);
    if (now === last) break;
    last = now;
    await sleep(500);
  }
  const fig = await evaluate(EXTRACT_MODAL);
  if (!fig) { console.log("dialog not found:", slug); return; }
  const id = uniqueId(`${key}-${slug}`);
  // A dialog fits in the viewport: capture it without resizing the page, so its scroll stays.
  if (await shoot(id, fig, false)) {
    section(key).figures.push({ id, kind: "modal", title, cssWidth: fig.w, cssHeight: fig.h, scale: SCALE, items: fig.items });
    console.log("captured dialog:", id);
  }
};

// Click helpers (run in the page).
const clickInRow = (rowText, buttonText) => `(() => { const row = [...document.querySelectorAll('tr')].find((r) => r.textContent.includes(${JSON.stringify(rowText)}) && [...r.querySelectorAll('button')].some((b) => b.textContent.trim() === ${JSON.stringify(buttonText)}));
  if (!row) return false; [...row.querySelectorAll('button')].find((b) => b.textContent.trim() === ${JSON.stringify(buttonText)}).click(); return true; })()`;
const clickButton = (text) => `(() => { const b = [...document.querySelectorAll('button')].find((x) => x.textContent.trim() === ${JSON.stringify(text)}); if (b) b.click(); return Boolean(b); })()`;
const clickInDialog = (text) => `(() => { const all = [...document.querySelectorAll('.modal')]; const m = all[all.length - 1]; const b = m && [...m.querySelectorAll('button')].find((x) => x.textContent.trim() === ${JSON.stringify(text)}); if (b) b.click(); return Boolean(b); })()`;

const DRAFT = "loan-seefeld-refi";      // draft, 18.6 engine, refinancing (original schedule)
const PUBLISHED = "loan-zug-park-ii";   // published, 18.6 engine
const LATE = "loan-basel-riverside";    // late, loan before the engine
const DEFAULTED = "loan-luzern-quartier"; // defaulted, loan before the engine
const KYC_TASK = "22222222-2222-4222-8222-222222222222"; // a task with the controls of its record
const INVESTOR = "0d9f2a71-1111-4a52-9d10-visitor00001";
const WIDE = 1800; // Users and the dashboard tables
const LOANS_WIDE = 1600;

await captureScreen("dashboard", "Daily dashboard", "/admin", WIDE);
await captureDialog("dashboard", "withdrawal-drawer", "A withdrawal in its queue", "/admin?queue=withdrawals_requested",
  [`(() => { const r = document.querySelector('.admin-queue-panel tbody tr'); if (r) r.click(); return Boolean(r); })()`], null, WIDE);
await captureScreen("tasks", "Tasks", "/admin/tasks");
await captureDialog("tasks", "task-view", "The task view", `/admin/tasks/${KYC_TASK}`);
await captureDialog("tasks", "new-task", "New admin task", "/admin/tasks", [clickButton("New task")]);
await captureScreen("users", "Users", "/admin/users", WIDE);
await captureDialog("users", "access-controls", "Account access", `/admin/users/${INVESTOR}/access`, [], null, WIDE);
await captureDialog("users", "documents", "Accepted documents", `/admin/users/${INVESTOR}/documents`, [], null, WIDE);
await captureDialog("users", "help-messages", "Help messages", `/admin/users/${INVESTOR}/messages`, [], null, WIDE);
await captureDialog("users", "create-admin", "Create admin user", "/admin/users", [clickButton("Create admin")], null, WIDE);
await captureScreen("compliance", "Compliance", "/admin/compliance");
await captureScreen("finance", "Finance ops", "/admin/finance");
await captureScreen("loans", "Loans", "/admin/loans", LOANS_WIDE);
await captureDialog("loans", "create-borrower", "Create borrower", "/admin/loans", [clickButton("Create borrower")]);
await captureDialog("loans", "edit-borrower", "Edit borrower", "/admin/loans", [clickInRow("Helvetic Wohnbau AG", "Edit")]);
await captureDialog("loans", "edit-borrower-story", "Edit borrower - story and hold", "/admin/loans", [clickInRow("Helvetic Wohnbau AG", "Edit")], "Borrower story");
await captureDialog("loans", "preview-as-investor", "Preview as investor", "/admin/loans", [clickInRow("Helvetic Wohnbau AG", "Preview as investor")]);
await captureDialog("loans", "credit-file", "Credit file", "/admin/loans", [clickInRow("Helvetic Wohnbau AG", "Credit file")]);
await captureDialog("loans", "credit-file-upload", "Credit file - upload a document", "/admin/loans", [clickInRow("Helvetic Wohnbau AG", "Credit file"), clickInDialog("Upload document")], "Documents");
await captureDialog("loans", "create-direct-loan", "Create loan draft", "/admin/loans", [clickButton("Create direct loan")]);
await captureDialog("loans", "edit-loan", "Edit loan", "/admin/loans", [clickInRow("Seefeld refinancing takeover", "Edit")]);
await captureDialog("loans", "edit-loan-terms", "Edit loan - 18.6 terms", "/admin/loans", [clickInRow("Seefeld refinancing takeover", "Edit")], "Payment frequency");
await captureDialog("loans", "create-loan-originator", "Create Loan Originator", "/admin/loans", [clickButton("Create Loan Originator")]);
await captureDialog("loans", "import-originator-claim", "Import originator claim loan", "/admin/loans", [clickButton("Import originator claim loan")]);
await captureDialog("loans", "manage-actions-draft", "Manage loan - actions of a draft", `/admin/loans/${DRAFT}/manage`);
await captureDialog("loans", "manage-actions-late", "Manage loan - actions of a late loan", `/admin/loans/${LATE}/manage`);
await captureDialog("loans", "manage-publish", "Manage loan - publish", `/admin/loans/${DRAFT}/manage/publish`);
await captureDialog("loans", "manage-securities", "Manage loan - securities", `/admin/loans/${PUBLISHED}/manage/securities`);
await captureDialog("loans", "manage-security-form", "Manage loan - add a security", `/admin/loans/${PUBLISHED}/manage/securities`, [clickInDialog("Add a security")], "Security type");
await captureDialog("loans", "manage-coming-soon", "Manage loan - Coming soon", `/admin/loans/${DRAFT}/manage/coming_soon`);
await captureDialog("loans", "manage-expiry", "Manage loan - resolve funding deadline", `/admin/loans/${PUBLISHED}/manage/expiry`);
await captureDialog("loans", "manage-servicing", "Manage loan - record borrower repayment", `/admin/loans/${LATE}/manage/servicing`);
await captureDialog("loans", "manage-late-payments", "Manage loan - late payments and Default", `/admin/loans/${LATE}/manage/late_payments`);
await captureDialog("loans", "manage-recovery", "Manage loan - record a recovery payment", `/admin/loans/${DEFAULTED}/manage/recovery`);
await captureDialog("loans", "manage-status-days", "Manage loan - late and default days", `/admin/loans/${PUBLISHED}/manage/status_days`);
await captureDialog("loans", "manage-terminate", "Manage loan - contract termination", `/admin/loans/${LATE}/manage/terminate`);
await captureDialog("loans", "manage-credit-checks", "Manage loan - checks and updates", `/admin/loans/${PUBLISHED}/manage/credit_checks`);
await captureDialog("loans", "manage-recovery-stages", "Manage loan - recovery stages", `/admin/loans/${LATE}/manage/recovery_stages`);
await captureDialog("loans", "manage-schedule", "Manage loan - repayment schedule", `/admin/loans/${PUBLISHED}/manage/schedule`);
await captureDialog("loans", "manage-history", "Manage loan - loan history", `/admin/loans/${PUBLISHED}/manage/history`);
await captureDialog("loans", "manage-note", "Manage loan - publish a loan note", `/admin/loans/${LATE}/manage/note`);
await captureScreen("reports", "Reports", "/admin/reports");
await captureScreen("qa", "QA mode", "/admin/qa");
await captureScreen("settings", "Superadmin settings", "/admin/settings");

fs.writeFileSync(path.join(outDir, "manifest.json"), JSON.stringify(manifest, null, 2));
console.log("manifest written:", manifest.reduce((n, s) => n + s.figures.length, 0), "figures total");
ws.close();
process.exit(0);
