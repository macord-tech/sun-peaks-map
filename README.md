# Sun Peaks trail status map

An interactive trail map showing which runs are groomed, open or closed, plus the snow report.
GitHub refreshes the data and hosts the page.

## Setup (about 5 minutes, easiest on a computer)

1. Create a new GitHub repo with a `main` branch.
2. In the repo, open **Settings > Pages** and set **Source** to **GitHub Actions**.
3. Unzip this project. In the repo choose **Add file > Upload files**, drag in everything
   *inside* the `sun-peaks-map` folder, and commit to `main`.
   - The `.github` folder is hidden on some computers. On a Mac press Cmd+Shift+. in Finder to see it.
   - If it does not upload, use **Add file > Create new file**, name it
     `.github/workflows/refresh.yml`, and paste in the contents of that file.
4. Open the **Actions** tab, choose **Refresh and publish map**, then **Run workflow**.
   This is the real test: it shows whether the resort's site accepts visits from GitHub.
5. When it turns green, the page link is in that run and under **Settings > Pages**.

If the first run failed because Pages was not switched on yet, do step 2 and run it again.

## Schedule

7:20 am and 11:50 am Pacific, November to April. GitHub can start scheduled runs late or
occasionally skip one. To change the times, edit the two `cron` lines in
`.github/workflows/refresh.yml`. They are in UTC, which is Pacific plus 7 hours all year.

GitHub can switch off schedules after 60 days without repo activity, which may happen over the summer.
Check the Actions tab each November and re-enable the workflow if asked.

## When a refresh fails

The old data stays, the run shows red in the Actions tab, and the map turns its "Updated" line amber
once the data is over 20 hours old. Open the failed run to see why:

- **"Trails the map does not know"** or **"Trails missing"**: the resort added, removed or renamed a run.
  Update the name in both `site/index.html` (`DATA`) and `site/status.json`. A new run also needs its map position.
- **Timeout or "not found"**: the site was down, blocked the visit, or changed its layout.

## Files

- `site/index.html`: the map
- `site/map.jpg`: the resort's trail map image (their artwork)
- `site/icon*`, `site/manifest.webmanifest`: the app icon and home screen settings
- `site/status.json`: trail status and weather, the only file a refresh changes
- `scripts/refresh.py`: reads the resort's website
- `.github/workflows/refresh.yml`: the schedule and publishing

## Preview on your computer

`python3 -m http.server --directory site`, then open http://localhost:8000.
Opening `index.html` directly will not load the data.
