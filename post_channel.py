#!/usr/bin/env python3
"""Publish posts/<today>.html to the Telegram channel, at most once per date.

"Already published" is read from the channel's public page, so a post made from
anywhere else (e.g. the Mac) also counts. BOT_TOKEN comes from the environment
and is never printed.

--check: only verify that the token works and the bot may post.
"""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

CHANNEL = "evolution_in_progress"
LIMIT = 4096


def api(method, **params):
    url = f"https://api.telegram.org/bot{os.environ['BOT_TOKEN'].strip()}/{method}"
    try:
        with urllib.request.urlopen(url, urllib.parse.urlencode(params).encode(), timeout=30) as r:
            return json.load(r)["result"]
    except urllib.error.HTTPError as e:
        sys.exit(f"SEND_FAILED {method}: {json.load(e).get('description')}")
    except urllib.error.URLError as e:
        sys.exit(f"SEND_FAILED {method}: {e.reason}")


def main():
    if "--check" in sys.argv:
        me = api("getMe")
        member = api("getChatMember", chat_id=f"@{CHANNEL}", user_id=me["id"])
        print(f"@{me['username']}: {member['status']}, can_post={member.get('can_post_messages')}")
        sys.exit(0 if member.get("can_post_messages") else 1)

    today = datetime.now(ZoneInfo("Europe/London"))
    path = f"posts/{today:%Y-%m-%d}.html"
    if not os.path.exists(path):
        sys.exit(f"nothing to publish: no {path}")
    with open(path, encoding="utf-8") as f:
        text = f.read().strip()
    header = f"AI-дайджест — {today:%d.%m.%Y}"
    if header not in text:
        sys.exit(f"SEND_FAILED: {path} has no header '{header}'")
    if len(re.sub(r"<[^>]+>", "", text)) > LIMIT:
        sys.exit("SEND_FAILED: post is longer than the Telegram limit")

    req = urllib.request.Request(f"https://t.me/s/{CHANNEL}", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        page = r.read().decode("utf-8", "replace")
    if "data-post=" not in page:
        sys.exit("SEND_FAILED: cannot read the channel page to rule out a duplicate")
    if header in re.sub(r"<[^>]+>", "", page):
        print(f"already published: {header}")
        return

    msg = api("sendMessage", chat_id=f"@{CHANNEL}", text=text, parse_mode="HTML",
              disable_web_page_preview="true")
    print(f"published: https://t.me/{CHANNEL}/{msg['message_id']}")


if __name__ == "__main__":
    main()
