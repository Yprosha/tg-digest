#!/usr/bin/env python3
"""Collect recent posts of public Telegram channels from t.me/s/<channel>.

Usage: fetch.py CHANNELS_FILE OUT_JSON [--hours 24 | --state digests/state.json]
With --state the window starts an hour before the end of the previous digest
(at least 24 and at most 72 hours).
CHANNELS_FILE: one @username per line (# starts a comment).
Exit code 2 if any channel could not be read; the JSON lists them in "failed".
"""
import argparse, html, json, os, re, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

MAX_PAGES = 15


def get(url):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.geturl(), r.read().decode("utf-8", "replace")
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
            time.sleep(3 * (attempt + 1))


def text_of(fragment):
    fragment = re.sub(r"<br\s*/?>", "\n", fragment)
    fragment = re.sub(
        r'<a [^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>',
        lambda m: m[2] if m[1] in m[2] else f"{m[2]} ({m[1]})", fragment, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def parse(page):
    posts = []
    for block in page.split('<div class="tgme_widget_message_wrap')[1:]:
        pid = re.search(r'data-post="([^"]+)"', block)
        when = re.search(r'tgme_widget_message_date".*?<time datetime="([^"]+)"', block, re.S)
        if not pid or not when:
            continue  # service message
        body = re.search(r'tgme_widget_message_text js-message_text"[^>]*>(.*?)</div>\s*(?:<div|<a|</div)', block, re.S)
        views = re.search(r'tgme_widget_message_views">([^<]+)', block)
        fwd = re.search(r'forwarded_from_name"[^>]*href="([^"]+)"', block)
        posts.append({
            "id": int(pid[1].rsplit("/", 1)[1]), "url": f"https://t.me/{pid[1]}",
            "date": when[1], "text": text_of(body[1]) if body else "",
            "views": views[1] if views else None, "forwarded_from": fwd[1] if fwd else None})
    return posts


def channel(name, since):
    found, before = {}, None
    for _ in range(MAX_PAGES):
        url = f"https://t.me/s/{name}" + (f"?before={before}" if before else "")
        final, page = get(url)
        if "/s/" not in final:
            raise RuntimeError("no public preview")
        posts = parse(page)
        if not posts:
            if before is None:
                raise RuntimeError("page has no posts")
            break
        for p in posts:
            if datetime.fromisoformat(p["date"]) >= since:
                found[p["id"]] = {"channel": name, **p}
        oldest = min(posts, key=lambda p: p["id"])
        if datetime.fromisoformat(oldest["date"]) < since or oldest["id"] <= 1:
            break
        before = oldest["id"]
    else:
        raise RuntimeError(f"more than {MAX_PAGES} pages in the window")
    return [found[k] for k in sorted(found)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("channels")
    ap.add_argument("out")
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--state")
    a = ap.parse_args()
    with open(a.channels, encoding="utf-8") as f:
        names = [n for n in (l.split("#")[0].strip().lstrip("@") for l in f) if n]
    now = datetime.now(timezone.utc)
    if a.state and os.path.exists(a.state):
        with open(a.state, encoding="utf-8") as f:
            last = datetime.fromisoformat(json.load(f)["until"])
        a.hours = min(72, max(24, (now - last).total_seconds() / 3600 + 1))
    since = now - timedelta(hours=a.hours)

    def one(name):
        try:
            return name, channel(name, since), None
        except Exception as e:
            return name, [], f"{type(e).__name__}: {e}"

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(one, names))
    failed = {n: e for n, _, e in results if e}
    posts = [p for _, ps, _ in results for p in ps]
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"since": since.isoformat(), "until": now.isoformat(), "failed": failed,
                   "posts": posts}, f, ensure_ascii=False, indent=1)
    print(f"window: {a.hours:.1f}h, channels: {len(names)}, failed: {len(failed)}, posts: {len(posts)}")
    for n, e in failed.items():
        print(f"  {n}: {e}")
    sys.exit(2 if failed else 0)


if __name__ == "__main__":
    main()
