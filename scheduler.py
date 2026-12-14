#!/usr/bin/env python3
"""
VarsityStart social scheduler — publishes due posts from posts.csv to the
Facebook Page and Instagram account via the Meta Graph API.

Runs on GitHub Actions on a cron (see .github/workflows/post.yml).
No AI, no paid service: standard library only.

Env vars (set as GitHub Actions secrets/variables):
  META_PAGE_TOKEN   long-lived Page access token            (secret, required)
  FB_PAGE_ID        Facebook Page ID                         (secret, required)
  IG_USER_ID        Instagram professional account ID        (secret, required for IG)
  GRAPH_VERSION     e.g. v26.0 (default)
  IMAGE_BASE_URL    optional public base URL for images, e.g. https://varsitystart.co.za/social/
                    If unset, images in this repo are served via raw.githubusercontent.com
                    (repo must then be PUBLIC so Instagram can fetch them).
  MAX_LATE_HOURS    posts more than this many hours overdue are skipped (default 12)
  DRY_RUN           "1" to print what would be posted without posting
"""
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

CSV_PATH = os.environ.get("POSTS_CSV", "posts.csv")
TZ = ZoneInfo("Africa/Johannesburg")
GRAPH = f"https://graph.facebook.com/{os.environ.get('GRAPH_VERSION', 'v26.0')}"
TOKEN = os.environ.get("META_PAGE_TOKEN", "")
PAGE_ID = os.environ.get("FB_PAGE_ID", "")
IG_ID = os.environ.get("IG_USER_ID", "")
MAX_LATE = timedelta(hours=float(os.environ.get("MAX_LATE_HOURS", "12")))
DRY_RUN = os.environ.get("DRY_RUN") == "1"

FIELDS = ["id", "publish_at", "platforms", "image", "caption", "link", "status", "result"]


class GraphError(Exception):
    pass


def graph(method, path, params):
    params = dict(params, access_token=TOKEN)
    data = urllib.parse.urlencode(params).encode()
    url = f"{GRAPH}/{path}"
    if method == "GET":
        req = urllib.request.Request(f"{url}?{data.decode()}")
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        try:
            msg = json.loads(body)["error"]["message"]
        except Exception:
            msg = body[:300]
        raise GraphError(f"HTTP {e.code}: {msg}") from None


def image_url(image):
    image = image.strip()
    if not image or image.startswith(("http://", "https://")):
        return image
    base = os.environ.get("IMAGE_BASE_URL", "").strip()
    if base:
        return base.rstrip("/") + "/" + urllib.parse.quote(os.path.basename(image))
    repo = os.environ.get("GITHUB_REPOSITORY")
    ref = os.environ.get("GITHUB_REF_NAME", "main")
    if not repo:
        raise GraphError("relative image path but neither IMAGE_BASE_URL nor GITHUB_REPOSITORY is set")
    return f"https://raw.githubusercontent.com/{repo}/{ref}/{urllib.parse.quote(image)}"


def post_facebook(row):
    img = image_url(row["image"])
    caption = row["caption"]
    if img:
        res = graph("POST", f"{PAGE_ID}/photos", {"url": img, "caption": caption})
        return res.get("post_id") or res["id"]
    params = {"message": caption}
    if row.get("link"):
        params["link"] = row["link"]
    return graph("POST", f"{PAGE_ID}/feed", params)["id"]


def post_instagram(row):
    if not IG_ID:
        raise GraphError("IG_USER_ID not set")
    img = image_url(row["image"])
    if not img:
        raise GraphError("Instagram needs an image (JPEG)")
    container = graph("POST", f"{IG_ID}/media", {"image_url": img, "caption": row["caption"]})["id"]
    # Wait for Instagram to finish fetching/processing the image
    for _ in range(20):
        status = graph("GET", container, {"fields": "status_code"}).get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise GraphError(f"container {container} status {status}")
        time.sleep(3)
    else:
        raise GraphError(f"container {container} not ready after 60s")
    return graph("POST", f"{IG_ID}/media_publish", {"creation_id": container})["id"]


PUBLISHERS = {"fb": post_facebook, "ig": post_instagram}


def parse_time(s):
    s = s.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y/%m/%d %H:%M"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=TZ)
        except ValueError:
            pass
    raise ValueError(f"bad publish_at '{s}' (use YYYY-MM-DD HH:MM, SA time)")


def parse_results(s):
    """'fb:123 ig:456 ig-err:...' -> {'fb': '123', 'ig': '456'} (only successes)."""
    done = {}
    for part in (s or "").split(" | "):
        k, _, v = part.partition(":")
        if k in PUBLISHERS and v:
            done[k] = v
    return done


def main():
    if not DRY_RUN and not (TOKEN and PAGE_ID):
        sys.exit("META_PAGE_TOKEN and FB_PAGE_ID must be set")

    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in FIELDS:
            r[k] = (r.get(k) or "").strip() if k != "caption" else (r.get(k) or "")

    now = datetime.now(timezone.utc)
    changed = False

    for row in rows:
        if row["status"].lower() not in ("", "pending", "retry"):
            continue
        label = row["id"] or row["publish_at"]
        try:
            when = parse_time(row["publish_at"])
        except ValueError as e:
            row["status"], row["result"], changed = "error", str(e), True
            continue
        if when > now:
            continue
        if now - when > MAX_LATE:
            row["status"], changed = "skipped-late", True
            print(f"[{label}] skipped: more than {MAX_LATE} overdue")
            continue

        platforms = [p.strip().lower() for p in row["platforms"].replace(",", ";").split(";") if p.strip()]
        done = parse_results(row["result"])
        errors = {}
        for p in platforms:
            if p in done:
                continue
            if p not in PUBLISHERS:
                errors[p] = "unknown platform (use fb / ig)"
                continue
            if DRY_RUN:
                print(f"[{label}] DRY RUN would post to {p}: image={image_url(row['image']) or '-'} caption={row['caption'][:60]!r}")
                continue
            try:
                done[p] = PUBLISHERS[p](row)
                print(f"[{label}] posted to {p}: {done[p]}")
            except Exception as e:  # keep going with the other platform
                errors[p] = str(e).replace("|", "/")
                print(f"[{label}] FAILED on {p}: {e}", file=sys.stderr)

        if DRY_RUN:
            continue
        parts = [f"{k}:{v}" for k, v in done.items()] + [f"{k}-err:{v}" for k, v in errors.items()]
        row["result"] = " | ".join(parts)
        row["status"] = "error" if errors else "posted"
        row["status"] = "partial" if errors and done else row["status"]
        changed = True

    if changed:
        with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    failed = [r for r in rows if r["status"] in ("error", "partial") and r["result"]]
    if failed and not DRY_RUN:
        print(f"{len(failed)} post(s) have errors — see posts.csv 'result' column.")


if __name__ == "__main__":
    main()
