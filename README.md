# VarsityStart post scheduler

Posts to the VarsityStart Facebook Page and Instagram on schedule, using GitHub Actions (free) + the Meta Graph API. Once it's set up, Claude isn't involved and nothing costs money.

## How you use it day to day

1. Drop the image (JPEG, ideally 1080×1350 or 1080×1080) into `images/`.
2. Add a row to `posts.csv`:

| column | example | notes |
|---|---|---|
| id | `wits-res-q` | any label |
| publish_at | `2026-12-20 18:00` | **South African time** |
| platforms | `fb;ig` | `fb`, `ig`, or both |
| image | `images/wits-res-q.jpg` | or a full https URL; blank = text-only FB post |
| caption | `"Line 1\n\nLine 2 #VarsityStart"` | wrap in quotes; real line breaks are fine |
| link | `https://varsitystart.co.za` | FB text posts only (optional) |
| status | `pending` | the bot fills in `posted` / `partial` / `error` / `skipped-late` |
| result | *(leave blank)* | the bot writes post IDs or the error message |

3. Commit and push (or edit `posts.csv` directly on github.com).

A small Cloudflare Worker (`trigger-worker/`) starts the workflow every 10 min, so a post set for 18:00 goes out by about 18:12. GitHub's own schedule (also every 10 min) is only a backup: GitHub delays scheduled runs at busy times and sometimes drops them, and on 15 Dec 2026 it ran the workflow only once in more than a day, so the 18:30 post never went out.
- **Retry a failed post:** set `status` to `retry`. Any platform that already worked is skipped, so you won't get double posts.
- **Test without posting:** go to Actions → *Publish scheduled posts* → *Run workflow* → tick *Dry run*.
- Posts more than 12 h overdue are marked `skipped-late` rather than posted (set `MAX_LATE_HOURS` to change this).

## One-time setup (~20 min)

### 1. GitHub repo
Create a repo (e.g. `varsitystart-social`) and push these files to it.
**Images:** Instagram has to download each image from a public URL. Pick one:
- **Public repo** (simplest). Images load from raw.githubusercontent.com. Downside: anyone can see upcoming posts.
- **Private repo + images on the site.** Put the images somewhere public on varsitystart.co.za (e.g. `/social/`). Then add a repository *variable* `IMAGE_BASE_URL` = `https://varsitystart.co.za/social/`. The `image` column then only needs the filename.

### 2. Meta app
1. Go to developers.facebook.com → *My Apps* → *Create app* → choose the use case for **managing a Page / Instagram content** (Facebook Login for Business). Link it to the VarsityStart business portfolio.
2. Add these permissions: `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `instagram_basic`, `instagram_content_publish`, `business_management`.
3. You're an admin of the app, so these work on your own Page without App Review.
4. **Switch the app to Live** (needs a privacy policy URL, which can be varsitystart.co.za's). Apps left in Development mode can make Page posts that only app admins can see.

### 3. Get the token + IDs
1. Open the **Graph API Explorer** (developers.facebook.com/tools/explorer). Select your app, add the permissions above, and click *Generate Access Token*. Tick the VarsityStart Page **and** Instagram account when asked.
2. On your own computer, run:
   ```
   python get_ids.py <APP_ID> <APP_SECRET> <TOKEN_FROM_EXPLORER>
   ```
   It prints `FB_PAGE_ID`, `IG_USER_ID` and `META_PAGE_TOKEN`. A Page token made this way doesn't expire. It stops working if you change your Facebook password or remove the app.
3. In GitHub, go to repo → *Settings* → *Secrets and variables* → *Actions* → *New repository secret*. Add all three.

### 4. Reliable trigger (Cloudflare Worker)
GitHub's schedule alone is not dependable, so a free Cloudflare Worker presses *Run workflow* every 10 minutes.
1. GitHub → Settings → Developer settings → Fine-grained tokens → *Generate new token*. Repository access: only `Bash328/scheduler`. Permissions: **Actions: Read and write**. Pick the longest expiry you're comfortable with and note the date.
2. On your computer, in `trigger-worker/`:
   ```
   npx wrangler secret put GH_TOKEN
   npx wrangler deploy
   ```
   (paste the token when asked). In the Actions tab you'll see `workflow_dispatch` runs every 10 minutes.
3. When the token expires, make a new one and run `npx wrangler secret put GH_TOKEN` again.

### 5. Test
Put a test row ~5 min in the future, push, then click *Run workflow* (or wait for the next run). Check the Actions log and the `result` column.

## Limits to know
- Instagram: single-image feed posts only in this version. JPEG only. Max 100 posts per 24 h per account.
- Scheduled workflows on GitHub get disabled after 60 days with no repo activity. The bot's own commits after each post count as activity, so this only matters if you stop scheduling posts for two months.
- Private repo: Actions minutes are capped at 2,000/month on the free plan, and runs every 10 min would use them up. This repo is public, where Actions minutes are free. If you make it private, change the Worker cron to `*/30 * * * *` and remove the GitHub cron.
