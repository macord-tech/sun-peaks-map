# Sun Peaks trail status map

An interactive trail map showing which runs are groomed, open or closed, plus the snow report.
GitHub refreshes the data and hosts the page.

Open the map: https://macord-tech.github.io/sun-peaks-map/

## Schedule

5:50 am and 11:50 am Pacific, November to April. GitHub can start scheduled runs late or
occasionally skip one. To change the times, edit the two `cron` lines in
`.github/workflows/refresh.yml`. They are in UTC, which is Pacific plus 7 hours all year.

GitHub can switch off schedules after 60 days without repo activity, which may happen over the summer.
Check the Actions tab each November and re-enable the workflow if asked.

## When a refresh fails

The old data stays, the run shows red in the Actions tab, and the map turns its "Updated" line amber
once the data is over 20 hours old. Open the failed run to see why:

- **"Trails the map does not know"** or **"Trails missing"**: the resort added, removed or renamed a run.
  Update the name in both `index.html` (`DATA`) and `status.json`. A new run also needs its map position.
- **Timeout or "not found"**: the site was down, blocked the visit, or changed its layout.

## Files

- `index.html`: the map
- `map.jpg`: the resort's trail map image (their artwork)
- `icon*`, `manifest.webmanifest`: the app icon and home screen settings
- `status.json`: trail status and weather, the only file a refresh changes
- `scripts/refresh.py`: reads the resort's website
- `.github/workflows/refresh.yml`: the schedule and publishing

## Preview on your computer

`python3 -m http.server`, then open http://localhost:8000.
Opening `index.html` directly will not load the data.
