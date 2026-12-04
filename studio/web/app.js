"use strict";

const token = new URLSearchParams(location.search).get("t") || "";
const $ = (id) => document.getElementById(id);
const ICONS = {
  cloud: '<path d="M12 4v11m0 0-4-4m4 4 4-4M5 20h14"/>',
  video: '<path d="M8 6.5v11l9-5.5z"/>',
  doc: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  wait: '<circle cx="12" cy="12" r="7.5"/><path d="M12 8v4l2.5 2"/>',
};
let state = { videos: [], job: null, login: "unknown", queue: [], ended: [] };
let selected = null;
let shownDoc = null;     // id of the document currently rendered
let docCache = null;     // that document's data, kept in step with edits
let lastSeq = null;      // newest finished job the window has reacted to
let listKey = "";
let redo = false;        // the user asked to rebuild an existing document
let pendingJump = null;  // a search hit to scroll to once its document is shown

async function api(path, body) {
  const res = await fetch(path, {
    method: body ? "POST" : "GET",
    headers: { "X-Token": token, "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "요청에 실패했습니다.");
  return data;
}

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...children);
  return node;
}

function icon(name) {
  const t = document.createElement("template");
  t.innerHTML = `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;
  return t.content.firstChild;
}

function clock(sec) {
  sec = Math.floor(sec);
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = String(sec % 60).padStart(2, "0");
  const mm = String(m).padStart(2, "0");
  return h ? `${h}:${mm}:${s}` : `${mm}:${s}`;
}

const current = () => state.videos.find((v) => v.id === selected);
const byId = (id) => state.videos.find((v) => v.id === id);
const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));
const typing = (t) => t && (t.closest("input, textarea, select, [contenteditable]"));

function notice(text, ok = false) {
  $("notice-text").textContent = text;
  $("notice").classList.toggle("ok", ok);
  $("notice").hidden = !text;
}

/* ---------- layout and theme ---------- */
let layout = null;       // loaded from the first state, then owned by the window
let saving = Promise.resolve();

function applyLayout() {
  for (const [key, value] of Object.entries(layout)) {
    document.body.dataset[key] = value;
    const input = document.querySelector(`#settings input[name="${key}"][value="${value}"]`);
    if (input) input.checked = true;
  }
  placePlayer();
}

function setLayout(key, value) {
  layout = { ...layout, [key]: value };
  applyLayout();
  const next = layout;
  saving = saving.then(() => api("/api/layout", next))
    .catch(() => notice("배치를 저장하지 못했습니다. 이번 실행에만 적용됩니다."));
}

/* ---------- pane sizes ---------- */
const LIMITS = { side: [220, 460], video: [300, 900], player: [280, 1100], chat: [300, 700], split: [0.3, 0.7] };
let sizes = {};

function applySizes() {
  const css = document.body.style;
  for (const key of ["side", "video", "chat", "player"]) {
    if (sizes[key]) css.setProperty(`--${key}-w`, `${Math.round(sizes[key])}px`);
    else css.removeProperty(`--${key}-w`);
  }
  if (sizes.split) {
    css.setProperty("--split-a", `${(sizes.split * 2).toFixed(3)}fr`);
    css.setProperty("--split-b", `${((1 - sizes.split) * 2).toFixed(3)}fr`);
  } else {
    css.removeProperty("--split-a");
    css.removeProperty("--split-b");
  }
  placePlayer();
}

function setSize(key, value) {
  sizes = { ...sizes, [key]: clamp(value, ...LIMITS[key]) };
  applySizes();
}

function saveSizes() {
  const next = sizes;
  saving = saving.then(() => api("/api/sizes", next))
    .catch(() => notice("크기를 저장하지 못했습니다. 이번 실행에만 적용됩니다."));
}

/* Drag with the pointer: onMove(dx, dy) on every move, then onEnd once.
   Listens on the window, so a release anywhere (even outside the handle) ends the drag. */
function dragFrom(e, handle, onMove, onEnd, threshold = 0) {
  if (e.button !== 0) return;
  const x0 = e.clientX, y0 = e.clientY;
  let moved = false;
  const move = (m) => {
    if (!moved && Math.hypot(m.clientX - x0, m.clientY - y0) < threshold) return;
    moved = true;
    handle.classList.add("dragging");
    onMove(m.clientX - x0, m.clientY - y0);
  };
  const up = (u) => { move(u); end(); };
  const end = () => {
    removeEventListener("pointermove", move);
    removeEventListener("pointerup", up);
    removeEventListener("pointercancel", end);
    handle.classList.remove("dragging");
    document.body.classList.remove("resizing");
    onEnd(moved);
  };
  addEventListener("pointermove", move);
  addEventListener("pointerup", up);
  addEventListener("pointercancel", end);
}

/* A vertical divider that changes one width. sign: +1 when dragging right makes it wider. */
function splitter(handle, key, sign, fallback) {
  const width = () => sizes[key] || fallback();
  handle.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    const start = width();
    document.body.classList.add("resizing");
    dragFrom(e, handle, (dx) => setSize(key, start + sign() * dx), saveSizes);
  });
  handle.addEventListener("keydown", (e) => {
    const step = e.shiftKey ? 64 : 16;
    const by = { ArrowLeft: -step, ArrowRight: step }[e.key];
    if (!by) return;
    e.preventDefault();
    setSize(key, width() + sign() * by);
    saveSizes();
  });
}

/* ---------- moving and sizing the video window ---------- */
let place = null;        // share of the free space {x, y}; null = bottom right
const narrow = matchMedia("(max-width: 720px)");
const share = (n) => Math.min(1, Math.max(0, n));
const wideChat = matchMedia("(min-width: 1100px)");   // below this the Claude panel floats over the page
const chatWidth = () => (document.body.classList.contains("chatting") && wideChat.matches ? $("chat").offsetWidth : 0);

function placePlayer() {
  const p = $("player");
  Object.assign(p.style, { left: "", top: "", right: "", bottom: "" });
  if (p.hidden || !place || narrow.matches || document.body.dataset.video !== "float") return;
  const left = place.x * Math.max(0, innerWidth - chatWidth() - p.offsetWidth);
  const top = place.y * Math.max(0, innerHeight - p.offsetHeight);
  Object.assign(p.style, { left: `${left}px`, top: `${top}px`, right: "auto", bottom: "auto" });
}

function moveTo(left, top) {
  const p = $("player");
  place = {
    x: share(left / Math.max(1, innerWidth - chatWidth() - p.offsetWidth)),
    y: share(top / Math.max(1, innerHeight - p.offsetHeight)),
  };
  placePlayer();
}

function savePlace() {
  const next = place || {};
  saving = saving.then(() => api("/api/player", next))
    .catch(() => notice("영상 위치를 저장하지 못했습니다. 이번 실행에만 적용됩니다."));
}

function startDrag(e) {
  if (e.button !== 0 || narrow.matches || e.target.closest("button")) return;
  e.preventDefault();
  const p = $("player"), from = p.getBoundingClientRect();
  const grab = { x: (e.clientX - from.left) / from.width, y: e.clientY - from.top };
  dragFrom(e, p, (dx, dy) => {
    if (layout && layout.video !== "float") setLayout("video", "float");   // dragging a docked video pulls it out
    moveTo(e.clientX + dx - grab.x * p.offsetWidth, e.clientY + dy - Math.min(grab.y, p.offsetHeight - 12));
  }, (moved) => { if (moved) savePlace(); }, 4);
}

/* The corner handle sits top left, so the bottom right corner stays where it is. */
function resizePlayer(width) {
  const p = $("player"), box = p.getBoundingClientRect();
  setSize("player", Math.min(width, innerWidth - chatWidth() - 32));
  if (place) moveTo(box.right - p.offsetWidth, box.bottom - p.offsetHeight);
}

function resetPlace() {
  place = null;
  placePlayer();
  savePlace();
}

function nudge(e) {
  const step = e.shiftKey ? 80 : 20;
  const by = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[e.key];
  if (e.key === "Home") { e.preventDefault(); resetPlace(); return; }
  if (!by) return;
  e.preventDefault();
  if (layout && layout.video !== "float") setLayout("video", "float");
  const box = $("player").getBoundingClientRect();
  moveTo(box.left + by[0], box.top + by[1]);
  savePlace();
}

/* ---------- pages: settings, about, search results ---------- */
let page = null;

function showPage(name) {
  page = name;
  for (const id of ["settings", "about", "results"]) $(id).hidden = id !== name;
  $("work").hidden = Boolean(name);
  $("settings-btn").setAttribute("aria-pressed", String(name === "settings"));
  $("about-btn").setAttribute("aria-pressed", String(name === "about"));
  renderUpdate();
  if (!name) return;
  $("main").scrollTop = 0;
  $(`${name}-title`).focus({ preventScroll: true });
  if (name === "settings") claude("/api/claude");
  if (name === "about") loadHistory();
}

async function loadHistory() {
  try {
    const history = await api("/api/history");
    $("history").replaceChildren(...history.map((h) => el("section", {},
      el("h3", {}, h.version, el("span", { class: "quiet" }, h.date)),
      el("ul", {}, ...h.items.map((item) => el("li", {}, item))))));
  } catch (e) {
    $("history").replaceChildren(el("p", { class: "quiet" }, "버전 기록을 읽지 못했습니다."));
  }
}

/* ---------- Claude status (settings) ---------- */
let codeReady = null;    // Claude Code installed?

function renderClaude(c) {
  $("claude-status").textContent = {
    on: "연결해 두었습니다. Claude 앱을 다시 켜면 쓸 수 있습니다.",
    off: "연결되어 있지 않습니다.",
    stale: "예전 위치로 연결되어 있습니다. 다시 연결해 주세요.",
    "no-app": "Claude 데스크톱 앱을 찾지 못했습니다. 설치하고 한 번 연 뒤 다시 들어오세요.",
    broken: `Claude 설정 파일을 읽지 못해 건드리지 않습니다: ${c.path}`,
  }[c.status];
  $("claude-on").hidden = !["off", "stale"].includes(c.status);
  $("claude-off").hidden = !["on", "stale"].includes(c.status);
  if (c.code) {
    codeReady = c.code.installed;
    $("code-status").textContent = codeReady
      ? "Claude Code가 설치되어 있습니다. 오른쪽 위 ‘Claude에게 묻기’로 물어보세요."
      : "Claude Code가 아직 설치되어 있지 않습니다.";
    $("code-install").hidden = codeReady;
    renderChat();
  }
}

async function claude(path, body) {
  try {
    renderClaude(await api(path, body));
  } catch (e) {
    $("claude-status").textContent = e.message;
  }
}

/* ---------- updates ---------- */
let dismissed = false;   // "나중에" holds until the next start

function renderUpdate() {
  const u = state.update;
  if (!u) return;
  $("version-tag").textContent = u.status === "available" ? `새 버전 ${u.latest}` : `v${state.version}`;
  $("about-btn").classList.toggle("has-update", u.status === "available");
  $("about-version").textContent = `버전 ${state.version}`;
  $("update-status").textContent = {
    unknown: "아직 확인하지 않았습니다.",
    checking: "확인하는 중입니다.",
    available: `새 버전이 있습니다: ${u.latest} (지금 버전 ${state.version})`,
    latest: u.latest === state.version ? "최신 버전입니다." : `더 새로운 공개 버전이 없습니다. 공개된 최신 버전은 ${u.latest}입니다.`,
    error: "업데이트를 확인하지 못했습니다. 인터넷 연결을 확인하고 다시 눌러 주세요.",
  }[u.status];
  $("check-btn").disabled = u.status === "checking";
  $("release-btn").className = u.status === "available" ? "btn btn-solid" : "btn btn-ghost";
  $("toast").hidden = u.status !== "available" || dismissed || page === "about";
  $("toast-text").textContent = `새 버전이 나왔습니다: ${u.latest}`;
}

/* ---------- player ---------- */
let playing = null;      // id of the lecture loaded in the player

function play(id, at) {
  const video = $("video");
  const seek = () => {
    video.currentTime = at;
    video.play().catch(() => {});    // the play control stays available if autoplay is refused
  };
  $("player").hidden = false;
  document.body.classList.add("watching");
  placePlayer();
  $("player-note").textContent = `${clock(at)}부터`;
  if (playing !== id) {
    playing = id;
    video.src = `/api/video?id=${encodeURIComponent(id)}&t=${encodeURIComponent(token)}`;
    video.addEventListener("loadedmetadata", seek, { once: true });
  } else if (video.readyState) {
    seek();
  } else {
    video.addEventListener("loadedmetadata", seek, { once: true });
  }
}

function closePlayer() {
  const video = $("video");
  video.pause();
  video.removeAttribute("src");
  video.load();
  playing = null;
  $("player").hidden = true;
  document.body.classList.remove("watching");
  markPlaying(-1);
}

/* Highlight the paragraph being heard. */
function markPlaying(time) {
  let found = null;
  for (const p of document.querySelectorAll("#doc p[data-t]")) {
    if (Number(p.dataset.t) <= time + 0.25) found = p;
    else break;
  }
  const old = document.querySelector("#doc p[data-playing]");
  if (old === found) return;
  old?.removeAttribute("data-playing");
  found?.setAttribute("data-playing", "");
}

function timeButton(id, at, className, label) {
  const b = el("button", { class: className, type: "button", "aria-label": `${clock(at)}부터 영상 재생` }, label);
  b.addEventListener("click", () => play(id, at));
  return b;
}

/* ---------- list ---------- */
function fill(select, values, keep) {
  select.replaceChildren(...values.map((v) => el("option", { value: v }, v)));
  if (values.includes(keep)) select.value = keep;
}

const running = () => (state.job?.running ? state.job : null);
const queued = (id) => (state.queue || []).includes(id);

function shownVideos() {
  const inTerm = state.videos.filter((v) => v.term === $("term").value);
  return inTerm.filter((v) => v.course === $("course").value);
}

function bulkCandidates() {
  const job = running();
  return shownVideos().filter((v) => !v.documented && !queued(v.id) && !(job && job.id === v.id));
}

function renderList() {
  const job = running();
  const key = JSON.stringify([state.videos, selected, $("term").value, $("course").value, state.queue,
    job && [job.id, job.kind]]);
  if (key === listKey) return;
  const terms = [...new Set(state.videos.map((v) => v.term))];
  fill($("term"), terms, $("term").value);
  const inTerm = state.videos.filter((v) => v.term === $("term").value);
  fill($("course"), [...new Set(inTerm.map((v) => v.course))], $("course").value);
  const shown = shownVideos();
  listKey = JSON.stringify([state.videos, selected, $("term").value, $("course").value, state.queue,
    job && [job.id, job.kind]]);

  const list = $("list");
  const focused = list.contains(document.activeElement) ? document.activeElement.dataset.id : null;
  const nodes = [];
  let week = null;
  for (const v of shown) {
    if (v.module !== week) {
      week = v.module;
      nodes.push(el("div", { class: "week" }, week));
    }
    const now = job && job.id === v.id;
    const kind = queued(v.id) ? "wait" : v.documented ? "doc" : v.downloaded ? "video" : "cloud";
    const label = now ? (job.kind === "download" ? "영상 받는 중" : "문서 만드는 중")
      : { wait: "대기 중", doc: "문서 있음", video: "영상 받음", cloud: "받기 전" }[kind];
    const badge = el("span", { class: `badge ${kind === "doc" ? "on" : kind === "video" ? "video" : ""}` }, icon(kind));
    const item = el("button", { class: "item", type: "button", "data-id": v.id, "aria-current": String(v.id === selected) },
      badge, el("span", {}, el("b", {}, v.title), el("small", { class: now || kind === "wait" ? "busy" : "" }, label)));
    item.addEventListener("click", () => choose(v.id));
    nodes.push(item);
  }
  if (!nodes.length) nodes.push(el("p", { class: "quiet small" }, "아직 강의 목록이 없습니다. 로그인하면 가져옵니다."));
  const top = list.scrollTop;
  list.replaceChildren(...nodes);
  list.scrollTop = top;
  if (focused) list.querySelector(`[data-id="${CSS.escape(focused)}"]`)?.focus();

  const left = bulkCandidates().length;
  $("bulk-btn").hidden = left < 2;
  $("bulk-btn").textContent = `문서 없는 강의 ${left}개 모두 만들기`;
}

/* ---------- right side ---------- */
function setStep(name, stateName, note, progress) {
  const li = document.querySelector(`[data-step="${name}"]`);
  li.dataset.state = stateName;
  li.querySelector("small").textContent = note;
  li.style.setProperty("--p", progress || 0);
  const mark = li.querySelector(".mark");
  if (stateName === "done" && !mark.firstChild) mark.append(icon("doc"));
  if (stateName !== "done") mark.replaceChildren();
}

const ratio = (j) => (j.total ? Math.min(1, j.done / j.total) : 0);

function renderSteps(v) {
  const job = state.job && state.job.running && state.job.id === v.id ? state.job : null;
  const stage = job ? job.stage : "";
  const logging = state.job?.running && state.job.kind === "login";
  const loginNote = { in: "연결됨", out: "필요", checking: "확인 중", unknown: "확인 전" }[state.login];
  setStep("login", logging ? "now" : state.login === "in" ? "done" : "wait", logging ? "진행 중" : loginNote);

  if (stage === "download") setStep("video", "now", `${Math.round(ratio(job) * 100)}%`, ratio(job));
  else setStep("video", v.downloaded ? "done" : "wait", v.downloaded ? "받음" : "받기 전");

  const early = ["start", "download"].includes(stage);
  if (stage === "slides") setStep("frames", "now", "화면 전환 찾는 중", ratio(job) * 0.9);
  else if (stage === "frames") setStep("frames", "now", `${job.done}/${job.total}장`, 0.9 + ratio(job) * 0.1);
  else if (stage === "load" || stage === "text") setStep("frames", "done", "뽑음");
  else setStep("frames", v.documented && !early ? "done" : "wait", v.documented && !early ? "뽑음" : "1280×720");

  if (stage === "load") setStep("text", "now", "모델 여는 중", 0.02);
  else if (stage === "text") setStep("text", "now", `${Math.round(ratio(job) * 100)}%`, ratio(job));
  else setStep("text", v.documented && !job ? "done" : "wait", v.documented && !job ? "옮김" : "이 맥에서");
}

function runningText(job) {
  const waiting = state.queue?.length ? ` · 대기 ${state.queue.length}개` : "";
  if (job.kind === "login") return job.message || "로그인 창을 여는 중입니다.";
  const v = byId(job.id);
  const what = {
    start: "준비하는 중", download: "영상을 받는 중", slides: "화면이 바뀌는 곳을 찾는 중",
    frames: "키프레임과 슬라이드 글자를 읽는 중", load: "전사 모델을 여는 중", text: "말을 글로 옮기는 중",
  }[job.stage] || "작업 중";
  let extra = "";
  if (job.stage === "download" && job.total) extra = ` ${Math.round(job.done / 1048576)}/${Math.round(job.total / 1048576)}MB`;
  else if (job.stage === "text" && job.total) extra = ` · 강의 ${clock(job.total)} 중 ${clock(job.done)}`;
  const other = job.id !== selected && v ? ` · ${v.module} ${v.title}` : "";
  return what + extra + other + waiting;
}

const editedCount = () => (docCache && shownDoc === selected
  ? docCache.sections.reduce((n, s) => n + s.paragraphs.filter((p) => p.edited).length, 0) : 0);

function render() {
  const job = running();
  const busy = Boolean(job);
  $("login-dot").dataset.state = state.login;
  $("login-text").textContent = { in: "e-class에 로그인됨", out: "로그인이 필요합니다", checking: "로그인 확인 중", unknown: "로그인 상태 모름" }[state.login];
  $("login-btn").textContent = state.login === "in" ? "강의 목록 새로 받기" : "e-class 로그인";
  $("login-btn").disabled = busy || state.login === "checking";
  renderList();
  renderUpdate();

  $("running").hidden = !busy;
  if (busy) {
    $("running-text").textContent = runningText(job);
    const p = $("progress");
    if (job.total && job.stage !== "load") p.value = ratio(job);
    else p.removeAttribute("value");
    $("cancel-btn").hidden = job.kind === "login";
    $("cancel-btn").textContent = state.queue?.length ? "모두 중지" : "중지";
  }

  const v = current();
  $("head").hidden = $("steps").hidden = !v;
  $("empty").hidden = Boolean(v);
  if (!v) {
    $("setup").hidden = true;
    $("doc").replaceChildren();
    return;
  }
  $("title").textContent = `${v.course} ${v.module}`;
  $("subtitle").textContent = `${v.title} · ${v.term}`;
  const mine = busy && job.id === v.id;
  const waiting = queued(v.id);
  const loginBusy = busy && job.kind === "login";
  $("download-btn").hidden = v.downloaded || waiting || mine;
  $("download-btn").disabled = loginBusy;
  $("download-btn").textContent = busy ? "영상 받기 대기열에 넣기" : "영상만 받기";
  $("export-btn").hidden = !v.documented || mine;
  $("make-btn").disabled = mine || loginBusy;
  const again = v.documented && !redo;
  const make = again ? "다시 만들기" : v.documented ? "이 설정으로 다시 만들기" : v.downloaded ? "문서 만들기" : "받아서 문서 만들기";
  $("make-btn").textContent = waiting ? "대기열에서 빼기" : mine ? "만드는 중" : busy && !again ? `${make} (대기열에)` : make;
  $("make-btn").className = again || waiting ? "btn btn-ghost" : "btn btn-solid";
  $("export-btn").className = again && !waiting ? "btn btn-solid" : "btn btn-ghost";
  $("setup").hidden = again || mine || waiting;
  const edits = editedCount();
  $("setup-note").textContent = edits
    ? `직접 고친 문단 ${edits}개는 새로 만들면 사라집니다. 받아 적을 때 참고하지만 그래도 틀릴 수 있습니다.`
    : "받아 적을 때 참고하지만 그래도 틀릴 수 있습니다. 1시간 강의는 10분 넘게 걸립니다.";
  $("setup-note").className = edits ? "small warn" : "quiet small";
  renderSteps(v);
}

/* ---------- document ---------- */
function paragraph(id, s, i, p) {
  const node = el("p", { "data-t": p.t, "data-s": s, "data-i": i });
  const head = el("div", { class: "line-head" }, timeButton(id, p.t, "stamp", clock(p.t)));
  if (p.edited) head.append(el("span", { class: "edited", title: `처음 받아 적은 글: ${p.asr || ""}` }, "고침"));
  const fix = el("button", { class: "fix", type: "button", "aria-label": `${clock(p.t)} 문단 고치기` }, "고치기");
  fix.addEventListener("click", () => editParagraph(node, id, s, i));
  head.append(fix);
  node.append(head, el("span", { class: "say" }, p.text));
  return node;
}

function editParagraph(node, id, s, i) {
  const p = docCache.sections[s].paragraphs[i];
  const box = el("textarea", { "aria-label": `${clock(p.t)} 문단 고치기`, rows: "5" });
  box.value = p.text;
  const save = el("button", { class: "btn btn-soft", type: "button" }, "저장");
  const cancel = el("button", { class: "btn btn-ghost", type: "button" }, "취소");
  const actions = el("div", { class: "edit-actions" }, save, cancel);
  if (p.edited) {
    const undo = el("button", { class: "btn btn-ghost", type: "button" }, "처음 글로 되돌리기");
    undo.addEventListener("click", () => { box.value = p.asr; box.focus(); });
    actions.append(undo);
  }
  actions.append(el("span", { class: "quiet small" }, "⌘Enter 저장 · Esc 취소"));
  const back = () => {
    const fresh = paragraph(id, s, i, docCache.sections[s].paragraphs[i]);
    node.replaceWith(fresh);
    fresh.querySelector(".fix").focus();
  };
  const commit = async () => {
    save.disabled = true;
    try {
      docCache.sections[s].paragraphs[i] = await api("/api/edit", { id, section: s, paragraph: i, text: box.value });
      back();
      render();
    } catch (e) {
      save.disabled = false;
      notice(`고친 글을 저장하지 못했습니다. ${e.message}`);
    }
  };
  save.addEventListener("click", commit);
  cancel.addEventListener("click", back);
  box.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); commit(); }
    if (e.key === "Escape") { e.preventDefault(); back(); }
  });
  node.classList.add("editing");
  node.replaceChildren(el("div", { class: "line-head" }, timeButton(id, p.t, "stamp", clock(p.t))), box, actions);
  box.focus();
  box.setSelectionRange(box.value.length, box.value.length);
}

function gutter() {
  const g = el("div", { class: "gutter", role: "separator", "aria-orientation": "vertical", tabindex: "0",
    "aria-label": "슬라이드와 글 사이 경계" });
  g.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    const card = g.parentElement, width = card.clientWidth - 28, start = sizes.split || 0.535;
    document.body.classList.add("resizing");
    dragFrom(e, g, (dx) => setSize("split", start + dx / width), saveSizes);
  });
  g.addEventListener("keydown", (e) => {
    const by = { ArrowLeft: -0.03, ArrowRight: 0.03 }[e.key];
    if (!by) return;
    e.preventDefault();
    setSize("split", (sizes.split || 0.535) + by);
    saveSizes();
  });
  return g;
}

async function showDoc() {
  const v = current();
  const want = v && v.documented && !(state.job?.running && state.job.id === v.id && state.job.kind === "document") ? v.id : null;
  if (want === shownDoc) return applyJump();
  shownDoc = want;
  docCache = null;
  $("doc").replaceChildren();
  if (playing && playing !== selected) closePlayer();
  if (!want) return;
  try {
    const doc = await api(`/api/doc?id=${encodeURIComponent(want)}`);
    if (shownDoc !== want) return;
    docCache = doc;
    $("hotwords").value = (doc.hotwords || []).join(", ");
    const nodes = doc.sections.map((s, i) => {
      const src = `/api/frame?id=${encodeURIComponent(want)}&n=${i}&t=${encodeURIComponent(token)}`;
      const alt = `${clock(s.start)}에 시작하는 슬라이드 ${i + 1}`;
      const img = el("img", { src, alt, width: "1280", height: "720", loading: "lazy" });
      const zoom = el("button", { type: "button", "aria-label": `${alt} 크게 보기` }, img);
      zoom.addEventListener("click", () => {
        $("zoom-body").replaceChildren(el("img", { src, alt, width: "1280", height: "720" }));
        $("zoom").showModal();
      });
      const speech = el("div", { class: "speech" }, ...(s.paragraphs.length
        ? s.paragraphs.map((p, j) => paragraph(want, i, j, p))
        : [el("p", { class: "quiet" }, "이 구간에는 옮길 말이 없습니다.")]));
      return el("section", { class: `slide tone-${i % 5}`, "data-slide": i + 1 },
        el("div", { class: "rail" }, timeButton(want, s.start, "when", clock(s.start))),
        el("div", { class: "card" },
          el("figure", {}, zoom, el("figcaption", {}, `슬라이드 ${i + 1} · ${clock(s.start)}부터 ${clock(s.end)}까지`,
            timeButton(want, s.start, "btn replay", "이 슬라이드부터 재생"))), gutter(), speech));
    });
    const note = el("p", { class: "quiet small doc-note" },
      `슬라이드 ${doc.sections.length}장. 시각을 누르면 그 부분부터 영상이 나옵니다. 음성 인식 결과라 틀린 단어가 있을 수 있으니 문단 위에 마우스를 올려 ‘고치기’로 바로잡으세요.`);
    $("doc").replaceChildren(note, ...nodes);
    render();
    applyJump();
  } catch (e) {
    shownDoc = null;
    notice(`문서를 열지 못했습니다. ${e.message}`);
  }
}

function applyJump() {
  if (!pendingJump || pendingJump.id !== shownDoc) return;
  const hit = pendingJump;
  pendingJump = null;
  const target = hit.kind === "speech"
    ? $("doc").querySelector(`p[data-s="${hit.slide - 1}"][data-i="${hit.paragraph}"]`)
    : $("doc").querySelector(`[data-slide="${hit.slide}"]`);
  if (!target) return;
  target.scrollIntoView({ block: hit.kind === "speech" ? "center" : "start" });
  if (hit.kind === "speech") {
    target.classList.remove("found");
    void target.offsetWidth;
    target.classList.add("found");
  }
}

function choose(id) {
  showPage(null);
  selected = id;
  redo = false;
  $("hotwords").value = "";
  notice("");
  render();
  showDoc();
  $("main").scrollTop = 0;
  renderChatContext();
}

/* ---------- search ---------- */
function marked(text, query) {
  const letters = [...query.replace(/\s+/g, "")].map((c) => c.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!letters.length) return [text];
  const re = new RegExp(letters.join("\\s*"), "gi");
  const out = [];
  let last = 0;
  for (const m of text.matchAll(re)) {
    out.push(text.slice(last, m.index), el("mark", {}, m[0]));
    last = m.index + m[0].length;
  }
  out.push(text.slice(last));
  return out;
}

async function search(query) {
  query = query.trim();
  if (!query) return;
  showPage("results");
  $("results-title").textContent = `‘${query}’ 찾는 중`;
  $("results-note").textContent = "";
  $("results-list").replaceChildren();
  try {
    const data = await api(`/api/search?q=${encodeURIComponent(query)}`);
    $("results-title").textContent = data.total ? `‘${query}’ ${data.total}곳` : `‘${query}’를 찾지 못했습니다`;
    $("results-note").textContent = data.total
      ? "띄어쓰기는 무시하고 찾습니다. 누르면 그 부분으로 갑니다." + (data.total > data.hits.length ? ` 앞의 ${data.hits.length}곳만 보입니다.` : "")
      : "음성 인식이 다르게 적었을 수 있습니다. 한글 발음으로도 찾아 보세요. (예: CIDR → 사이더)";
    const groups = new Map();
    for (const h of data.hits) {
      if (!groups.has(h.id)) groups.set(h.id, []);
      groups.get(h.id).push(h);
    }
    $("results-list").replaceChildren(...[...groups.values()].map((hits) => {
      const first = hits[0];
      return el("section", { class: "hit-group" },
        el("h2", {}, `${first.course} ${first.module} ${first.title}`, el("span", {}, `${hits.length}곳`)),
        ...hits.map((h) => {
          const b = el("button", { class: "hit", type: "button" },
            el("span", { class: "stamp" }, clock(h.t)),
            el("span", {}, el("small", {}, `슬라이드 ${h.slide} · ${h.kind === "slide" ? "슬라이드 글자" : "받아 적은 말"}`),
              ...marked(h.text, query)));
          b.addEventListener("click", () => {
            pendingJump = h;
            if (selected === h.id && shownDoc === h.id) { showPage(null); applyJump(); } else choose(h.id);
          });
          return b;
        }));
    }));
  } catch (e) {
    $("results-title").textContent = "찾지 못했습니다";
    $("results-note").textContent = e.message;
  }
}

/* ---------- asking Claude ---------- */
let chat = { id: null, log: [], seq: 0, timer: null };

function chatOpen(open) {
  $("chat").hidden = !open;
  document.body.classList.toggle("chatting", open);
  $("ask-btn").setAttribute("aria-pressed", String(open));
  placePlayer();
  if (open) {
    if (codeReady === null) claude("/api/claude");
    renderChatContext();
    renderChat();
    if ($("chat-history").hidden) $("chat-input").focus();
  }
}

function renderChatContext() {
  const v = current();
  $("chat-context").textContent = v && v.documented
    ? `지금 보는 강의: ${v.module} ${v.title}. 다른 강의도 물어볼 수 있습니다.`
    : "문서가 있는 강의를 고르면 그 강의를 기준으로 답합니다.";
}

function visibleSlide() {
  const top = $("main").getBoundingClientRect().top + 80;
  for (const s of document.querySelectorAll("#doc .slide")) {
    if (s.getBoundingClientRect().bottom > top) return Number(s.dataset.slide);
  }
  return null;
}

const TOOL_NAMES = { list_lectures: "강의 목록", read_lecture: "강의 읽음", get_slide: "슬라이드 봄", search_lectures: "강의에서 찾음" };

/* Claude's markdown, built as DOM nodes (no HTML from the answer is trusted). */
function inline(text, lecture) {
  const out = [];
  const re = /\*\*([^*]+)\*\*|`([^`]+)`|\[?\b(\d{1,2}):([0-5]\d)(?::([0-5]\d))?\b\]?/g;
  let last = 0;
  for (const m of text.matchAll(re)) {
    out.push(text.slice(last, m.index));
    if (m[1]) out.push(el("b", {}, m[1]));
    else if (m[2]) out.push(el("code", {}, m[2]));
    else {
      const sec = m[5] !== undefined ? Number(m[3]) * 3600 + Number(m[4]) * 60 + Number(m[5]) : Number(m[3]) * 60 + Number(m[4]);
      const v = lecture && byId(lecture);
      out.push(v && v.downloaded ? timeButton(lecture, sec, "stamp", clock(sec)) : m[0]);
    }
    last = m.index + m[0].length;
  }
  out.push(text.slice(last));
  return out;
}

function markdown(text, lecture) {
  const nodes = [];
  let list = null;
  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    const bullet = line.match(/^\s*[-*•]\s+(.*)$/), numbered = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (bullet || numbered) {
      const kind = bullet ? "ul" : "ol";
      if (!list || list.tagName.toLowerCase() !== kind) { list = el(kind); nodes.push(list); }
      list.append(el("li", {}, ...inline((bullet || numbered)[1], lecture)));
      continue;
    }
    list = null;
    if (!line.trim()) continue;
    const head = line.match(/^#{1,4}\s+(.*)$/);
    nodes.push(head ? el("h4", {}, ...inline(head[1], lecture)) : el("p", {}, ...inline(line, lecture)));
  }
  return nodes;
}

function renderChat() {
  const log = $("chat-log");
  const nodes = chat.log.map((m) => {
    if (m.role === "me") return el("div", { class: "msg me" }, m.text);
    const box = el("div", { class: "msg claude" });
    if (m.tools?.length) box.append(el("div", { class: "tools" }, [...new Set(m.tools.map((t) => TOOL_NAMES[t] || t))].join(" · ")));
    box.append(...markdown(m.text || "", m.lecture));
    if (m.running) box.lastElementChild ? box.lastElementChild.classList.add("typing") : box.append(el("p", { class: "typing quiet" }, "생각하는 중"));
    if (m.error) box.append(el("p", { class: "msg error" }, m.error));
    return box;
  });
  if (!nodes.length) {
    const empty = el("div", { class: "chat-empty" });
    if (codeReady === false) {
      empty.append(el("p", {}, "앱 안에서 물어보려면 Claude Code가 필요합니다."),
        el("p", { class: "quiet small" }, "터미널에서 curl -fsSL https://claude.ai/install.sh | bash 를 실행하고, claude를 한 번 실행해 로그인하세요. 그다음 이 창을 다시 여세요."));
    } else {
      empty.append(el("p", { class: "quiet small" }, "이렇게 물어보세요"));
      for (const q of ["이 강의 핵심을 다섯 줄로 정리해 줘", "지금 보는 슬라이드의 손글씨를 풀어서 설명해 줘",
        "받아 적은 글에서 틀린 전공 용어를 찾아 바로잡아 줘", "시험에 나올 만한 문제 3개 만들어 줘"]) {
        const b = el("button", { type: "button" }, q);
        b.addEventListener("click", () => { $("chat-input").value = q; $("chat-input").focus(); });
        empty.append(b);
      }
    }
    nodes.push(empty);
  }
  const atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  log.replaceChildren(...nodes);
  if (atEnd) log.scrollTop = log.scrollHeight;
  const busy = chat.log.some((m) => m.running);
  $("chat-send").disabled = busy;
  $("chat-stop").hidden = !busy;
}

async function askClaude(question) {
  question = question.trim();
  if (!question || chat.log.some((m) => m.running)) return;
  const v = current();
  const lecture = v && v.documented ? v.id : null;
  chat.log.push({ role: "me", text: question });
  const answer = { role: "claude", text: "", tools: [], running: true, lecture };
  chat.log.push(answer);
  $("chat-input").value = "";
  renderChat();
  $("chat-log").scrollTop = $("chat-log").scrollHeight;
  try {
    const r0 = await api("/api/ask", { question, id: lecture, slide: lecture ? visibleSlide() : null, chat: chat.id });
    chat.seq = r0.seq;
    chat.id = r0.chat;
    const tick = async () => {
      try {
        const r = await api("/api/ask");
        if (r.seq !== chat.seq) return;
        Object.assign(answer, { text: r.text, tools: r.tools, running: r.running, error: r.error });
        renderChat();
        if (r.running) chat.timer = setTimeout(tick, 300);
        else if (!$("chat-history").hidden) loadHistory();
      } catch (e) {
        Object.assign(answer, { running: false, error: "앱과 연결이 끊겼습니다." });
        renderChat();
      }
    };
    tick();
  } catch (e) {
    Object.assign(answer, { running: false, error: e.message });
    renderChat();
  }
}

/* Past conversations: saved on this Mac when an answer finishes, reopened to keep asking. */
function lectureName(id) {
  const v = id && byId(id);
  return v ? `${v.module} ${v.title}` : id ? "목록에 없는 강의" : "강의를 고르지 않고 물음";
}

function when(sec) {
  const d = new Date(sec * 1000), now = new Date();
  const hm = d.toLocaleTimeString("ko-KR", { hour: "numeric", minute: "2-digit" });
  if (d.toDateString() === now.toDateString()) return `오늘 ${hm}`;
  return d.getFullYear() === now.getFullYear()
    ? `${d.getMonth() + 1}월 ${d.getDate()}일` : `${d.getFullYear()}. ${d.getMonth() + 1}. ${d.getDate()}.`;
}

function showHistory(open) {
  $("chat-history").hidden = !open;
  $("chat-log").hidden = open;
  $("chat-form").hidden = open;
  $("chat-past").setAttribute("aria-pressed", String(open));
  $("chat-past").textContent = open ? "지금 대화로" : "지난 대화";
  if (open) loadHistory();
  else $("chat-input").focus();
}

async function loadHistory() {
  const list = $("chat-history-list"), note = $("chat-history-note");
  note.textContent = "불러오는 중";
  try {
    const { chats } = await api("/api/chats");
    note.textContent = chats.length
      ? `${chats.length}개 대화. 누르면 이어서 물어볼 수 있습니다.`
      : "아직 저장된 대화가 없습니다. 답을 받으면 여기에 남습니다.";
    list.replaceChildren(...chats.map((c) => {
      const open = el("button", { type: "button", class: "past-open" },
        el("b", {}, c.title || "제목 없음"),
        el("span", { class: "quiet small" }, `${lectureName(c.lecture)} · ${when(c.updated)} · 질문 ${c.count}개`));
      open.addEventListener("click", () => openChat(c.id));
      const del = el("button", { type: "button", class: "btn btn-ghost past-delete", "aria-label": `${c.title} 지우기` }, "지우기");
      del.addEventListener("click", async () => {
        if (!del.dataset.armed) {
          del.dataset.armed = "1";
          del.textContent = "정말 지우기";
          setTimeout(() => { delete del.dataset.armed; del.textContent = "지우기"; }, 3000);
          return;
        }
        try {
          await api("/api/chat-delete", { id: c.id });
          if (chat.id === c.id) chat.id = null;   // the open copy stays on screen; a new question starts fresh
          loadHistory();
        } catch (e) { note.textContent = e.message; }
      });
      return el("li", { class: chat.id === c.id ? "current" : "" }, open, del);
    }));
  } catch (e) {
    note.textContent = `지난 대화를 불러오지 못했습니다: ${e.message}`;
  }
}

async function openChat(id) {
  if (chat.log.some((m) => m.running)) return notice("답이 끝난 뒤에 열 수 있습니다.");
  try {
    const c = await api(`/api/chat?id=${encodeURIComponent(id)}`);
    clearTimeout(chat.timer);
    chat = { id: c.id, log: [], seq: 0, timer: null };
    for (const t of c.turns || []) {
      chat.log.push({ role: "me", text: t.q });
      chat.log.push({ role: "claude", text: t.a || "", tools: t.tools || [], error: t.error, lecture: t.lecture });
    }
    showHistory(false);
    renderChat();
    $("chat-log").scrollTop = $("chat-log").scrollHeight;
  } catch (e) {
    $("chat-history-note").textContent = e.message;
  }
}

/* ---------- polling and actions ---------- */
async function poll() {
  try {
    state = await api("/api/state");
    if (!layout && state.layout) {
      place = state.player;
      layout = state.layout;
      sizes = state.sizes || {};
      applyLayout();
      applySizes();
    }
    const ended = state.ended || [];
    if (lastSeq === null) lastSeq = ended.length ? ended[ended.length - 1].seq : 0;
    for (const e of ended.filter((x) => x.seq > lastSeq)) {
      const v = byId(e.id);
      const name = v ? `${v.module} ${v.title}: ` : "";
      if (e.stage === "error") notice(name + e.error);
      else if (e.stage === "done" && e.kind === "login") notice("강의 목록을 새로 가져왔습니다.", true);
      if (e.id === selected) shownDoc = null;
      lastSeq = e.seq;
    }
    render();
    await showDoc();
  } catch (e) {
    notice("앱과 연결이 끊겼습니다. 창을 닫고 다시 열어 주세요.");
  }
  setTimeout(poll, state.job?.running ? 700 : 2000);
}

async function act(path, body) {
  notice("");
  try {
    const data = await api(path, body);
    state = await api("/api/state");
    render();
    await showDoc();
    return data;
  } catch (e) {
    notice(e.message);
  }
}

$("login-btn").addEventListener("click", () => act("/api/login", {}));
$("download-btn").addEventListener("click", () => act("/api/download", { id: selected }));
$("make-btn").addEventListener("click", () => {
  const v = current();
  if (queued(v.id)) { act("/api/dequeue", { id: v.id }); return; }
  if (v.documented && !redo) {
    redo = true;       // first press shows the term box; the old document stays until the new one is ready
    render();
    $("hotwords").focus();
    return;
  }
  redo = false;
  act("/api/document", { id: selected, hotwords: $("hotwords").value });
});
$("export-btn").addEventListener("click", async () => {
  const b = $("export-btn");
  b.disabled = true;
  b.textContent = "PDF 만드는 중…";
  const data = await act("/api/export", { id: selected });
  b.disabled = false;
  b.textContent = "PDF로 저장";
  if (data) notice(`PDF로 저장했습니다: ${data.path}`, true);
});
$("bulk-btn").addEventListener("click", () => {
  const ids = bulkCandidates().map((v) => v.id);
  $("bulk-title").textContent = `강의 ${ids.length}개를 차례로 문서로 만들까요?`;
  $("bulk-text").textContent = `영상을 받고 글로 옮기는 데 강의 하나에 10~20분쯤 걸립니다. 그동안 맥이 잠들지 않게 하고, 하나씩 끝날 때마다 알림을 보냅니다. ‘모두 중지’로 언제든 멈출 수 있습니다.`;
  $("bulk").returnValue = "";
  $("bulk").showModal();
  $("bulk").addEventListener("close", () => {
    if ($("bulk").returnValue === "yes") act("/api/document-many", { ids });
  }, { once: true });
});
$("cancel-btn").addEventListener("click", () => act("/api/cancel", {}));
$("notice-btn").addEventListener("click", () => notice(""));
$("video").addEventListener("timeupdate", () => {
  if (playing === shownDoc) markPlaying($("video").currentTime);
  $("player-note").textContent = `${clock($("video").currentTime)} 재생 위치`;
});
$("video").addEventListener("error", () => {
  if (playing) $("player-note").textContent = "영상을 열지 못했습니다. 파일이 있는지 확인하세요.";
});
$("back-btn").addEventListener("click", () => { $("video").currentTime -= 10; });
$("forward-btn").addEventListener("click", () => { $("video").currentTime += 10; });
$("close-btn").addEventListener("click", closePlayer);
$("grip").addEventListener("pointerdown", startDrag);
document.querySelector(".player-bar").addEventListener("pointerdown", startDrag);
$("grip").addEventListener("dblclick", resetPlace);
$("grip").addEventListener("keydown", nudge);
$("player-resize").addEventListener("pointerdown", (e) => {
  e.preventDefault();
  const start = $("player").offsetWidth;
  // up or left grows it; follow whichever way the pointer moved more (height counts as 16:9 width)
  const grow = (dx, dy) => (Math.abs(dx) >= Math.abs(dy * 16 / 9) ? -dx : -dy * 16 / 9);
  dragFrom(e, $("player-resize"), (dx, dy) => resizePlayer(start + grow(dx, dy)), () => { saveSizes(); if (place) savePlace(); });
});
$("player-resize").addEventListener("keydown", (e) => {
  const by = { ArrowLeft: 40, ArrowUp: 40, ArrowRight: -40, ArrowDown: -40 }[e.key];
  if (!by) return;
  e.preventDefault();
  resizePlayer($("player").offsetWidth + by);
  saveSizes();
});
splitter($("split-side"), "side", () => (document.body.dataset.list === "right" ? -1 : 1), () => $("main").previousElementSibling.offsetWidth || 308);
splitter($("split-video"), "video", () => -1, () => $("player").offsetWidth);
splitter($("split-chat"), "chat", () => -1, () => $("chat").offsetWidth);
$("sizes-reset").addEventListener("click", () => {
  sizes = {};
  place = null;
  applySizes();
  saveSizes();
  savePlace();
});
new ResizeObserver(placePlayer).observe($("player"));
addEventListener("resize", placePlayer);
$("claude-on").addEventListener("click", () => claude("/api/claude-connect", {}));
$("claude-off").addEventListener("click", () => claude("/api/claude-disconnect", {}));
$("settings").addEventListener("change", (e) => {
  if (layout && e.target.name in layout) setLayout(e.target.name, e.target.value);
});
$("settings-btn").addEventListener("click", () => showPage(page === "settings" ? null : "settings"));
$("about-btn").addEventListener("click", () => showPage(page === "about" ? null : "about"));
for (const b of document.querySelectorAll(".page-close")) b.addEventListener("click", () => showPage(null));
$("check-btn").addEventListener("click", () => act("/api/check-update", {}));
$("release-btn").addEventListener("click", () => act("/api/open-release", {}));
$("author-btn").addEventListener("click", () => act("/api/open-page", { page: "author" }));
$("repo-btn").addEventListener("click", () => act("/api/open-page", { page: "repo" }));
$("toast-open").addEventListener("click", () => showPage("about"));
$("toast-later").addEventListener("click", () => { dismissed = true; renderUpdate(); });
$("term").addEventListener("change", renderList);
$("course").addEventListener("change", renderList);
$("search-form").addEventListener("submit", (e) => { e.preventDefault(); search($("search").value); });
$("ask-btn").addEventListener("click", () => chatOpen($("chat").hidden));
$("chat-close").addEventListener("click", () => { chatOpen(false); $("ask-btn").focus(); });
$("chat-new").addEventListener("click", () => {
  if (chat.log.some((m) => m.running)) api("/api/ask-stop", {}).catch(() => {});
  clearTimeout(chat.timer);
  chat = { id: null, log: [], seq: 0, timer: null };
  showHistory(false);
  renderChat();
  $("chat-input").focus();
});
$("chat-past").addEventListener("click", () => showHistory($("chat-history").hidden));
$("chat-stop").addEventListener("click", () => api("/api/ask-stop", {}).catch(() => {}));
$("chat-form").addEventListener("submit", (e) => { e.preventDefault(); askClaude($("chat-input").value); });
$("chat-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); askClaude($("chat-input").value); }
});
document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && ["f", "k"].includes(e.key.toLowerCase())) {
    e.preventDefault();
    $("search").focus();
    $("search").select();
  } else if (e.key === " " && !typing(e.target) && !e.target.closest("button") && !$("player").hidden) {
    e.preventDefault();
    const video = $("video");
    if (video.paused) video.play().catch(() => {}); else video.pause();
  } else if (e.key === "Escape" && page && !typing(e.target) && !document.querySelector("dialog[open]")) {
    showPage(null);
  }
});

poll();
