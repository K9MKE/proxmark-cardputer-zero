"use strict";
const $ = (s, r = document) => r.querySelector(s);
const view = $("#view");
const state = { tab: "device", band: "both", features: {}, lastRead: null, stack: [] };

/* ---------- helpers ---------- */
async function api(path, body) {
  const opt = body ? { method: "POST", headers: { "Content-Type": "application/json" },
                       body: JSON.stringify(body) } : {};
  const r = await fetch("/api" + path, opt);
  return r.json();
}
let busyN = 0;
function busy(on, label = "Working…") {
  busyN += on ? 1 : -1; busyN = Math.max(0, busyN);
  $("#busy").hidden = busyN === 0;
  $("#busyLabel").textContent = label;
}
let toastT;
function toast(msg, kind = "") {
  const t = $("#toast"); t.textContent = msg; t.className = "show " + kind;
  clearTimeout(toastT); toastT = setTimeout(() => (t.className = ""), 2600);
}
const esc = s => (s ?? "").toString().replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
async function run(label, path, body, onOk) {
  busy(true, label);
  try {
    const r = await api(path, body);
    if (r.ok) { toast(label + " ✓", "ok"); onOk && onOk(r); }
    else toast(r.error || (label + " failed"), "err");
    return r;
  } catch (e) { toast("Network error", "err"); }
  finally { busy(false); }
}
function pill(key) {
  const f = state.features[key]; if (!f) return "";
  return `<span class="pill ${f.support}">${f.support}</span>`;
}
function featNote(key) {
  const f = state.features[key]; return f ? `<p class="note">ℹ︎ ${esc(f.note)}</p>` : "";
}
function outBox(r) {
  const err = r.error ? `<p class="note" style="color:var(--red)">${esc(r.error)}</p>` : "";
  return err + (r.raw ? `<pre class="out">${esc(r.raw)}</pre>` : "");
}

/* ---------- status bar ---------- */
async function refreshStatus(full) {
  try {
    const s = await api("/status" + (full ? "?full=1" : ""));
    $("#connDot").classList.toggle("on", s.connected);
    const bat = s.battery && (s.battery.pct != null || s.battery.mv != null)
      ? " · 🔋" + (s.battery.pct != null ? s.battery.pct + "%" : s.battery.mv + "mV") : "";
    $("#connLabel").textContent = s.connected
      ? `${s.backend} · ${s.label}${bat} · ${s.library_count} saved`
      : "not connected — tap Device";
    if (s.battery && s.battery.critical) toast("⚠ Proxmark battery critical — charge it", "err");
    return s;
  } catch { $("#connLabel").textContent = "offline"; }
}

/* ---------- tab router ---------- */
const TABS = {};
function go(tab) {
  state.tab = tab; state.stack = [];
  document.querySelectorAll("#tabbar button").forEach(b =>
    b.classList.toggle("active", b.dataset.tab === tab));
  TABS[tab]();
}
function push(renderFn) { state.stack.push(renderFn); renderFn(); }
function back() { state.stack.pop(); const f = state.stack[state.stack.length - 1]; (f || TABS[state.tab])(); }
function backBtn() { return `<button class="back" onclick="back()">‹ Back</button>`; }

/* ---------- DEVICE ---------- */
TABS.device = async () => {
  view.innerHTML = `<div class="card"><h3>Connection</h3><div id="devStatus">loading…</div>
      <button class="btn ghost" onclick="connectNow()">Reconnect (USB)</button></div>
    <div class="card"><h3>About</h3>
      <div class="row"><span class="k">App version</span><span class="v" id="devVer">—</span></div>
      <div class="row"><span class="k">Battery</span><span class="v" id="devBat">—</span></div>
      <div class="row"><span class="k">Client</span><span class="v">Iceman pm3 (PM5)</span></div>
      <div class="row"><span class="k">Library</span><span class="v" id="devLib">—</span></div>
      <p class="note">This page is hosted by your Cardputer. It drives the same
       <b>pm3</b> client the on-device app uses — the phone and the Cardputer share one link.</p></div>`;
  const s = await refreshStatus(true);   // Device tab: pull full hw status once
  $("#devLib").textContent = (s?.library_count ?? 0) + " saved cards";
  if ($("#devVer")) $("#devVer").textContent = "v" + (s?.version ?? "?");
  if ($("#devBat")) {
    const b = s?.battery || {};
    const el = $("#devBat");
    if (b.pct != null || b.mv != null) {
      el.textContent = (b.pct != null ? b.pct + "%" : "") +
        (b.mv != null ? (b.pct != null ? " · " : "") + b.mv + " mV" : "") +
        (b.critical ? "  ⚠ charge!" : "");
      el.style.color = b.critical ? "var(--red)" : (b.pct != null && b.pct <= 20 ? "var(--amber)" : "");
    } else { el.textContent = "—"; }
  }
  const d = s?.device?.raw || "";
  $("#devStatus").innerHTML = s?.connected
    ? `<div class="row"><span class="k">Status</span><span class="v" style="color:var(--green)">Connected</span></div>
       <div class="row"><span class="k">Transport</span><span class="v">${esc(s.backend)}</span></div>
       ${d ? `<pre class="out" style="max-height:34vh">${esc(d)}</pre>` : ""}`
    : `<div class="row"><span class="k">Status</span><span class="v" style="color:var(--red)">Not connected</span></div>
       <p class="note">Plug the Proxmark into the Cardputer (USB Switch = Host) or connect over BLE from the on-device app.</p>`;
};
async function connectNow() { await run("Connect", "/connect", {}); go("device"); }

/* ---------- READ ---------- */
TABS.read = () => {
  const b = state.band;
  view.innerHTML = `
    <div class="seg">
      ${["both", "hf", "lf"].map(x => `<button class="${b === x ? "on" : ""}" onclick="setBand('${x}')">${x.toUpperCase()}</button>`).join("")}
    </div>
    <button class="btn" onclick="doRead()">Read Tag</button>
    <div id="readResult"></div>`;
  if (state.lastRead) renderRead(state.lastRead);
};
function setBand(x) { state.band = x; TABS.read(); }
async function doRead() {
  busy(true, "Reading…");
  try {
    const r = await api("/read", { band: state.band });
    state.lastRead = r;
    renderRead(r);
    toast(r.ok ? "Tag found ✓" : "No tag detected", r.ok ? "ok" : "err");
  } catch { toast("Network error", "err"); } finally { busy(false); }
}
function renderRead(r) {
  const box = $("#readResult"); if (!box) return;
  if (!r.ok || !r.tag) {
    box.innerHTML = `<div class="card"><div class="empty">No tag on the antenna.</div>
      ${r.raw ? `<pre class="out">${esc(r.raw)}</pre>` : ""}</div>`; return;
  }
  const t = r.tag;
  const fields = Object.entries(t.fields || {}).map(([k, v]) =>
    `<div class="row"><span class="k">${esc(k)}</span><span class="v mono">${esc(v)}</span></div>`).join("");
  box.innerHTML = `<div class="card">
      <h3>${esc(t.label)} ${pill("read")}</h3>
      <div class="row"><span class="k">UID</span><span class="v mono">${esc(t.uid) || "—"}</span></div>
      <div class="row"><span class="k">Band</span><span class="v">${esc(t.band)}</span></div>
      ${fields}
      <div class="btnrow">
        <button class="btn small" onclick="saveRead()">Save</button>
        <button class="btn small ghost" onclick="discardRead()">Discard</button>
      </div>
      ${t.cloneable ? "" : `<p class="note">This type isn't directly cloneable; save it to emulate or inspect.</p>`}
      <details style="margin-top:12px"><summary class="note">Raw output</summary><pre class="out">${esc(r.raw)}</pre></details>
    </div>`;
}
async function saveRead() {
  const name = prompt("Name this card:", state.lastRead?.tag?.label + " " + (state.lastRead?.tag?.uid || ""));
  if (name === null) return;
  await run("Save", "/library/save", { name }, () => refreshStatus());
}
function discardRead() { state.lastRead = null; TABS.read(); }

/* ---------- WRITE ---------- */
TABS.write = () => {
  view.innerHTML = `
    ${menuItem("🗂", "Saved cards", "Clone or emulate a card you saved", "writeSaved", "clone")}
    ${menuItem("🏷", "Set UID (magic card)", "Write a chosen UID to a magic card", "writeSetUid", "set_uid")}
    ${menuItem("🔎", "Magic check", "Identify a magic / backdoor card", "writeMagicCheck", "magic_check")}
    ${menuItem("🔗", "NDEF writer", "Write a URL to an NTAG / Ultralight", "writeNdef", "ndef")}
    ${menuItem("⚙️", "Gen4 config", "Read a Gen4 / GTU magic card config", "writeGen4", "gen4")}
    ${menuItem("⚙️", "USCUID-UL config", "Read a magic Ultralight config", "writeUscuid", "uscuid")}`;
};
function menuItem(ic, title, sub, fn, fkey) {
  return `<div class="menu-item" onclick="push(${fn})">
      <div class="lead"><span class="ic">${ic}</span><div><b>${title}</b><small>${sub}</small></div></div>
      ${fkey ? pill(fkey) : ""}</div>`;
}
async function writeSaved() {
  const r = await api("/library");
  const items = r.tags.filter(t => t.cloneable);
  view.innerHTML = backBtn() + `<div class="card"><h3>Saved cards — clone / emulate</h3>
    ${items.length ? items.map(t => `<div class="tile">
        <div class="badge">${esc(t.band)}</div>
        <div class="meta"><b>${esc(t.name)}</b><small>${esc(t.label)} · ${esc(t.uid) || "no uid"}</small></div>
      </div>
      <div class="btnrow"><button class="btn small" onclick="cloneTag('${t.id}')">Clone</button>
        <button class="btn small ghost" onclick="emulateTag('${t.id}')">Emulate</button></div>`).join("")
      : `<div class="empty">No cloneable saved cards yet.</div>`}
    ${featNote("clone")}</div>`;
}
async function cloneTag(id) { await run("Clone", "/clone", { id }); }
async function emulateTag(id) {
  toast("Emulating — present to a reader", "ok");
  await run("Emulate", "/emulate", { id });
}
function writeSetUid() {
  view.innerHTML = backBtn() + `<div class="card"><h3>Set UID ${pill("set_uid")}</h3>
    <label class="fld">New UID (hex)</label><input id="suid" class="mono" placeholder="DEADBEEF">
    <div class="seg" id="sukind">
      <button class="on" onclick="pickKind(this,'classic')">Classic</button>
      <button onclick="pickKind(this,'ul')">UL / NTAG</button></div>
    <label class="fld">SAK (Classic, optional)</label><input id="ssak" class="mono" placeholder="08">
    <label class="fld">ATQA (Classic, optional)</label><input id="satqa" class="mono" placeholder="0004">
    <button class="btn" onclick="doSetUid()">Write UID</button>
    ${featNote("set_uid")}
    <div id="suout"></div></div>`;
  state._kind = "classic";
}
function pickKind(el, k) { state._kind = k; el.parentNode.querySelectorAll("button").forEach(b => b.classList.remove("on")); el.classList.add("on"); }
async function doSetUid() {
  const r = await run("Set UID", "/setuid", {
    uid: $("#suid").value, kind: state._kind, sak: $("#ssak").value, atqa: $("#satqa").value });
  if (r) $("#suout").innerHTML = outBox(r);
}
async function writeMagicCheck() {
  view.innerHTML = backBtn() + `<div class="card"><h3>Magic check ${pill("magic_check")}</h3>
    <p class="note">Place a card on the antenna, then check what magic/backdoor type it is.</p>
    <button class="btn" onclick="doMagic('/magic-check','Magic check')">Check card</button>
    ${featNote("magic_check")}<div id="mcout"></div></div>`;
}
async function doMagic(path, label) {
  const r = await run(label, path, {});
  if (r) $("#mcout") && ($("#mcout").innerHTML = outBox(r));
}
function writeNdef() {
  view.innerHTML = backBtn() + `<div class="card"><h3>NDEF writer ${pill("ndef")}</h3>
    <button class="btn ghost" onclick="doMagic('/ndef-read','NDEF read')">Read NDEF</button>
    <label class="fld">Write URL to NTAG / UL</label><input id="ndurl" placeholder="https://example.com">
    <button class="btn" onclick="doNdefWrite()">Write URL</button>
    ${featNote("ndef")}<div id="mcout"></div></div>`;
}
async function doNdefWrite() { const r = await run("NDEF write", "/ndef-write", { url: $("#ndurl").value }); if (r) $("#mcout").innerHTML = outBox(r); }
async function writeGen4() {
  view.innerHTML = backBtn() + `<div class="card"><h3>Gen4 config ${pill("gen4")}</h3>
    <button class="btn" onclick="doMagic('/gen4','Gen4 config')">Read Gen4 config</button>
    ${featNote("gen4")}<div id="mcout"></div></div>`;
}
async function writeUscuid() {
  view.innerHTML = backBtn() + `<div class="card"><h3>USCUID-UL config ${pill("uscuid")}</h3>
    <button class="btn" onclick="doMagic('/uscuid','USCUID config')">Read config</button>
    ${featNote("uscuid")}<div id="mcout"></div></div>`;
}

/* ---------- LIBRARY ---------- */
TABS.library = async () => {
  const r = await api("/library");
  const list = r.tags;
  view.innerHTML = `
    <input id="libSearch" placeholder="Search saved cards…" oninput="filterLib()">
    <div class="btnrow"><a class="btn small ghost" href="/api/library/export" style="text-align:center;text-decoration:none;line-height:1.2">Export</a>
      <label class="btn small ghost" style="text-align:center">Import<input type="file" accept=".json" hidden onchange="importLib(this)"></label></div>
    <div id="libList" style="margin-top:12px">${list.length ? list.map(libTile).join("") : `<div class="empty">No saved cards yet.<br>Read a tag and tap Save.</div>`}</div>`;
  state._lib = list;
};
function libTile(t) {
  const date = new Date(t.created * 1000).toLocaleDateString();
  return `<div class="tile" onclick="push(()=>libDetail('${t.id}'))">
    <div class="badge">${esc(t.band)}</div>
    <div class="meta"><b>${t.favorite ? "★ " : ""}${esc(t.name)}</b>
      <small>${esc(t.label)} · ${esc(t.uid) || "no uid"} · ${t.keys ? t.keys + " keys · " : ""}${date}</small></div>
    <span class="chev">›</span></div>`;
}
function filterLib() {
  const q = $("#libSearch").value.toLowerCase();
  $("#libList").innerHTML = state._lib.filter(t =>
    (t.name + t.label + t.uid).toLowerCase().includes(q)).map(libTile).join("") || `<div class="empty">No matches.</div>`;
}
function libDetail(id) {
  const t = state._lib.find(x => x.id === id); if (!t) return back();
  view.innerHTML = backBtn() + `<div class="card"><h3>${esc(t.name)}</h3>
    <div class="row"><span class="k">Type</span><span class="v">${esc(t.label)}</span></div>
    <div class="row"><span class="k">Band</span><span class="v">${esc(t.band)}</span></div>
    <div class="row"><span class="k">UID</span><span class="v mono">${esc(t.uid) || "—"}</span></div>
    <div class="row"><span class="k">Keys</span><span class="v">${t.keys}</span></div>
    ${t.cloneable ? `<div class="btnrow"><button class="btn small" onclick="cloneTag('${t.id}')">Clone</button>
      <button class="btn small ghost" onclick="emulateTag('${t.id}')">Emulate</button></div>` : `<p class="note">This type isn't directly cloneable.</p>`}
    <button class="btn ghost" onclick="renameTag('${t.id}')">Rename</button>
    <button class="btn ghost" onclick="favTag('${t.id}')">${t.favorite ? "Unfavorite" : "★ Favorite"}</button>
    <button class="btn danger" onclick="delTag('${t.id}')">Delete</button></div>`;
}
async function renameTag(id) { const n = prompt("New name:"); if (!n) return; await run("Rename", "/library/rename", { id, name: n }); go("library"); }
async function favTag(id) { await api("/library/favorite", { id }); go("library"); }
async function delTag(id) { if (!confirm("Delete this saved card?")) return; await run("Delete", "/library/delete", { id }, () => refreshStatus()); go("library"); }
async function importLib(inp) {
  const f = inp.files[0]; if (!f) return;
  try { const data = JSON.parse(await f.text());
    await run("Import", "/library/import", { tags: data.tags || [] }, () => go("library"));
  } catch { toast("Bad file", "err"); }
}

/* ---------- TOOLS ---------- */
TABS.tools = () => {
  view.innerHTML = `
    ${menuItem("🔑", "Key recovery", "MFKey, hardnested, dictionaries, autopwn", "toolKeys", "autopwn")}
    ${menuItem("〰️", "Low-frequency toolbox", "EM4x05/50, IDTECK, T5577, LF sniff", "toolLf", "lf_toolbox")}
    ${menuItem("🧰", "Utilities", "Gen1a repair, trace, raw console", "toolUtil", "console")}`;
};
function toolKeys() {
  view.innerHTML = backBtn() + `<div class="card"><h3>Key recovery</h3>
    <button class="btn" onclick="doTool('/autopwn','Autopwn',{size:'1k'})">Autopwn (recover + dump)</button>
    <button class="btn ghost" onclick="doTool('/keydict','Key dictionary',{size:'1k'})">Key dictionary check</button>
    <button class="btn ghost" onclick="doTool('/mfkey32','MFKey32 (capture from reader)',{})">Capture key from reader (MFKey32)</button>
    <button class="btn ghost" onclick="doTool('/hardnested','Hardnested',{})">Hardnested</button>
    ${featNote("mfkey32")}${featNote("hardnested")}<div id="tout"></div></div>`;
}
function toolLf() {
  const acts = [["scan", "LF scan"], ["em4x05", "EM4x05 info"], ["em4x69", "EM4x50 info"],
    ["idteck", "IDTECK read"], ["t5_detect", "T5577 detect"], ["t5_clean", "T5577 reset/clean"], ["sniff", "LF sniff"]];
  view.innerHTML = backBtn() + `<div class="card"><h3>LF toolbox ${pill("lf_toolbox")}</h3>
    ${acts.map(([a, l]) => `<button class="btn ghost" onclick="doTool('/lf-toolbox','${l}',{action:'${a}'})">${l}</button>`).join("")}
    ${featNote("lf_toolbox")}<div id="tout"></div></div>`;
}
function toolUtil() {
  view.innerHTML = backBtn() + `<div class="card"><h3>Utilities</h3>
    <button class="btn ghost" onclick="doConsole('hf mf cwipe')">Gen1a repair (cwipe)</button>
    <button class="btn ghost" onclick="doTool('/trace','Trace list',{})">HF emulation / sniff trace</button></div>
    <div class="card"><h3>Raw console ${pill("console")}</h3>
    <input id="cmd" class="mono" placeholder="hw status" onkeydown="if(event.key==='Enter')doConsole()">
    <button class="btn" onclick="doConsole()">Run command</button>
    <div id="tout"></div></div>`;
}
async function doTool(path, label, body) { const r = await run(label, path, body); if (r) { const b = $("#tout"); if (b) b.innerHTML = (r.keys && r.keys.keys && r.keys.keys.length ? `<p class="note">Keys: ${r.keys.keys.length}, sectors: ${r.keys.sectors_found}</p>` : "") + outBox(r); } }
async function doConsole(preset) {
  const cmd = preset || $("#cmd").value;
  if (!cmd) return;
  const r = await run("Console", "/console", { cmd });
  if (r && $("#tout")) $("#tout").innerHTML = outBox(r);
}

/* ---------- boot ---------- */
document.querySelectorAll("#tabbar button").forEach(b =>
  b.addEventListener("click", () => go(b.dataset.tab)));
(async () => {
  try { state.features = await api("/features"); } catch {}
  go("device");
  refreshStatus();
  setInterval(() => { if (state.tab === "device" && state.stack.length === 0) refreshStatus(); else refreshStatus(); }, 8000);
})();
