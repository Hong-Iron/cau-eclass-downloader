#!/usr/bin/env python3
"""
Rebuild videos.json from e-class.

Runs a dedicated Chrome profile (.browser_profile, separate from your normal
Chrome). The first run opens a window where you log in yourself; afterwards the
session is reused and the refresh runs in the background.

    python eclass_refresh.py             # refresh videos.json
    python eclass_refresh.py --headed    # show the browser window
    python eclass_refresh.py --force     # overwrite even if far fewer videos are found

Videos that were found earlier but are hidden now (the school closes lecture
periods) are kept in videos.json, because their files may still be on the CDN.
"""

import json
import os
import shutil
import sys
import time

from playwright.sync_api import sync_playwright

from eclass_video_downloader import HERE, MANIFEST

BASE = "https://eclass3.cau.ac.kr"
PROFILE = os.path.join(HERE, ".browser_profile")
VIDEO_TYPES = {"mp4", "movie", "everlec"}
LOGIN_TIMEOUT = 300  # seconds

# Runs inside the logged-in e-class page. Progress is exposed as window.__R.
SCAN_JS = r"""
() => {
window.__R = {stage: 'courses', total: 0, finished: 0, nCourses: 0, vids: [], errs: [], done: false};
(async () => {
  try {
    const J = {Accept: 'application/json'};
    const get = async u => {
      let out = [], url = u;
      while (url) {
        const r = await fetch(url, {headers: J, credentials: 'include'});
        const d = await r.json();
        if (Array.isArray(d)) out = out.concat(d);
        const m = (r.headers.get('link') || '').match(/<([^>]+)>;\s*rel="next"/);
        url = m ? m[1] : null;
      }
      return out;
    };

    // Open the lecture the way the site does, to learn this term's real item id.
    const resolveReal = async (cid, it) => {
      const sl = await (await fetch(
        `/api/v1/courses/${cid}/external_tools/sessionless_launch?id=${it.content_id}&url=${encodeURIComponent(it.external_url)}`,
        {headers: J, credentials: 'include'})).json();
      if (!sl.url) throw new Error('no launch url');
      const html = await (await fetch(sl.url, {credentials: 'include'})).text();
      const form = new DOMParser().parseFromString(html, 'text/html').querySelector('form');
      if (!form) throw new Error('no launch form');
      const fd = new URLSearchParams();
      form.querySelectorAll('input[name]').forEach(i => fd.append(i.name, i.value));
      const res = await fetch(form.getAttribute('action'), {
        method: 'POST', body: fd, credentials: 'include',
        headers: {'Content-Type': 'application/x-www-form-urlencoded'}});
      const m = (await res.text()).match(/data-item_id="(\d+)"/);
      if (!m) throw new Error('no item id (http ' + res.status + ')');
      return +m[1];
    };

    const courses = (await get('/api/v1/courses?per_page=100&include[]=term')).filter(c => c.name);
    window.__R.nCourses = courses.length;
    window.__R.stage = 'modules';

    const jobs = [];
    await Promise.all(courses.map(async c => {
      let mods = [];
      try { mods = await (await fetch(`/api/v1/courses/${c.id}/modules?include[]=items&per_page=100`,
                                      {headers: J, credentials: 'include'})).json(); } catch (e) {}
      if (!Array.isArray(mods)) return;
      for (const m of mods) for (const it of (m.items || [])) {
        if (it.type === 'ExternalTool' && /lecture_attendance\/items\/view\/\d+/.test(it.external_url || ''))
          jobs.push({c, m, it});
      }
    }));
    window.__R.total = jobs.length;
    window.__R.stage = 'items';

    let idx = 0;
    const worker = async () => {
      while (idx < jobs.length) {
        const {c, m, it} = jobs[idx++];
        try {
          const real = await resolveReal(c.id, it);
          const tok = (document.cookie.match(/xn_api_token=([^;]+)/) || [])[1];
          if (!tok) throw new Error('no api token');
          const r = await fetch(`/learningx/api/v1/courses/${c.id}/attendance_items/${real}`,
                                {headers: {Accept: 'application/json', Authorization: 'Bearer ' + tok}, credentials: 'include'});
          if (r.status !== 200) throw new Error('http ' + r.status);
          const d = (await r.json()).item_content_data || {};
          const mm = (d.view_url || '').match(/\/em\/([A-Za-z0-9]+)/);
          if (mm && d.content_type !== 'pdf') {
            window.__R.vids.push({
              term: (c.term && c.term.name) || '기타',
              course_id: c.id, course: c.name,
              module: m.name, module_pos: m.position || 0,
              title: it.title, item_pos: it.position || 0,
              content_id: mm[1], type: d.content_type});
          }
        } catch (e) {
          window.__R.errs.push(c.name + ' / ' + it.title + ': ' + e.message);
        }
        window.__R.finished++;
      }
    };
    await Promise.all(Array.from({length: 6}, worker));
    window.__R.stage = 'done';
  } catch (e) {
    window.__R.stage = 'FAILED: ' + e.message;
  }
  window.__R.done = true;
})();
return true;
}
"""

CHECK_JS = """async () => {
  try { const r = await fetch('/api/v1/users/self', {headers: {Accept: 'application/json'}, credentials: 'include'});
        return r.status; } catch (e) { return 0; }
}"""


class RefreshError(Exception):
    pass


def open_context(p, headless):
    """Start the dedicated browser profile with an installed Chrome (or Edge as a fallback)."""
    last = None
    for channel in ("chrome", "msedge"):
        try:
            return p.chromium.launch_persistent_context(
                PROFILE, channel=channel, headless=headless, viewport={"width": 1100, "height": 800},
                args=["--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                      "--disable-backgrounding-occluded-windows"])
        except Exception as e:  # browser not installed, or profile locked by another run
            last = e
    raise RefreshError(f"Chrome 또는 Edge를 실행하지 못했습니다. 설치되어 있는지, 다른 갱신이 실행 중이 아닌지 확인하세요. ({str(last).splitlines()[0][:120]})")


def session_ok(ctx):
    """True when the browser's cookies give access to e-class (page URL does not matter)."""
    try:
        r = ctx.request.get(BASE + "/api/v1/users/self", headers={"Accept": "application/json"}, max_redirects=0)
        return r.status == 200
    except Exception:
        return False


def logged_in(ctx, page):
    if not session_ok(ctx):
        page.goto(BASE + "/", wait_until="load", timeout=60000)  # shows the login page
        return False
    page.goto(BASE + "/", wait_until="load", timeout=60000)
    return page.url.startswith(BASE)


def wait_for_login(ctx, log):
    log("브라우저 창에서 e-class에 로그인해 주세요. (최대 5분 대기)")
    deadline = time.time() + LOGIN_TIMEOUT
    while time.time() < deadline:
        time.sleep(2)
        if session_ok(ctx):
            log("로그인이 확인되었습니다.")
            return True
    return False


def scan(page, progress):
    page.evaluate(SCAN_JS)
    start = time.time()
    while True:
        time.sleep(1.5)
        st = page.evaluate("window.__R")
        progress(f"[{st['stage']}] {st['finished']}/{st['total']} 항목 · 영상 {len(st['vids'])}개 · 오류 {len(st['errs'])} · {time.time() - start:.0f}초")
        if st["done"]:
            return st


def merge(new, old):
    """New scan wins; keep older entries that are no longer listed."""
    out, seen = [], set()
    for v in new:
        if v["title"].strip() == "출석항목용":  # empty placeholder used only for attendance
            continue
        key = (v["course_id"], v["content_id"])
        if key in seen:
            continue
        seen.add(key)
        out.append(v)

    term_of = {v["course"]: (v["term"], v["course_id"]) for v in new}
    new_ids = {v["content_id"] for v in new}
    kept = 0
    for v in old:
        if v.get("type") not in VIDEO_TYPES or v["content_id"] in new_ids or v["title"].strip() == "출석항목용":
            continue
        term, cid = term_of.get(v["course"], (v.get("term", "기타"), v.get("course_id", 0)))
        v = {**v, "term": v.get("term", term), "course_id": v.get("course_id", cid),
             "module_pos": v.get("module_pos", 0), "item_pos": v.get("item_pos", 0)}
        out.append(v)
        kept += 1
    return out, kept


def _cli_progress(text):
    print("\r  " + text + "   ", end="", flush=True)


def refresh(log=print, progress=_cli_progress, force=False, headed=False):
    """Rebuild videos.json. Returns 0 on success.

    log(text)       - a normal message
    progress(text)  - a status line that is replaced by the next one
    """
    try:
        with sync_playwright() as p:
            ctx = open_context(p, headless=not headed)
            page = ctx.new_page()
            ok = logged_in(ctx, page)
            if not ok and not headed:
                ctx.close()  # a visible window is needed to log in
                ctx = open_context(p, headless=False)
                page = ctx.new_page()
                ok = logged_in(ctx, page)
            if not ok:
                if not wait_for_login(ctx, log):
                    ctx.close()
                    raise RefreshError("로그인 시간이 초과되었습니다.")
                page.goto(BASE + "/", wait_until="load")
                if not page.url.startswith(BASE):
                    ctx.close()
                    raise RefreshError(f"로그인 후 e-class로 이동하지 못했습니다: {page.url[:80]}")
            log("로그인 확인됨. 영상 목록을 가져옵니다...")

            st = scan(page, progress)
            ctx.close()
    except RefreshError as e:
        log(str(e))
        return 1

    if st["stage"].startswith("FAILED"):
        log(st["stage"])
        return 1

    old = []
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as f:
            old = json.load(f)
    old_count = sum(1 for v in old if v.get("type") in VIDEO_TYPES)

    merged, kept = merge(st["vids"], old)
    log(f"이번 스캔: 영상 {len(st['vids'])}개 · 이전 목록에서 유지: {kept}개 · 오류 {len(st['errs'])}건")
    for e in st["errs"][:10]:
        log("  - " + e)

    if old_count and len(st["vids"]) < old_count * 0.5 and not force:
        log(f"이번 결과({len(st['vids'])}개)가 기존({old_count}개)보다 훨씬 적어 저장하지 않았습니다. 확인 후 --force로 다시 실행하세요.")
        return 2

    if os.path.exists(MANIFEST):
        shutil.copy(MANIFEST, MANIFEST + ".bak")
    tmp = MANIFEST + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=1)
    os.replace(tmp, MANIFEST)
    log(f"저장 완료: {MANIFEST} (영상 {len(merged)}개)")
    return 0


def main():
    code = refresh(force="--force" in sys.argv, headed="--headed" in sys.argv)
    print()
    sys.exit(code)


if __name__ == "__main__":
    main()
