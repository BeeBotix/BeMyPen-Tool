/* BeMyPen local AI page. Plain JavaScript, no outside libraries, works without internet. */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const ic = (name) => `<svg class="ic" viewBox="0 0 24 24">${window.BMP_ICONS[name] || ""}</svg>`;

const S = {
  view: "chat", status: null,
  chats: [], chat: { id: null, title: "", messages: [], files: [] },
  incog: { messages: [], files: [] },
  classes: [], quick: [], notes: [], cls: null,
  busy: false, ctrl: null, say: "", error: "",
};

/* ---------- talking to BeMyPen ---------- */
async function api(path, body, raw) {
  const opt = body === undefined ? {} : { method: "POST", body: raw ? body : JSON.stringify(body) };
  const res = await fetch(path, opt);
  const data = await res.json().catch(() => ({ error: "BeMyPen did not answer." }));
  if (!res.ok || data.error) throw new Error(data.error || "Request failed");
  return data;
}

async function stream(path, body, onEvent, raw, own) {
  const ctrl = own || (S.ctrl = new AbortController());   // "own": a request with its own stop switch (reading aloud)
  const res = await fetch(path, { method: "POST", body: raw ? body : JSON.stringify(body), signal: ctrl.signal });
  if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.error || "Request failed"); }
  const reader = res.body.getReader(), dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
      if (line) onEvent(JSON.parse(line));
    }
  }
}

/* ---------- Markdown to HTML (escaped first, so answers cannot inject page code) ---------- */
function inline(s) {
  return esc(s)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
}
function md(src) {
  const blocks = [];
  src = String(src).replace(/```([\w+#.-]*)[^\n]*\n([\s\S]*?)(?:```|$)/g, (m, lang, code) => {
    blocks.push({ lang, code: code.replace(/\n$/, "") });
    return `\n@@CODE${blocks.length - 1}@@\n`;
  });
  const out = []; let list = "";
  const close = () => { if (list) { out.push(`</${list}>`); list = ""; } };
  for (const raw of src.split("\n")) {
    const line = raw.trim();
    const code = line.match(/^@@CODE(\d+)@@$/);
    const bullet = line.match(/^[-*•]\s+(.*)/), num = line.match(/^\d+[.)]\s+(.*)/), head = line.match(/^#{1,4}\s+(.*)/);
    if (code) {
      close(); const b = blocks[+code[1]];
      out.push(`<div class="code"><div class="bar"><span>${esc(b.lang || "code")}</span>` +
        `<button class="btn small" onclick="A.copyCode(this)">${ic("copy")} Copy</button></div><pre><code>${esc(b.code)}</code></pre></div>`);
    } else if (bullet || num) {
      const want = bullet ? "ul" : "ol";
      if (list !== want) { close(); out.push(`<${want}>`); list = want; }
      out.push(`<li>${inline((bullet || num)[1])}</li>`);
    } else if (!line) { close(); }
    else if (head) { close(); out.push(`<h3>${inline(head[1])}</h3>`); }
    else { close(); out.push(`<p>${inline(line)}</p>`); }
  }
  close();
  return out.join("");
}

/* ---------- pieces of the page ---------- */
const NAV = [["chat", "chat", "Chat"], ["incog", "incognito", "Incognito"], ["room", "mic", "Chat room"], ["visual", "image", "Visualizer"], ["tg", "send", "Telegram"], ["class", "teacher", "Classroom"], ["models", "chip", "Models"]];

function renderNav() {
  $("#nav").innerHTML = NAV.map(([key, icon, text]) =>
    `<button class="${S.view === key ? "on" : ""}" onclick="A.go('${key}')">${ic(icon)}<span>${text}</span></button>`).join("");
}

function renderEngine() {
  const st = S.status;
  if (!st) { $("#engine").innerHTML = ""; return; }
  let line, dot = "";
  if (!st.engine) line = "Not installed. Open Models.";
  else if (st.busy) { line = "Working..."; dot = "busy"; }
  else if (st.loaded) { line = "Loaded in memory"; dot = "on"; }
  else line = "Asleep, uses no memory";
  $("#engine").innerHTML = `<b>LOCAL AI</b><span class="dot ${dot}"></span>${esc(line)}` +
    (st.model ? `<div title="${esc(st.model)}" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(st.model)}</div>` : "") +
    (st.loaded ? `<button class="btn small" onclick="A.unload()">${ic("power")} Unload now</button>` : "") +
    `<div id="sidedl" style="margin-top:8px;color:var(--red-hi)">${sideDownload()}</div>`;
}

/* ---------- download progress (updated in place, so the page never jumps) ---------- */
const DL = { file: "", samples: [] };   // recent (time, megabytes) points of the running download, for the speed
function dlNumbers(dl) {
  const m = /([\d.]+) of ([\d.]+) (GB|MB)/.exec(dl.text || "");
  if (!m) return null;
  const unit = m[3] === "GB" ? 1000 : 1, done = parseFloat(m[1]) * unit, total = parseFloat(m[2]) * unit;
  return total > 0 ? { done, total, pct: Math.min(100, Math.round(done / total * 100)) } : null;
}
function dlTrack(dl) {
  if (!dl.active) { DL.file = ""; DL.samples = []; return; }
  if (DL.file !== dl.file) { DL.file = dl.file; DL.samples = []; }
  const n = dlNumbers(dl), last = DL.samples[DL.samples.length - 1];
  if (n && (!last || last[1] !== n.done)) { DL.samples.push([Date.now() / 1000, n.done]); if (DL.samples.length > 12) DL.samples.shift(); }
}
function dlSpeed(n) {   // "3.2 MB/s, about 12 min left" once there is enough to measure
  const a = DL.samples[0], b = DL.samples[DL.samples.length - 1];
  if (!n || !a || b[0] - a[0] < 4 || b[1] <= a[1]) return "";
  const speed = (b[1] - a[1]) / (b[0] - a[0]), left = (n.total - n.done) / speed;
  const time = left < 90 ? "about a minute left" : left < 5400 ? `about ${Math.round(left / 60)} min left` : `about ${(left / 3600).toFixed(1)} hours left`;
  return `${speed >= 10 ? Math.round(speed) : speed.toFixed(1)} MB/s, ${time}`;
}
function downloadHTML(dl) {
  if (dl.active) {
    const n = dlNumbers(dl), speed = dlSpeed(n);
    return `<p style="margin:10px 0 6px">${esc(dl.text)}${n ? ` <b>(${n.pct}%)</b>` : ""}${speed ? ` <span class="muted">- ${esc(speed)}</span>` : ""}</p>` +
      (n ? `<div style="height:6px;background:var(--line)"><div style="height:6px;width:${n.pct}%;background:var(--red)"></div></div>` : "") +
      `<p class="muted" style="margin:8px 0 0">One download runs at a time, so the other Download buttons stay off until this one is finished. ` +
      `You can use the other pages meanwhile. Keep BeMyPen running.</p>`;
  }
  if (dl.error) return dl.error === "cancelled" ? `<p class="muted">The download was cancelled.</p>` : `<p class="err">Download failed: ${esc(dl.error)}</p>`;
  return dl.text ? `<p class="muted">${esc(dl.text)}</p>` : "";
}
function sideDownload() {
  const dl = (S.status && S.status.download) || {};
  if (!dl.active) return "";
  const n = dlNumbers(dl);
  return `Downloading${n ? " " + n.pct + "%" : "..."}`;
}
function paintDownload() {   // called on every status check: only these small parts change
  const dl = (S.status && S.status.download) || {};
  document.querySelectorAll(".dl").forEach((el) => { el.innerHTML = downloadHTML(dl); });
  const side = $("#sidedl"); if (side) side.textContent = sideDownload();
}

function messageHTML(who, cls, text, isUser, extra) {
  const listen = isUser ? "" : `<div class="tools" style="margin-top:6px"><button class="btn small" title="Listen to this answer" onclick="Say.toggle(this)">${ic("speaker")}</button></div>`;
  return `<div class="msg ${cls}"><div class="who">${who}</div><div class="body">${isUser ? esc(text) : (text ? md(text) : '<span class="muted">Thinking...</span>')}</div>${extra || ""}${listen}</div>`;
}

/* ---------- Listen: the speaker icon under an answer reads it aloud ---------- */
const Say = {
  btn: null, ctrl: null, sources: [], next: 0, pending: 0, streaming: false,
  toggle(btn) {
    const same = Say.btn === btn;
    Say.stop();
    if (same) return;
    const body = btn.closest(".msg").querySelector(".body");
    const text = (body ? body.innerText : "").trim();
    if (!text || text === "Thinking...") return;
    Say.btn = btn; btn.innerHTML = ic("stop"); btn.title = "Stop reading"; btn.classList.add("outline");
    if (V.voice === "quick" || !(S.status && S.status.natural_voice)) return Say.browser(text);
    Say.natural(text);
  },
  browser(text) {   // the quick Windows voice needs no help from BeMyPen
    if (!window.speechSynthesis) return Say.stop();
    const mine = Say.btn, u = new SpeechSynthesisUtterance(text);
    u.onend = u.onerror = () => { if (Say.btn === mine) Say.stop(); };
    window.speechSynthesis.speak(u);
  },
  async natural(text) {
    const mine = Say.btn, out = V.sound();
    Say.ctrl = new AbortController(); Say.next = 0; Say.pending = 0; Say.streaming = true;
    let order = Promise.resolve();   // sentences are placed one behind the other, in the order they were written
    try {
      await stream("/api/speak", { text }, (ev) => {
        if (ev.speak) { const u = new SpeechSynthesisUtterance(ev.speak); Say.pending++; u.onend = u.onerror = () => Say.ended(mine); window.speechSynthesis.speak(u); }
        else if (ev.audio) {
          const raw = atob(ev.audio), bytes = new Uint8Array(raw.length);
          for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
          const ready = out.decodeAudioData(bytes.buffer).catch(() => null);
          Say.pending++;
          order = order.then(() => ready).then((buf) => {
            if (Say.btn !== mine || !buf) return Say.ended(mine);
            const src = out.createBufferSource(); src.buffer = buf; src.connect(out.destination);
            const at = Math.max(out.currentTime + 0.03, Say.next); Say.next = at + buf.duration;
            src.onended = () => Say.ended(mine); Say.sources.push(src); src.start(at);
          });
        }
        else if (ev.error) throw new Error(ev.error);
      }, false, Say.ctrl);
    } catch (e) {
      if (e.name !== "AbortError" && Say.btn === mine) { S.error = e.message; const el = $("#say"); if (el) { el.textContent = e.message; el.className = "say err"; } }
    }
    if (Say.btn === mine) { Say.streaming = false; if (!Say.pending) Say.stop(); }
  },
  ended(mine) { if (Say.btn !== mine) return; Say.pending--; if (Say.pending <= 0 && !Say.streaming) Say.stop(); },
  stop() {
    if (Say.ctrl) Say.ctrl.abort();
    for (const src of Say.sources) { src.onended = null; try { src.stop(); } catch (e) { /* not started */ } }
    if (window.speechSynthesis) window.speechSynthesis.cancel();
    if (Say.btn && Say.btn.isConnected) { Say.btn.innerHTML = ic("speaker"); Say.btn.title = "Listen to this answer"; Say.btn.classList.remove("outline"); }
    Say.btn = null; Say.ctrl = null; Say.sources = []; Say.pending = 0; Say.streaming = false;
  },
};
window.Say = Say;

function composerHTML(placeholder, quick) {
  const q = (quick || []).map((name) => `<button class="btn small" ${S.busy ? "disabled" : ""} data-q="${esc(name)}" onclick="A.quick(this.dataset.q)">${esc(name)}</button>`).join("");
  return `<div class="say" id="say">${esc(S.error || S.say)}</div><div class="composer"><div class="inner">` +
    (q ? `<div class="quick">${q}</div>` : "") +
    `<div class="row"><textarea id="box" rows="1" placeholder="${esc(placeholder)}" onkeydown="A.key(event)" oninput="A.grow(this)"></textarea>` +
    (S.busy ? `<button class="btn outline" onclick="A.stop()">${ic("stop")} Stop</button>`
            : `<button class="btn red" id="send" onclick="A.send()">${ic("send")} Send</button>`) +
    `</div></div></div>`;
}

function sourcesHTML(list) { return list && list.length ? `<div class="src">Looked at: ${list.map(esc).join(", ")}</div>` : ""; }
function pickers(id, action) {   // hidden inputs for "Add files" and "Add folder"
  return `<input id="${id}" type="file" multiple hidden onchange="${action}(this)">` +
    `<input id="${id}dir" type="file" webkitdirectory multiple hidden onchange="${action}(this, true)">`;
}
function attachHTML(conv) {
  const chips = conv.files.map((f) => `<span class="file">${esc(f.name)}<button title="Remove" data-id="${esc(f.id)}" onclick="A.detach(this.dataset.id)">${ic("close")}</button></span>`).join("");
  return `<div class="files"><div class="row" style="align-items:center;flex-wrap:wrap"><span class="cap">Study files (${conv.files.length})</span>` +
    `<button class="btn small purple" ${S.busy ? "disabled" : ""} onclick="document.getElementById('att').click()">${ic("clip")} Add files</button>` +
    `<button class="btn small" ${S.busy ? "disabled" : ""} onclick="document.getElementById('attdir').click()">${ic("folder")} Add folder</button>` +
    pickers("att", "A.attach") + `<span class="muted" id="upmsg">${conv.files.length ? "" : "PDF, Word, PowerPoint or text. The AI answers from them and can teach you from them."}</span></div>` +
    (chips ? `<div class="list2">${chips}</div>` : "") + `</div>`;
}

function chatView(incognito) {
  const conv = incognito ? S.incog : S.chat;
  const msgs = conv.messages.map((m) => m.role === "user" ? messageHTML("YOU", "user", m.content, true) : messageHTML("BEMYPEN", "ai", m.content, false, sourcesHTML(m.sources))).join("");
  const empty = incognito
    ? `<div class="empty"><h2>Incognito chat</h2><p>Ask anything. This conversation is not saved anywhere. It is gone when you press Clear, reload or close this page.</p></div>`
    : `<div class="empty"><h2>Ask anything</h2><p>Programming help, explanations, quick questions. The answer is written by the AI model on your own PC. Chats here are saved in the list on the left.</p></div>`;
  const list = incognito ? "" : `<div class="col"><div class="head"><span class="cap">Chats</span>` +
    `<button class="btn small" onclick="A.newChat()">${ic("plus")} New</button></div><div class="list">` +
    S.chats.map((c) => `<div class="item ${c.id === S.chat.id ? "on" : ""}" onclick="A.openChat('${c.id}')"><span>${esc(c.title)}</span>` +
      `<button class="x" title="Delete" onclick="event.stopPropagation();A.delChat('${c.id}')">${ic("trash")}</button></div>`).join("") +
    `</div></div>`;
  return list + `<div class="pane"><div class="top"><h1>${incognito ? "Incognito" : esc(S.chat.title || "New chat")}</h1>` +
    (incognito ? `<button class="btn small" onclick="A.clearIncog()">${ic("trash")} Clear</button>` : "") + `</div>` +
    (incognito ? `<div class="banner">Incognito: nothing from this chat is written to disk.</div>` : "") + attachHTML(conv) +
    `<div class="msgs" id="msgs"><div class="inner">${msgs || empty}</div></div>` +
    composerHTML(incognito ? "Ask anything (not saved)" : "Ask anything") + `</div>`;
}

function classView() {
  const list = `<div class="col"><div class="head"><span class="cap">Classes</span>` +
    `<button class="btn small" onclick="A.newClass()">${ic("plus")} New</button></div><div class="list">` +
    S.classes.map((c) => `<div class="item ${S.cls && c.id === S.cls.id ? "on" : ""}" onclick="A.openClass('${c.id}')">` +
      `<span>${esc(c.name)}<small>${c.files} file${c.files === 1 ? "" : "s"}</small></span>` +
      `<button class="x" title="Delete class" onclick="event.stopPropagation();A.delClass('${c.id}')">${ic("trash")}</button></div>`).join("") +
    `</div></div>`;
  if (!S.cls) {
    return list + `<div class="pane"><div class="msgs"><div class="empty"><h2>Classroom</h2>` +
      `<p>Make a class, add your study material (PDF, Word, PowerPoint, text, or your BeMyPen notes), and Teacher will teach you from it, answer your questions and quiz you.</p>` +
      `<p><button class="btn red" onclick="A.newClass()">${ic("plus")} New class</button></p></div></div></div>`;
  }
  const c = S.cls;
  const files = c.files.map((f) => `<span class="file">${esc(f.name)}<button title="Remove" data-n="${esc(f.name)}" onclick="A.delFile(this.dataset.n)">${ic("close")}</button></span>`).join("");
  const notes = S.notes.length ? `<select id="note" onchange="A.addNote(this)"><option value="">Add from my notes...</option>` +
    S.notes.map((n) => `<option>${esc(n)}</option>`).join("") + `</select>` : "";
  const msgs = c.chat.map((t) => messageHTML("YOU", "user", t.q, true) +
    messageHTML("TEACHER", "teacher", t.a, false, t.sources && t.sources.length ? `<div class="src">Looked at: ${t.sources.map(esc).join(", ")}</div>` : "")).join("");
  const empty = c.files.length
    ? `<div class="empty"><h2>Teacher is ready</h2><p>Ask a question about your material, or press Teach me to start a lesson.</p></div>`
    : `<div class="empty"><h2>Add your material</h2><p>Upload the files you want to learn from. Teacher reads them and answers only after you add at least one.</p></div>`;
  return list + `<div class="pane"><div class="top"><h1>${esc(c.name)}</h1>` +
    `<button class="btn small" onclick="A.clearClassChat()">${ic("trash")} Clear chat</button></div>` +
    `<div class="files"><div class="row" style="align-items:center;flex-wrap:wrap"><span class="cap">Material (${c.files.length})</span>` +
    `<button class="btn small purple" onclick="document.getElementById('up').click()">${ic("export")} Add files</button>` +
    `<button class="btn small" onclick="document.getElementById('updir').click()">${ic("folder")} Add folder</button>${notes}` +
    pickers("up", "A.upload") + `<span class="muted" id="upmsg"></span></div>` +
    (files ? `<div class="list2">${files}</div>` : "") + `</div>` +
    `<div class="msgs" id="msgs"><div class="inner">${msgs || empty}</div></div>` +
    composerHTML("Ask Teacher about this material", c.files.length ? S.quick : []) + `</div>`;
}

function modelsView() {
  const st = S.status || { models: [], offers: [], download: {} };
  const dl = st.download || {};
  const rows = st.models.map((m) => `<div class="model"><div class="name">${esc(m.file)}<small>${m.gb} GB</small></div>` +
    (m.active ? `<span class="tag">IN USE</span>` : `<button class="btn small" data-f="${esc(m.file)}" onclick="A.useModel(this.dataset.f)">Use this</button>`) + `</div>`).join("");
  const offers = (st.offers || []).map((o) => `<div class="model"><div class="name">${esc(o.name)}<small>${o.gb} GB - ${esc(o.note)}</small></div>` +
    (o.installed ? `<span class="tag">INSTALLED</span>` : `<button class="btn small" ${dl.active ? "disabled" : ""} data-u="${esc(o.url)}" onclick="A.download(this.dataset.u)">${ic("download")} Download</button>`) + `</div>`).join("");
  const cancel = `<button class="btn small" onclick="A.cancelDownload()">Cancel the download</button>`;
  const progress = `<div class="dl">${downloadHTML(dl)}</div>` + (dl.active ? `<p style="margin:10px 0 0">${cancel}</p>` : "");
  const topCard = dl.active ? `<div class="card" style="border-left:3px solid var(--red)"><span class="cap">Download in progress</span>` +
    `<div class="dl">${downloadHTML(dl)}</div><p style="margin:10px 0 0">${cancel}</p></div>` : "";
  return `<div class="page"><div class="inner"><h1>Models</h1><p class="lead">The AI models on this PC. All of them live in one folder.</p>${topCard}` +
    (st.engine_installed ? "" : `<div class="card"><span class="cap">AI engine</span><p>The engine that runs the models (llama.cpp) is not installed yet.</p>` +
      `<button class="btn red" ${dl.active ? "disabled" : ""} onclick="A.installEngine()">${ic("download")} Install the AI engine</button></div>`) +
    `<div class="card"><span class="cap">Installed models</span>${rows || '<p class="muted">No model yet. Download one below, or copy a .gguf file into the models folder.</p>'}` +
    `<p style="margin-top:12px"><button class="btn small" onclick="A.openFolder('models')">${ic("folder")} Open the models folder</button> ` +
    `<span class="muted">${esc(st.models_folder || "")}</span></p></div>` +
    `<div class="card"><span class="cap">Ready-made choices</span>${offers}</div>` +
    `<div class="card"><span class="cap">Add any model from a link</span>` +
    `<p>Found a model you want to try? Paste the link to its <b>.gguf</b> file (for example from Hugging Face) and BeMyPen downloads it into the models folder. BeMyPen adds no filter of its own: the model you choose decides how it answers.</p>` +
    `<div class="row"><input type="text" id="murl" placeholder="https://huggingface.co/.../model-name.Q4_K_M.gguf">` +
    `<button class="btn purple" ${dl.active ? "disabled" : ""} onclick="A.download(document.getElementById('murl').value)">${ic("download")} Download</button></div>` +
    `<p class="muted" style="margin-top:10px">Browse models: <a href="https://huggingface.co/models?library=gguf" target="_blank" rel="noopener noreferrer">huggingface.co/models?library=gguf</a>. ` +
    `Sizes up to about your RAM plus graphics card memory work; bigger is slower.</p>${progress}<p class="err" id="merr"></p></div>` +
    `<div class="card"><span class="cap">Memory</span><p>The model is loaded when you ask something and unloaded after ${esc(st.idle_minutes)} idle minutes. ` +
    `It uses the graphics card first and normal memory (RAM) for the rest. Press Unload now on the left to free the memory at once. ` +
    `To switch this page off completely, use the AI web page screen inside BeMyPen.</p></div></div></div>`;
}

function render() {
  Say.stop();
  renderNav(); renderEngine();
  const keep = $("#box") ? $("#box").value : "";
  const keepUrl = $("#murl") ? $("#murl").value : "";
  const old = $("#view .page"), same = S.view === shownView;
  const keepTop = old && same ? old.scrollTop : 0;
  const inUrl = same && document.activeElement && document.activeElement.id === "murl";
  shownView = S.view;
  $("#view").innerHTML = S.view === "chat" ? chatView(false) : S.view === "incog" ? chatView(true) : S.view === "room" ? roomView()
    : S.view === "visual" ? visualView() : S.view === "tg" ? telegramView() : S.view === "class" ? classView() : modelsView();
  const box = $("#box");
  if (box) { box.value = keep; A.grow(box); if (!S.busy) box.focus(); }
  if ($("#murl")) { $("#murl").value = keepUrl; if (inUrl) $("#murl").focus(); }
  if (S.view === "visual") Z.paint();
  if (S.view === "room") { V.paint(); if (!V.raf) V.raf = requestAnimationFrame(V.draw); }
  const page = $("#view .page");
  if (page) page.scrollTop = keepTop;
  bottom(true);
}
let shownView = "";
function bottom(force) {
  const m = $("#msgs");
  if (m && (force || m.scrollHeight - m.scrollTop - m.clientHeight < 160)) m.scrollTop = m.scrollHeight;
}
function live(text) {  // update only the answer being written, so typing and scrolling are not disturbed
  const bodies = document.querySelectorAll("#msgs .msg .body");
  if (bodies.length) { bodies[bodies.length - 1].innerHTML = text ? md(text) : '<span class="muted">Thinking...</span>'; bottom(false); }
}
function say(text, isError) { S.say = isError ? "" : text; S.error = isError ? text : ""; const el = $("#say"); if (el) { el.textContent = text; el.className = "say" + (isError ? " err" : ""); } }

let lastModels = "";
async function refreshStatus() {
  try {
    S.status = await api("/api/status");
    const dl = S.status.download || {};
    dlTrack(dl); renderEngine();
    // the progress text changes every few seconds; it is painted in place and is not a reason to redraw
    const now = JSON.stringify([S.status.models, !!dl.active, dl.file, dl.error, dl.active ? "" : dl.text, S.status.engine_installed, S.status.offers, S.status.visual]);
    if (S.view === "models" || (S.view === "visual" && !Z.busy)) { if (now !== lastModels && lastModels) render(); else paintDownload(); }
    lastModels = now;
  } catch (e) { /* BeMyPen was closed */ }
}
async function loadChats() { S.chats = await api("/api/chats"); }
async function loadClasses() { const d = await api("/api/classes"); S.classes = d.classes; S.quick = d.quick; S.notes = d.notes; }

/* ---------- actions ---------- */
/* ---------- Chat room: you talk, BeMyPen listens and answers aloud ---------- */
const V = {
  sid: Math.random().toString(36).slice(2), msgs: [], cls: "", files: [],
  on: false, state: "off", note: "", stream: null, ctx: null, node: null,
  frames: [], pre: [], talking: false, held: false, voiced: 0, quiet: 0, noise: 0.004,
  queue: [], audio: null, turnDone: true, ctrl: null,
  voice: (() => { try { return localStorage.getItem("bmp-voice") || "natural"; } catch (e) { return "natural"; } })(),
  out: null, meter: null, level: 0, amp: 0.02, spin: 0, dots: null, raf: 0,
  LABEL: { off: "Microphone off", listening: "Listening - just talk", hearing: "Hearing you...", thinking: "Thinking...", speaking: "Speaking..." },

  paint() {   // only the small parts that change while talking, so the page stays still
    const st = $("#rstate"); if (st) st.textContent = V.LABEL[V.state];
    const nt = $("#rnote"); if (nt) nt.textContent = V.note;
    const sw = $("#rswitch");
    if (sw) { sw.innerHTML = ic(V.on ? "mic" : "micoff"); sw.className = "btn " + (V.on ? "red" : ""); sw.title = V.on ? "Microphone is on - click to switch it off" : "Microphone is off - click to start talking"; }
    const it = $("#rcut"); if (it) it.style.visibility = V.state === "thinking" || V.state === "speaking" ? "visible" : "hidden";
  },
  set(state, note) { V.state = state; if (note !== undefined) V.note = note; V.paint(); },

  async start() {
    if (V.on) return;
    try {
      V.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    } catch (e) {
      V.set("off", "The browser did not give access to the microphone. Allow the microphone for this page (the icon left of the address) and try again.");
      return;
    }
    const AC = window.AudioContext || window.webkitAudioContext;
    try { V.ctx = new AC({ sampleRate: 16000 }); } catch (e) { V.ctx = new AC(); }
    const src = V.ctx.createMediaStreamSource(V.stream);
    V.node = V.ctx.createScriptProcessor(2048, 1, 1);
    const mute = V.ctx.createGain(); mute.gain.value = 0;
    src.connect(V.node); V.node.connect(mute); mute.connect(V.ctx.destination);
    V.node.onaudioprocess = (e) => V.frame(new Float32Array(e.inputBuffer.getChannelData(0)));
    V.on = true; V.reset(); V.set("listening", "");
    V.sound();
    fetch(`/api/voice/warm?voice=${V.voice === "quick" ? "browser" : "natural"}`, { method: "POST", body: "{}" }).catch(() => {});   // load the parts while you think
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();   // so the space bar is free for hold-to-talk
  },
  stop() {
    V.cut(true);
    if (V.node) { V.node.onaudioprocess = null; V.node.disconnect(); }
    if (V.stream) V.stream.getTracks().forEach((t) => t.stop());
    if (V.ctx) V.ctx.close();
    V.node = V.stream = V.ctx = null; V.on = false; V.level = 0; V.set("off", "");
  },
  sound() {   // where BeMyPen's voice is played; its loudness moves the ball
    if (!V.out) {
      const AC = window.AudioContext || window.webkitAudioContext;
      V.out = new AC(); V.meter = V.out.createAnalyser(); V.meter.fftSize = 512; V.meter.connect(V.out.destination);
    }
    if (V.out.state === "suspended") V.out.resume();
    return V.out;
  },
  reset() { V.frames = []; V.pre = []; V.talking = false; V.voiced = 0; V.quiet = 0; },

  frame(f) {   // called about 8 times a second with the newest microphone sound
    let sum = 0; for (let i = 0; i < f.length; i++) sum += f[i] * f[i];
    const rms = Math.sqrt(sum / f.length), secs = f.length / V.ctx.sampleRate;
    V.level = rms;
    if (V.state !== "listening" && V.state !== "hearing") return;      // not while BeMyPen thinks or speaks
    const loud = rms > Math.max(0.015, V.noise * 3.5);
    if (V.held) { V.frames.push(f); return; }
    if (!V.talking) {
      if (!loud) V.noise = 0.95 * V.noise + 0.05 * rms;                 // learn how loud the room is
      V.pre.push(f); if (V.pre.length > 4) V.pre.shift();              // keep half a second from before the first word
      V.voiced = loud ? V.voiced + 1 : 0;
      if (V.voiced >= 2) { V.talking = true; V.frames = V.pre.slice(); V.quiet = 0; V.set("hearing", ""); }
      return;
    }
    V.frames.push(f);
    V.quiet = loud ? 0 : V.quiet + secs;
    const total = V.frames.length * secs;
    if (V.quiet >= 1.0 || total > 45) V.finish(total - V.quiet < 0.35);  // a second of silence ends your turn
  },
  hold(down) {   // hold-to-talk, for noisy rooms: record while the button or the space bar is held
    if (!V.on || (V.state !== "listening" && V.state !== "hearing")) return;
    if (down && !V.held) { V.held = true; V.frames = []; V.set("hearing", ""); }
    else if (!down && V.held) { V.held = false; V.finish(V.frames.length * 2048 / V.ctx.sampleRate < 0.35); }
  },
  finish(tooShort) {
    const frames = V.frames; V.reset();
    if (tooShort) { V.set("listening", ""); return; }
    let n = 0; for (const f of frames) n += f.length;
    let all = new Float32Array(n), at = 0; for (const f of frames) { all.set(f, at); at += f.length; }
    const rate = V.ctx.sampleRate;
    if (rate !== 16000) {   // browsers that do not record at 16 kHz: convert here
      const out = new Float32Array(Math.floor(all.length * 16000 / rate));
      for (let i = 0; i < out.length; i++) { const x = i * rate / 16000, a = Math.floor(x), b = Math.min(a + 1, all.length - 1); out[i] = all[a] + (all[b] - all[a]) * (x - a); }
      all = out;
    }
    const pcm = new Int16Array(all.length);
    for (let i = 0; i < all.length; i++) pcm[i] = Math.max(-32768, Math.min(32767, Math.round(all[i] * 32767)));
    V.turn(pcm);
  },

  async turn(pcm) {
    V.set("thinking", ""); V.turnDone = false; V.queue = [];
    let answer = null;
    try {
      await stream(`/api/voice/turn?sid=${V.sid}&class=${encodeURIComponent(V.cls)}&voice=${V.voice === "quick" ? "browser" : "natural"}&files=${V.files.map((f) => f.id).join(",")}`, pcm.buffer, (ev) => {
        if (ev.heard !== undefined) {
          if (!ev.heard) { V.note = "I did not catch that. Say it again."; return; }
          V.msgs.push({ role: "user", content: ev.heard }); answer = { role: "assistant", content: "" }; V.msgs.push(answer); V.show();
        }
        else if (ev.t && answer) { answer.content += ev.t; live(answer.content); }
        else if (ev.audio || ev.speak) {
          if (ev.audio) {   // unpack the sound right away, so it can start the moment the sentence before it ends
            const raw = atob(ev.audio), bytes = new Uint8Array(raw.length);
            for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
            ev.ready = V.sound().decodeAudioData(bytes.buffer).catch(() => null);
          }
          V.queue.push(ev); V.play();
        }
        else if (ev.say) { V.note = ev.say; V.paint(); }
        else if (ev.done && answer) answer.sources = ev.sources || [];
        else if (ev.error) throw new Error(ev.error);
      }, true);
    } catch (e) {
      if (e.name !== "AbortError") V.note = e.message;
      if (answer && !answer.content) V.msgs.splice(-2, 2);
    }
    V.turnDone = true; V.show(); V.play(); refreshStatus();
  },
  play() {   // speaks the sentences one after another; listening starts again after the last one
    if (V.audio) return;
    const item = V.queue.shift();
    if (!item) { if (V.turnDone && V.on && V.state !== "listening" && V.state !== "hearing") setTimeout(() => { if (V.on && !V.audio && V.turnDone) { V.reset(); V.set("listening"); } }, 350); return; }
    if (V.state !== "speaking") V.set("speaking", "");
    let over = false;
    const next = () => { if (over) return; over = true; V.audio = null; V.play(); };
    if (item.audio) {
      const holder = { src: null, pause() { over = true; if (this.src) { this.src.onended = null; try { this.src.stop(); } catch (e) { /* not started */ } } } };
      V.audio = holder;
      item.ready.then((buf) => {
        if (over || V.audio !== holder) return;
        if (!buf) return next();
        const src = V.out.createBufferSource(); src.buffer = buf; src.connect(V.meter); src.onended = next;
        holder.src = src; src.start();
      });
    } else if (window.speechSynthesis) {
      const u = new SpeechSynthesisUtterance(item.speak); u.onend = next; u.onerror = next;
      const guard = setTimeout(next, Math.max(4000, item.speak.length * 110));   // some browsers never report the end
      V.audio = { pause() { clearTimeout(guard); window.speechSynthesis.cancel(); } };
      window.speechSynthesis.speak(u);
    } else next();
  },
  cut(quiet) {   // Interrupt: stop the answer and the voice, listen again
    if (S.ctrl && !V.turnDone) S.ctrl.abort();
    V.queue = [];
    if (V.audio) { const a = V.audio; V.audio = null; a.pause(); }
    if (!quiet && V.on) { V.reset(); V.turnDone = true; V.set("listening", ""); }
  },
  async clear() { V.cut(); V.msgs = []; V.note = ""; V.show(); try { await api(`/api/voice/reset?sid=${V.sid}`, {}); } catch (e) { /* nothing to clear */ } },
  async about(id) { V.cls = id; await V.clear(); },
  pick(kind) { V.voice = kind; try { localStorage.setItem("bmp-voice", kind); } catch (e) { /* private window */ } },

  // ---- the ball: a cloud of points that moves with the voices ----
  loud() {   // 0..1: how loud BeMyPen's voice is right now
    if (!V.meter || V.state !== "speaking") return 0;
    const data = new Uint8Array(V.meter.fftSize); V.meter.getByteTimeDomainData(data);
    let sum = 0; for (let i = 0; i < data.length; i++) { const x = (data[i] - 128) / 128; sum += x * x; }
    return Math.min(1, Math.sqrt(sum / data.length) * 4);
  },
  draw(now) {
    V.raf = 0;
    const cv = $("#rball"); if (!cv || S.view !== "room") return;
    V.raf = requestAnimationFrame(V.draw);
    const size = cv.clientWidth, px = Math.min(2, window.devicePixelRatio || 1);
    if (!size) return;
    if (cv.width !== Math.round(size * px)) { cv.width = cv.height = Math.round(size * px); }
    if (!V.dots) {   // 2600 points spread evenly over a ball
      V.dots = []; const n = 2600, turn = Math.PI * (3 - Math.sqrt(5));
      for (let i = 0; i < n; i++) { const y = 1 - 2 * (i + 0.5) / n; V.dots.push([Math.sqrt(1 - y * y), y, i * turn]); }
    }
    const t = now / 1000, voice = V.loud();
    // how far the surface moves: calm when idle, follows your voice while listening, shakes with BeMyPen's voice
    const want = V.state === "speaking" ? 0.07 + (voice || (V.queue.length || V.audio ? 0.25 + 0.2 * Math.sin(t * 9) : 0)) * 0.42
      : V.state === "thinking" ? 0.06 + 0.035 * Math.sin(t * 3.2)
      : V.state === "off" ? 0.022 : 0.035 + Math.min(0.3, V.level * 3.2);
    V.amp += (Math.min(0.3, want) - V.amp) * 0.22;
    const fast = V.state === "speaking" ? 3.4 : V.state === "thinking" ? 1.7 : 1;
    V.spin += 0.0035 * fast;
    const g = cv.getContext("2d"), c = cv.width / 2, R = cv.width * 0.33;
    g.clearRect(0, 0, cv.width, cv.height);
    const cosS = Math.cos(V.spin), sinS = Math.sin(V.spin), tilt = 0.38, cosT = Math.cos(tilt), sinT = Math.sin(tilt);
    for (const [r0, y0, a] of V.dots) {
      const wave = Math.sin(a * 3 + y0 * 5 + t * 1.6 * fast) * Math.cos(y0 * 7 - t * 1.1 * fast) + 0.55 * Math.sin(a * 5 - y0 * 9 + t * 2.3 * fast);
      const r = 1 + V.amp * wave;
      let x = Math.cos(a) * r0 * r, y = y0 * r, z = Math.sin(a) * r0 * r;
      const x1 = x * cosS + z * sinS, z1 = z * cosS - x * sinS;           // turn
      const y2 = y * cosT - z1 * sinT, z2 = z1 * cosT + y * sinT;          // lean towards the viewer
      const depth = (z2 + 1.4) / 2.8, lift = wave * V.amp * 9;             // 0 = far side, 1 = near side
      g.globalAlpha = 0.28 + 0.72 * depth * depth;
      g.fillStyle = lift > 0.75 ? "#F2676B" : lift > 0.3 ? "#E5484D" : lift > -0.05 ? "#A78BFA" : lift > -0.5 ? "#8B5CF6" : "#5B3FC4";
      const d = (0.8 + 1.9 * depth) * px;
      g.fillRect(c + x1 * R - d / 2, c - y2 * R - d / 2, d, d);
    }
    g.globalAlpha = 1;
  },
  show() { if (S.view === "room") { Say.stop(); const m = $("#msgs .inner"); if (m) { m.innerHTML = V.msgsHTML(); bottom(true); } V.paint(); } },
  msgsHTML() {
    const who = V.cls ? "TEACHER" : "BEMYPEN";
    return V.msgs.map((m) => m.role === "user" ? messageHTML("YOU SAID", "user", m.content, true) : messageHTML(who, V.cls ? "teacher" : "ai", m.content, false, sourcesHTML(m.sources))).join("") ||
      `<div class="empty"><h2>Talk with BeMyPen</h2><p>Click the microphone and speak. When you stop for a second, BeMyPen answers aloud and then listens again. ` +
      `The conversation appears here. Everything happens on this PC and nothing is saved.</p>` +
      `<p class="muted">Click the ball or the stop button to interrupt. In a noisy room, hold the space bar while you speak. Use headphones if BeMyPen starts answering its own voice.</p></div>`;
  },
};
window.V = V;
document.addEventListener("keydown", (e) => { if (S.view === "room" && e.code === "Space" && !e.repeat && !/INPUT|TEXTAREA|SELECT|BUTTON/.test(e.target.tagName)) { e.preventDefault(); V.hold(true); } });
document.addEventListener("keyup", (e) => { if (S.view === "room" && e.code === "Space") V.hold(false); });

function roomView() {
  const classes = `<select onchange="V.about(this.value)" title="What to talk about"><option value="">Talk about: anything</option>` +
    S.classes.map((c) => `<option value="${c.id}" ${c.id === V.cls ? "selected" : ""}>Class: ${esc(c.name)}</option>`).join("") + `</select>`;
  const natural = S.status && S.status.natural_voice;
  const voices = `<select onchange="V.pick(this.value)" title="The voice BeMyPen answers with">` +
    `<option value="natural" ${V.voice !== "quick" ? "selected" : ""}>Voice: natural${natural ? "" : " (not installed)"}</option>` +
    `<option value="quick" ${V.voice === "quick" ? "selected" : ""}>Voice: quick (Windows voice)</option></select>`;
  const square = "width:52px;height:52px;padding:0";
  return `<div class="pane"><div class="top"><h1>Chat room</h1>${classes}${voices}` +
    `<button class="btn small" onclick="V.clear()">${ic("trash")} Clear</button></div>` +
    `<style>#rswitch .ic, #rcut .ic { width: 24px; height: 24px; }</style><div class="files" style="text-align:center">` +
    `<canvas id="rball" title="Click to interrupt" onclick="if (V.state === 'thinking' || V.state === 'speaking') V.cut()" style="width:min(360px,40vh);height:min(360px,40vh);display:block;margin:0 auto"></canvas>` +
    `<div class="row" style="justify-content:center;align-items:center;margin-top:4px">` +
    `<span style="width:52px"></span><button id="rswitch" style="${square}" onclick="V.on ? V.stop() : V.start()"></button>` +
    `<button class="btn outline" id="rcut" title="Interrupt" style="${square}" onclick="V.cut()">${ic("stop")}</button></div>` +
    `<div style="margin-top:8px"><b id="rstate"></b></div>` +
    `<div class="muted" id="rnote" style="min-height:1.2em"></div></div>` + attachHTML(V) +
    `<div class="msgs" id="msgs"><div class="inner">${V.msgsHTML()}</div></div></div>`;
}

/* ---------- Visualizer: pictures from a description, made on this PC ---------- */
const Z = {
  prompt: "", size: "768 x 768", steps: 8, seed: "", busy: false, step: 0, of: 8, note: "", error: "", started: 0, timer: 0,
  pics: [], shown: null, ctrl: null, source: null, change: "medium",
  async load() { try { Z.pics = await api("/api/visual/list"); } catch (e) { Z.pics = []; } if (!Z.shown && Z.pics.length) Z.shown = Z.pics[0]; },
  time(sec) { return sec < 90 ? `${Math.round(sec)} s` : `${Math.floor(sec / 60)} min ${Math.round(sec % 60)} s`; },
  paint() {
    const st = $("#vstate"), bar = $("#vbar");
    if (!st) return;
    const waited = Z.time((Date.now() - Z.started) / 1000);
    st.textContent = Z.busy ? (Z.step ? `Step ${Z.step} of ${Z.of} - ${waited}` : `${Z.note || "Starting..."} ${waited}`) : (Z.note || "");
    if (bar) bar.style.width = (Z.busy && Z.of ? Math.round(Z.step / Z.of * 100) : 0) + "%";
  },
  async make() {
    Z.prompt = ($("#vprompt") || {}).value || Z.prompt;
    if (Z.busy || !Z.prompt.trim()) return;
    const [w, h] = Z.size.split(" x ").map(Number);
    Z.busy = true; Z.step = 0; Z.of = Z.steps; Z.note = ""; Z.error = ""; Z.started = Date.now(); Z.ctrl = new AbortController();
    render(); Z.timer = setInterval(Z.paint, 1000);
    try {
      const from = Z.source ? { source: Z.source.id, strength: ((S.status.visual || {}).strengths || {})[Z.change] || 0.6 } : {};
      await stream("/api/visual/generate", { prompt: Z.prompt, width: w, height: h, steps: Z.steps, seed: Z.seed.trim() === "" ? null : Number(Z.seed), ...from }, (ev) => {
        if (ev.say) Z.note = ev.say;
        else if (ev.step) { Z.step = ev.step; Z.of = ev.of; }
        else if (ev.done) { Z.shown = ev.picture; Z.note = `Made in ${Z.time(ev.picture.seconds)}.`; }
        else if (ev.cancelled) Z.note = "Cancelled.";
        else if (ev.error) throw new Error(ev.error);
        Z.paint();
      }, false, Z.ctrl);
    } catch (e) { if (e.name !== "AbortError") { Z.error = e.message; Z.note = ""; } }
    clearInterval(Z.timer); Z.busy = false;
    await Z.load(); render(); refreshStatus();
  },
  cancel() { api("/api/visual/cancel", {}).catch(() => {}); },
  show(file) { Z.shown = Z.pics.find((p) => p.file === file) || Z.shown; render(); },
  again() { if (Z.shown) { Z.prompt = Z.shown.prompt || Z.prompt; Z.seed = String(Z.shown.seed || ""); if (Z.shown.width) Z.size = `${Z.shown.width} x ${Z.shown.height}`; render(); } },
  async remove() {
    if (!Z.shown || !confirm("Delete this picture?")) return;
    await api("/api/visual/delete", { file: Z.shown.file }); Z.shown = null; await Z.load(); render();
  },
  // a picture of your own as the starting point; the result gets exactly its size
  async start(input) {
    const f = input.files[0]; input.value = ""; if (!f) return;
    Z.error = ""; Z.note = `Reading ${f.name}...`; Z.paint();
    try { Z.source = await api(`/api/visual/source?name=${encodeURIComponent(f.name)}`, f, true); Z.note = ""; } catch (e) { Z.error = e.message; Z.note = ""; }
    render();
  },
  async startFrom() {
    if (!Z.shown) return;
    try { Z.source = await api("/api/visual/source-from", { file: Z.shown.file }); Z.error = ""; } catch (e) { Z.error = e.message; }
    render(); const top = $("#view .page"); if (top) top.scrollTop = 0;
  },
  drop() { Z.source = null; render(); },
  async install() { try { await api("/api/visual/install", {}); await refreshStatus(); render(); } catch (e) { Z.error = e.message; render(); } },
};
window.Z = Z;

function visualView() {
  const v = (S.status && S.status.visual) || { files: [], sizes: [] }, dl = (S.status && S.status.download) || {};
  const head = `<div class="page"><h1>Visualizer</h1><p class="lead">Describe a picture and your own graphics card draws it. Nothing leaves this PC.</p>`;
  if (!v.ready) {
    const parts = [`<div class="model"><div><b>Picture engine</b><small>stable-diffusion.cpp, about 0.95 GB</small></div>${v.engine ? `<span class="tag">INSTALLED</span>` : ""}</div>`]
      .concat(v.files.map((f) => `<div class="model"><div><b>${esc(f.name)}</b><small>${esc(f.file)} - ${f.gb} GB</small></div>${f.installed ? `<span class="tag">INSTALLED</span>` : ""}</div>`)).join("");
    return head + `<div class="card"><span class="cap">One-time setup</span>` +
      `<p>The Visualizer needs a picture engine and the Z-Image Turbo model, which is made of three files. Together that is about <b>${v.missing_gb} GB</b> to download, once.</p>` +
      parts + `<p style="margin-top:14px"><button class="btn red" ${dl.active ? "disabled" : ""} onclick="Z.install()">${ic("download")} Install the Visualizer</button> ` +
      (dl.active ? `<button class="btn small" onclick="A.cancelDownload()">Cancel the download</button>` : "") + `</p>` +
      `<div class="dl">${downloadHTML(dl)}</div><p class="err">${esc(Z.error)}</p>` +
      `<p class="muted">The files go into the models folder (models/image and models/image-engine). If a download stops, press Install again: files that are complete are kept.</p></div></div>`;
  }
  const opt = (list, cur) => list.map((x) => `<option ${String(x) === String(cur) ? "selected" : ""}>${x}</option>`).join("");
  const p = Z.shown;
  const big = p ? `<div class="card"><img id="vimg" src="/visual/${encodeURIComponent(p.file)}" alt="" style="display:block;max-width:100%;max-height:70vh;margin:0 auto">` +
      `<p style="margin:12px 0 4px">${esc(p.prompt || p.file)}</p>` +
      `<p class="muted" style="margin:0 0 10px">${p.width ? `${p.width} x ${p.height}, ${p.steps} steps, seed ${p.seed}, ${p.changed ? "changed from your picture, " : ""}made in ${Z.time(p.seconds || 0)}` : esc(p.file)}</p>` +
      `<button class="btn small" onclick="Z.again()" ${p.prompt ? "" : "disabled"}>${ic("refresh")} Use this description and seed</button> ` +
      `<button class="btn small" onclick="Z.startFrom()" ${Z.busy ? "disabled" : ""}>${ic("image")} Change this picture</button> ` +
      `<button class="btn small" onclick="A.openFolder('visuals')">${ic("folder")} Open the pictures folder</button> ` +
      `<button class="btn small" onclick="Z.remove()">${ic("trash")} Delete</button></div>` : "";
  const grid = Z.pics.length > 1 ? `<div class="card"><span class="cap">Your pictures (${Z.pics.length})</span><div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:10px">` +
      Z.pics.map((x) => `<img src="/visual/${encodeURIComponent(x.file)}" title="${esc(x.prompt || x.file)}" data-f="${esc(x.file)}" onclick="Z.show(this.dataset.f)" loading="lazy" ` +
        `style="width:116px;height:116px;object-fit:cover;cursor:pointer;border:1px solid ${p && x.file === p.file ? "var(--red)" : "var(--line)"}">`).join("") + `</div></div>` : "";
  return head + `<div class="card"><span class="cap">Describe the picture</span>` +
    `<textarea id="vprompt" rows="3" placeholder="${Z.source ? "Describe how the picture should look afterwards, for example: the same room at night, lit by candles" : "For example: a red fox reading a book under a street lamp, watercolour"}" oninput="Z.prompt = this.value" ` +
    `style="width:100%;margin-top:8px;background:var(--field);border:1px solid var(--line);padding:10px;resize:vertical" ${Z.busy ? "disabled" : ""}>${esc(Z.prompt)}</textarea>` +
    `<div class="row" style="align-items:center;flex-wrap:wrap;margin-top:10px">` +
    (Z.source
      ? `<img src="/visual-source/${Z.source.id}" alt="" style="height:64px;border:1px solid var(--line)">` +
        `<span><b>Changing your picture</b><br><span class="muted">${Z.source.width} x ${Z.source.height} - the result has the same size</span></span>` +
        `<select title="How far the result may move away from your picture" onchange="Z.change = this.value" ${Z.busy ? "disabled" : ""}>` +
        Object.keys(v.strengths || {}).map((k) => `<option value="${k}" ${k === Z.change ? "selected" : ""}>Change it ${k}</option>`).join("") + `</select>` +
        `<button class="btn small" title="Make new pictures again" onclick="Z.drop()" ${Z.busy ? "disabled" : ""}>${ic("close")} Remove picture</button></div>` +
        `<div class="row" style="align-items:center;flex-wrap:wrap;margin-top:10px">`
      : `<button class="btn small purple" id="vadd" onclick="document.getElementById('vfile').click()" ${Z.busy ? "disabled" : ""}>${ic("clip")} Start from a picture</button>` +
        `<input id="vfile" type="file" accept="image/*" hidden onchange="Z.start(this)">` +
        `<select title="Size in pixels" onchange="Z.size = this.value" ${Z.busy ? "disabled" : ""}>${opt(v.sizes, Z.size)}</select>`) +
    `<select title="More steps take longer; 8 is what this model is made for" onchange="Z.steps = Number(this.value)" ${Z.busy ? "disabled" : ""}>${[4, 6, 8, 10, 12].map((n) => `<option value="${n}" ${n === Z.steps ? "selected" : ""}>${n} steps</option>`).join("")}</select>` +
    `<input id="vseed" placeholder="Seed (empty = new picture each time)" value="${esc(Z.seed)}" oninput="Z.seed = this.value.replace(/[^0-9]/g, '')" ${Z.busy ? "disabled" : ""} ` +
    `style="background:var(--field);border:1px solid var(--line);padding:5px 8px;min-height:28px;width:260px">` +
    (Z.busy ? `<button class="btn outline" onclick="Z.cancel()">${ic("stop")} Cancel</button>` : `<button class="btn red" id="vgo" onclick="Z.make()">${ic("image")} Make the picture</button>`) + `</div>` +
    `<div style="height:6px;background:var(--line);margin-top:12px"><div id="vbar" style="height:6px;width:0%;background:var(--red)"></div></div>` +
    `<p id="vstate" class="muted" style="margin:8px 0 0;min-height:1.3em">${esc(Z.note)}</p><p class="err" style="margin:4px 0 0">${esc(Z.error)}</p>` +
    `<p class="muted" style="margin:8px 0 0">On a 4 GB graphics card one picture can take several minutes; smaller sizes are quicker. The chat model is unloaded while a picture is made. ` +
    `BeMyPen adds no filter of its own: what is drawn depends on the model.</p></div>` + big + grid + `</div>`;
}

/* ---------- Telegram: chat and make pictures from the Telegram app ---------- */
const T = {
  st: null, error: "", timer: 0,
  async load() { try { T.st = await api("/api/telegram"); } catch (e) { T.error = e.message; } },
  async act(path, body) {
    T.error = "";
    try { T.st = await api(path, body || {}); } catch (e) { T.error = e.message; await T.load(); }
    render();
  },
  save() { const key = ($("#tkey") || {}).value || ""; if (key.trim()) T.act("/api/telegram/key", { key }); },
  forget() { if (confirm("Remove the bot key from this PC? Everyone who is connected is disconnected too.")) T.act("/api/telegram/forget"); },
  remove(id, name) { if (confirm(`Disconnect ${name || "this account"}? It needs a new access code to connect again.`)) T.act("/api/telegram/remove", { id }); },
  async tick() {   // while this page is open: new connections and the code's countdown show up by themselves
    if (S.view !== "tg") { clearInterval(T.timer); T.timer = 0; return; }
    const before = JSON.stringify([T.st && T.st.users, T.st && T.st.running, T.st && T.st.error, !!(T.st && T.st.code)]);
    await T.load();
    const typing = document.activeElement && document.activeElement.id === "tkey";
    if (JSON.stringify([T.st && T.st.users, T.st && T.st.running, T.st && T.st.error, !!(T.st && T.st.code)]) !== before && !typing) render();
    else { const left = $("#tleft"); if (left && T.st && T.st.code) left.textContent = `${Math.floor(T.st.code.seconds / 60)} min ${T.st.code.seconds % 60} s`; }
  },
};
window.T = T;

function telegramView() {
  const t = T.st || { users: [], bot: {} };
  if (!T.timer) T.timer = setInterval(T.tick, 3000);
  const head = `<div class="page"><h1>Telegram</h1><p class="lead">Chat with BeMyPen and make pictures from the Telegram app on your phone.</p>`;
  const privacy = `<div class="card"><span class="cap">Good to know</span>` +
    `<p>The AI still runs on this PC. But what you send in Telegram, and the answers and pictures, travel through Telegram's servers between your phone and this PC. ` +
    `The bot answers only while BeMyPen is running, and only people you let in with an access code.</p></div>`;
  const err = T.error ? `<p class="err">${esc(T.error)}</p>` : "";
  if (!t.has_key) {
    return head + `<div class="card"><span class="cap">Step 1 - make your bot and add its key</span>` +
      `<p>1. In Telegram, open a chat with <b>@BotFather</b> and send <b>/newbot</b>. Choose a name and a user name for your bot.<br>` +
      `2. BotFather answers with a key that looks like <b>123456789:AAH...</b>. Copy it and paste it here.</p>` +
      `<div class="row"><input id="tkey" type="password" autocomplete="off" placeholder="Bot key from @BotFather" style="flex:1;background:var(--field);border:1px solid var(--line);padding:9px 12px">` +
      `<button class="btn red" onclick="T.save()">${ic("check")} Save and connect</button></div>${err}` +
      `<p class="muted" style="margin-top:10px">The key is stored only on this PC, in data/telegram.json. Git never uploads that folder.</p></div>` + privacy + `</div>`;
  }
  const bot = t.bot.username ? `@${esc(t.bot.username)}` : "your bot";
  const state = !t.enabled ? `<span class="muted">Switched off</span>` : t.error ? `<span class="err">${esc(t.error)}</span>`
    : t.running ? `<span style="color:var(--purple-hi)">Connected and listening</span>` : `<span class="muted">Starting...</span>`;
  const code = t.code
    ? `<p style="margin:14px 0 6px">Send this code to ${bot} in Telegram:</p><div id="tcode" style="font-size:34px;letter-spacing:6px;font-weight:700;color:var(--red-hi)">${esc(t.code.value.slice(0, 4))} ${esc(t.code.value.slice(4))}</div>` +
      `<p class="muted">It works once. Still valid for <span id="tleft">${Math.floor(t.code.seconds / 60)} min ${t.code.seconds % 60} s</span>.</p>`
    : "";
  const users = t.users.length
    ? t.users.map((u) => `<div class="model"><div><b>${esc(u.name || "Telegram user")}</b><small>${u.username ? "@" + esc(u.username) + " - " : ""}id ${u.id}, connected ${esc((u.since || "").replace("T", " "))}</small></div>` +
        `<button class="btn small" data-id="${u.id}" data-name="${esc(u.name)}" onclick="T.remove(this.dataset.id, this.dataset.name)">${ic("close")} Disconnect</button></div>`).join("")
    : `<p class="muted">Nobody is connected yet. Until someone sends a valid access code, the bot tells everyone that a code is needed.</p>`;
  return head + `<div class="card"><span class="cap">Your bot</span>` +
    `<div class="model"><div><b>${bot}</b><small>${esc(t.bot.name || "")} - key ${esc(t.key_hint)}</small></div>${state}</div>` +
    `<p style="margin-top:12px">${t.bot.username ? `<a href="https://t.me/${esc(t.bot.username)}" target="_blank" rel="noopener">Open t.me/${esc(t.bot.username)}</a> on your phone, or search for ${bot} in Telegram.` : ""}</p>` +
    `<button class="btn small" onclick="T.act('/api/telegram/enable', { on: ${t.enabled ? "false" : "true"} })">${ic("power")} ${t.enabled ? "Switch Telegram off" : "Switch Telegram on"}</button> ` +
    `<button class="btn small" onclick="T.forget()">${ic("trash")} Remove the key</button>${err}</div>` +
    `<div class="card"><span class="cap">Step 2 - let a Telegram account in</span>` +
    `<p>Open the chat with ${bot} and press Start. The bot asks for an access code. Make one here and send it in that chat.</p>` +
    `<button class="btn red" id="tnew" onclick="T.act('/api/telegram/code')">${ic("plus")} New access code</button>${code}</div>` +
    `<div class="card"><span class="cap">Connected accounts (${t.users.length})</span>${users}</div>` +
    `<div class="card"><span class="cap">What you can send</span>` +
    `<p><b>Any text</b> - chat with the AI model on this PC.<br><b>/img a red fox reading a book</b> - makes a picture with the Visualizer.<br>` +
    `<b>A photo with a caption</b> - changes that photo the way the caption says; the result comes back in the same size.<br>` +
    `<b>/new</b> starts a new conversation, <b>/stop</b> cancels, <b>/logout</b> disconnects that account.</p></div>` + privacy + `</div>`;
}

const A = {
  async go(view) {
    if (S.busy) return;
    if (S.view === "room" && view !== "room") V.stop();   // leaving the chat room switches the microphone off
    S.view = view; S.say = S.error = "";
    if (view === "chat") await loadChats();
    if (view === "room") await loadClasses();
    if (view === "class") { await loadClasses(); if (S.cls) await A.openClass(S.cls.id, true); }
    if (view === "models" || view === "visual") await refreshStatus();
    if (view === "visual") await Z.load();
    if (view === "tg") await T.load();
    render();
  },
  key(e) { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); A.send(); } },
  grow(el) { el.style.height = "auto"; el.style.height = Math.min(el.scrollHeight + 2, 220) + "px"; },
  copyCode(btn) { navigator.clipboard.writeText(btn.closest(".code").querySelector("code").textContent); btn.lastChild.textContent = " Copied"; },
  stop() { if (S.ctrl) S.ctrl.abort(); },
  quick(name) { A.send(name); },

  async send(preset) {
    const box = $("#box");
    const text = (preset || (box ? box.value : "")).trim();
    if (!text || S.busy) return;
    if (box && !preset) box.value = "";
    if (S.view === "class") return A.askTeacher(text);
    const incognito = S.view === "incog";
    const conv = incognito ? S.incog : S.chat;
    conv.messages.push({ role: "user", content: text }, { role: "assistant", content: "" });
    const answer = conv.messages[conv.messages.length - 1];
    if (!incognito && !conv.title) conv.title = text.replace(/\s+/g, " ").slice(0, 60);
    S.busy = true; S.say = S.error = ""; render();
    let lostFiles = 0;
    try {
      const sent = conv.messages.slice(0, -1).map((m) => ({ role: m.role, content: m.content }));
      await stream("/api/chat", { messages: sent, attachments: conv.files.map((f) => f.id) }, (ev) => {
        if (ev.t) { answer.content += ev.t; live(answer.content); }
        else if (ev.say) say(ev.say);
        else if (ev.done) { answer.sources = ev.sources || []; if (ev.lost) lostFiles = ev.lost; }
        else if (ev.error) throw new Error(ev.error);
      });
    } catch (e) {
      if (e.name !== "AbortError") { S.error = e.message; if (!answer.content) conv.messages.splice(-2, 2); }
      else if (answer.content) answer.content += "\n\n(stopped)";
      else conv.messages.splice(-2, 2);
    }
    S.busy = false; S.say = "";
    if (lostFiles) S.error = `${lostFiles} attached file${lostFiles === 1 ? " is" : "s are"} no longer available (BeMyPen was restarted). Remove and add ${lostFiles === 1 ? "it" : "them"} again.`;
    if (!incognito && conv.messages.length) await A.saveChat();
    render(); refreshStatus();
  },

  async askTeacher(text) {
    const turn = { q: text, a: "" };
    S.cls.chat.push(turn);
    S.busy = true; S.say = S.error = ""; render();
    try {
      await stream(`/api/classes/${S.cls.id}/ask`, { question: text }, (ev) => {
        if (ev.t) { turn.a += ev.t; live(turn.a); }
        else if (ev.say) say(ev.say);
        else if (ev.done) turn.sources = ev.sources;
        else if (ev.error) throw new Error(ev.error);
      });
    } catch (e) {
      if (e.name !== "AbortError") { S.error = e.message; if (!turn.a) S.cls.chat.pop(); }
      else if (turn.a) turn.a += "\n\n(stopped)";
      else S.cls.chat.pop();
    }
    S.busy = false; S.say = ""; render(); refreshStatus();
  },

  async saveChat() {
    const c = S.chat;
    try { const saved = await api("/api/chats/save", { id: c.id, title: c.title, messages: c.messages, files: c.files }); c.id = saved.id; await loadChats(); } catch (e) { S.error = e.message; }
  },
  newChat() { if (S.busy) return; S.chat = { id: null, title: "", messages: [], files: [] }; render(); },
  async openChat(id) { if (S.busy) return; const c = await api("/api/chats/" + id); S.chat = { id: c.id, title: c.title, messages: c.messages, files: c.files || [] }; render(); },
  async delChat(id) { if (S.busy || !confirm("Delete this chat?")) return; await api(`/api/chats/${id}/delete`, {}); if (S.chat.id === id) S.chat = { id: null, title: "", messages: [], files: [] }; await loadChats(); render(); },
  async clearIncog() {
    if (S.busy) return;
    for (const f of S.incog.files) { try { await api(`/api/attach/${f.id}/delete`, {}); } catch (e) { /* already gone */ } }
    S.incog = { messages: [], files: [] }; render();
  },

  // study files for the Chat and Incognito pages; a folder brings every readable file inside it
  usable(input, folder) {
    const all = [...input.files]; input.value = "";
    if (!folder) return { files: all, skipped: 0 };
    const types = (S.status && S.status.types) || [];
    const files = all.filter((f) => types.some((t) => f.name.toLowerCase().endsWith(t)) && !f.name.startsWith("."));
    return { files, skipped: all.length - files.length };
  },
  async attach(input, folder) {
    const incognito = S.view !== "chat", conv = S.view === "incog" ? S.incog : S.view === "room" ? V : S.chat;   // only saved chats keep files on disk
    const { files, skipped } = A.usable(input, folder); const problems = [];
    for (const [i, f] of files.entries()) {
      const msg = $("#upmsg"); if (msg) msg.textContent = `Reading ${f.name} (${i + 1} of ${files.length})...`;
      try {
        const made = await api(`/api/attach?name=${encodeURIComponent(f.name)}&incognito=${incognito ? 1 : 0}`, f, true);
        conv.files.push({ id: made.id, name: made.name });
      } catch (e) { problems.push(`${f.name}: ${e.message}`); }
    }
    if (folder && !files.length) problems.push("No readable files were found in that folder.");
    else if (skipped) problems.push(`${skipped} other file${skipped === 1 ? "" : "s"} in the folder skipped (pictures, videos and the like).`);
    S.error = problems.join("  |  ");
    if (!incognito && conv.id) await A.saveChat();
    render();
  },
  async detach(id) {
    const incognito = S.view !== "chat", conv = S.view === "incog" ? S.incog : S.view === "room" ? V : S.chat;
    conv.files = conv.files.filter((f) => f.id !== id);
    try { await api(`/api/attach/${id}/delete`, {}); } catch (e) { /* already gone */ }
    if (!incognito && conv.id) await A.saveChat();
    render();
  },

  async newClass() {
    const name = prompt("Name of the class (for example: Physics, chapter 4)");
    if (!name || !name.trim()) return;
    const made = await api("/api/classes/create", { name });
    await loadClasses(); await A.openClass(made.id);
  },
  async openClass(id, quiet) { if (S.busy) return; S.cls = await api("/api/classes/" + id); S.cls.chat = S.cls.chat.map((t) => ({ q: t.q, a: t.a })); if (!quiet) render(); },
  async delClass(id) { if (S.busy || !confirm("Delete this class with its material and chat?")) return; await api(`/api/classes/${id}/delete`, {}); if (S.cls && S.cls.id === id) S.cls = null; await loadClasses(); render(); },
  async clearClassChat() { if (S.busy || !S.cls) return; await api(`/api/classes/${S.cls.id}/clear_chat`, {}); S.cls.chat = []; render(); },
  async upload(input, folder) {
    const { files, skipped } = A.usable(input, folder); const problems = [];
    if (folder && !files.length) problems.push("No readable files were found in that folder.");
    else if (skipped) problems.push(`${skipped} other file${skipped === 1 ? "" : "s"} in the folder skipped.`);
    for (const [i, f] of files.entries()) {
      const msg = $("#upmsg"); if (msg) msg.textContent = `Reading ${f.name} (${i + 1} of ${files.length})...`;
      try { await api(`/api/classes/${S.cls.id}/upload?name=${encodeURIComponent(f.name)}`, f, true); } catch (e) { problems.push(`${f.name}: ${e.message}`); }
    }
    await loadClasses(); await A.openClass(S.cls.id, true); S.error = problems.join("  |  "); render();
  },
  async addNote(sel) {
    if (!sel.value) return;
    try { await api(`/api/classes/${S.cls.id}/add_note`, { file: sel.value }); S.error = ""; } catch (e) { S.error = e.message; }
    await loadClasses(); await A.openClass(S.cls.id, true); render();
  },
  async delFile(name) { await api(`/api/classes/${S.cls.id}/remove_file`, { name }); await loadClasses(); await A.openClass(S.cls.id, true); render(); },

  async unload() { S.status = await api("/api/engine/stop", {}); renderEngine(); },
  async useModel(file) { S.status = await api("/api/models/select", { file }); render(); },
  async download(url) { try { await api("/api/models/download", { url }); await refreshStatus(); render(); } catch (e) { const el = $("#merr"); if (el) el.textContent = e.message; } },
  async installEngine() { try { await api("/api/engine/install", {}); await refreshStatus(); render(); } catch (e) { const el = $("#merr"); if (el) el.textContent = e.message; } },
  async cancelDownload() { await api("/api/models/cancel", {}); },
  async openFolder(what) { await api("/api/open", { what }); },
};
window.A = A;

(async function start() {
  const wanted = location.hash.replace("#", "");
  if (NAV.some((n) => n[0] === wanted)) S.view = wanted;
  await refreshStatus();
  await A.go(S.view);
  setInterval(refreshStatus, 3000);
})();
