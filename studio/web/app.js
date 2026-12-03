"use strict";

const token = new URLSearchParams(location.search).get("t") || "";
const $ = (id) => document.getElementById(id);
const ICONS = {
  cloud: '<path d="M12 4v11m0 0-4-4m4 4 4-4M5 20h14"/>',
  video: '<path d="M8 6.5v11l9-5.5z"/>',
  doc: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
};
let state = { videos: [], job: null, login: "unknown" };
let selected = null;
let shownDoc = null;     // id of the document currently rendered
let seenJob = "";        // to react once when a job ends
let listKey = "";
let redo = false;        // the user asked to rebuild an existing document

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

function notice(text, ok = false) {
  $("notice-text").textContent = text;
  $("notice").classList.toggle("ok", ok);
  $("notice").hidden = !text;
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

function renderList() {
  const key = JSON.stringify([state.videos, selected, $("term").value, $("course").value]);
  if (key === listKey) return;
  const terms = [...new Set(state.videos.map((v) => v.term))];
  fill($("term"), terms, $("term").value);
  const inTerm = state.videos.filter((v) => v.term === $("term").value);
  fill($("course"), [...new Set(inTerm.map((v) => v.course))], $("course").value);
  const shown = inTerm.filter((v) => v.course === $("course").value);
  listKey = JSON.stringify([state.videos, selected, $("term").value, $("course").value]);

  const list = $("list");
  const focused = list.contains(document.activeElement) ? document.activeElement.dataset.id : null;
  const nodes = [];
  let week = null;
  for (const v of shown) {
    if (v.module !== week) {
      week = v.module;
      nodes.push(el("div", { class: "week" }, week));
    }
    const kind = v.documented ? "doc" : v.downloaded ? "video" : "cloud";
    const label = { doc: "문서 있음", video: "영상 받음", cloud: "받기 전" }[kind];
    const badge = el("span", { class: `badge ${kind === "doc" ? "on" : kind === "video" ? "video" : ""}` }, icon(kind));
    const item = el("button", { class: "item", type: "button", "data-id": v.id, "aria-current": String(v.id === selected) },
      badge, el("span", {}, el("b", {}, v.title), el("small", {}, label)));
    item.addEventListener("click", () => choose(v.id));
    nodes.push(item);
  }
  if (!nodes.length) nodes.push(el("p", { class: "quiet small" }, "아직 강의 목록이 없습니다. 로그인하면 가져옵니다."));
  const top = list.scrollTop;
  list.replaceChildren(...nodes);
  list.scrollTop = top;
  if (focused) list.querySelector(`[data-id="${CSS.escape(focused)}"]`)?.focus();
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
  if (job.kind === "login") return job.message || "로그인 창을 여는 중입니다.";
  const v = state.videos.find((x) => x.id === job.id);
  const what = {
    start: "준비하는 중", download: "영상을 받는 중", slides: "화면이 바뀌는 곳을 찾는 중",
    frames: "키프레임을 뽑는 중", load: "전사 모델을 여는 중", text: "말을 글로 옮기는 중",
  }[job.stage] || "작업 중";
  let extra = "";
  if (job.stage === "download" && job.total) extra = ` ${Math.round(job.done / 1048576)}/${Math.round(job.total / 1048576)}MB`;
  else if (job.stage === "text" && job.total) extra = ` · 강의 ${clock(job.total)} 중 ${clock(job.done)}`;
  const other = job.id !== selected && v ? ` · ${v.module} ${v.title}` : "";
  return what + extra + other;
}

function render() {
  const busy = Boolean(state.job?.running);
  $("login-dot").dataset.state = state.login;
  $("login-text").textContent = { in: "e-class에 로그인됨", out: "로그인이 필요합니다", checking: "로그인 확인 중", unknown: "로그인 상태 모름" }[state.login];
  $("login-btn").textContent = state.login === "in" ? "강의 목록 새로 받기" : "e-class 로그인";
  $("login-btn").disabled = busy || state.login === "checking";
  renderList();

  $("running").hidden = !busy;
  if (busy) {
    $("running-text").textContent = runningText(state.job);
    const p = $("progress");
    if (state.job.total && state.job.stage !== "load") p.value = ratio(state.job);
    else p.removeAttribute("value");
    $("cancel-btn").hidden = state.job.kind === "login";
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
  const mine = busy && state.job.id === v.id;
  $("download-btn").hidden = v.downloaded;
  $("download-btn").disabled = busy;
  $("export-btn").hidden = !v.documented || mine;
  $("make-btn").disabled = busy;
  const again = v.documented && !redo;
  $("make-btn").textContent = again ? "다시 만들기" : v.documented ? "이 설정으로 다시 만들기" : v.downloaded ? "문서 만들기" : "받아서 문서 만들기";
  $("make-btn").className = again ? "btn btn-ghost" : "btn btn-solid";
  $("export-btn").className = again ? "btn btn-solid" : "btn btn-ghost";
  $("setup").hidden = again || mine;
  renderSteps(v);
}

async function showDoc() {
  const v = current();
  const want = v && v.documented && !(state.job?.running && state.job.id === v.id) ? v.id : null;
  if (want === shownDoc) return;
  shownDoc = want;
  $("doc").replaceChildren();
  if (playing && playing !== selected) closePlayer();
  if (!want) return;
  try {
    const doc = await api(`/api/doc?id=${encodeURIComponent(want)}`);
    if (shownDoc !== want) return;
    $("hotwords").value = (doc.hotwords || []).join(", ");
    const nodes = doc.sections.map((s, i) => {
      const src = `/api/frame?id=${encodeURIComponent(want)}&n=${i}&t=${encodeURIComponent(token)}`;
      const alt = `${clock(s.start)}에 시작하는 슬라이드`;
      const img = el("img", { src, alt, width: "1280", height: "720", loading: "lazy" });
      const zoom = el("button", { type: "button", "aria-label": `${alt} 크게 보기` }, img);
      zoom.addEventListener("click", () => {
        $("zoom-body").replaceChildren(el("img", { src, alt, width: "1280", height: "720" }));
        $("zoom").showModal();
      });
      const speech = el("div", { class: "speech" }, ...(s.paragraphs.length
        ? s.paragraphs.map((p) => el("p", { "data-t": p.t },
          timeButton(want, p.t, "stamp", clock(p.t)), p.text))
        : [el("p", { class: "quiet" }, "이 구간에는 옮길 말이 없습니다.")]));
      return el("section", { class: `slide tone-${i % 5}` },
        el("div", { class: "rail" }, timeButton(want, s.start, "when", clock(s.start))),
        el("div", { class: "card" },
          el("figure", {}, zoom, el("figcaption", {}, `${clock(s.start)}부터 ${clock(s.end)}까지`,
            timeButton(want, s.start, "btn replay", "이 슬라이드부터 재생"))), speech));
    });
    const note = el("p", { class: "quiet small" },
      `슬라이드 ${doc.sections.length}장. 시각을 누르면 그 부분부터 영상이 나옵니다. 음성 인식 결과라 틀린 단어가 있을 수 있습니다.`);
    note.style.margin = "0 0 14px";
    $("doc").replaceChildren(note, ...nodes);
  } catch (e) {
    shownDoc = null;
    notice(`문서를 열지 못했습니다. ${e.message}`);
  }
}

function choose(id) {
  selected = id;
  redo = false;
  $("hotwords").value = "";
  notice("");
  render();
  showDoc();
  $("main").scrollTop = 0;
}

async function poll() {
  try {
    state = await api("/api/state");
    const job = state.job;
    const mark = job ? `${job.kind}:${job.id}:${job.running}:${job.stage}` : "";
    if (job && !job.running && mark !== seenJob) {
      if (job.stage === "error") notice(job.error);
      else if (job.stage === "done" && job.kind === "login") notice("강의 목록을 새로 가져왔습니다.", true);
      if (job.id === selected) shownDoc = null;
    }
    seenJob = mark;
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
  if (current().documented && !redo) {
    redo = true;       // first press shows the term box; the old document stays until the new one is ready
    render();
    $("hotwords").focus();
    return;
  }
  redo = false;
  act("/api/document", { id: selected, hotwords: $("hotwords").value });
});
$("export-btn").addEventListener("click", async () => {
  const data = await act("/api/export", { id: selected });
  if (data) notice(`저장했습니다: ${data.path}`, true);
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
$("size-btn").addEventListener("click", () => {
  const big = $("player").classList.toggle("big");
  $("size-btn").textContent = big ? "작게" : "크게";
  $("size-btn").setAttribute("aria-pressed", String(big));
});
$("close-btn").addEventListener("click", closePlayer);
$("term").addEventListener("change", renderList);
$("course").addEventListener("change", renderList);

poll();
