#!/usr/bin/env python3
"""
One-time helper: run on YOUR computer (never paste the output anywhere public).

Turns a short-lived user token from the Graph API Explorer into a
non-expiring Page token, and prints your Page ID and Instagram account ID.

Usage:
  python get_ids.py <APP_ID> <APP_SECRET> <SHORT_LIVED_USER_TOKEN>
"""
import json
import sys
import urllib.parse
import urllib.request

GRAPH = "https://graph.facebook.com/v26.0"


def get(path, **params):
    url = f"{GRAPH}/{path}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read())


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    app_id, app_secret, short_token = sys.argv[1:]

    long_user = get("oauth/access_token", grant_type="fb_exchange_token",
                    client_id=app_id, client_secret=app_secret,
                    fb_exchange_token=short_token)["access_token"]

    pages = get("me/accounts", access_token=long_user,
                fields="id,name,access_token,instagram_business_account{id,username}")["data"]
    if not pages:
        sys.exit("No Pages found — make sure you ticked the VarsityStart Page when granting access.")

    for p in pages:
        ig = p.get("instagram_business_account") or {}
        print("=" * 60)
        print(f"Page:            {p['name']}")
        print(f"FB_PAGE_ID       {p['id']}")
        print(f"IG_USER_ID       {ig.get('id', '(no Instagram linked)')}  {('@' + ig['username']) if ig.get('username') else ''}")
        print(f"META_PAGE_TOKEN  {p['access_token']}")
    print("=" * 60)
    print("Copy these three values into GitHub > Settings > Secrets and variables > Actions.")


if __name__ == "__main__":
    main()
