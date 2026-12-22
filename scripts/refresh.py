"""Refresh site/status.json from the Sun Peaks Resort website.

Nothing is written unless every check passes, so a failed run leaves the old
data in place and the map shows its own "Out of date" warning.
"""
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("SUNPEAKS_BASE", "https://www.sunpeaksresort.com/ski-ride/weather-conditions-cams")
TRAILS_URL = BASE + "/lifts-trail-status"
WEATHER_URL = BASE + "/weather-snow-report"
STATUS = Path(os.environ.get("STATUS_FILE", Path(__file__).parents[1] / "site" / "status.json"))
PACIFIC = timezone(timedelta(hours=-7))  # BC stays on UTC-7 all year since 2026
DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"


class CheckFailed(Exception):
    pass


# ---------- trails ----------

# Rows visible after the "Alpine Trail Status" heading. Icon-font glyphs are stripped.
READ_ROWS = """() => {
  const clean = t => t.replace(/[\\uE000-\\uF8FF]/g, '').replace(/\\u2019/g, "'").replace(/\\s+/g, ' ').trim();
  const head = [...document.querySelectorAll('h2')].find(h => clean(h.textContent) === 'Alpine Trail Status');
  if (!head) return null;
  return [...document.querySelectorAll('article')]
    .filter(a => !a.querySelector('article') && a.getClientRects().length &&
      (head.compareDocumentPosition(a) & Node.DOCUMENT_POSITION_FOLLOWING))
    .map(a => {
      const w = document.createTreeWalker(a, NodeFilter.SHOW_TEXT), out = [];
      while (w.nextNode()) { const t = clean(w.currentNode.data); if (t) out.push(t); }
      return out;
    });
}"""


def read_names(page, known):
    rows = page.evaluate(READ_ROWS)
    if rows is None:
        raise CheckFailed("The 'Alpine Trail Status' section was not found")
    names, unknown = [], []
    for texts in rows:
        hit = next((t for t in texts if t in known), None)
        if hit:
            names.append(hit)
        elif texts:
            unknown.append(" / ".join(texts))
    if unknown:
        raise CheckFailed(f"Trails the map does not know: {unknown}")
    return names


def read_trails(page, known):
    page.goto(TRAILS_URL, wait_until="domcontentloaded", timeout=60_000)
    menu = page.locator('select:has(option:text-is("Groomed"))').first
    menu.wait_for(timeout=30_000)
    page.wait_for_timeout(3_000)  # let the page's own scripts attach
    everything = read_names(page, known)
    result = {}
    for label in ("Groomed", "Open", "Closed"):
        menu.select_option(label=label)
        page.wait_for_timeout(2_500)
        result[label.lower()] = read_names(page, known)
    check_trails(result, everything, known)
    return result


def check_trails(result, everything, known):
    combined = [n for names in result.values() for n in names]
    if len(combined) != len(set(combined)):
        raise CheckFailed("A trail appears under two statuses; the filter may not have worked")
    if set(everything) != known:
        raise CheckFailed(f"Trails missing from the resort's list: {sorted(known - set(everything))}")
    if set(combined) != known:
        raise CheckFailed(f"Trails with no status: {sorted(known - set(combined))}")


# ---------- weather ----------

READ_TEXT = """() => {
  const clean = t => t.replace(/[\\uE000-\\uF8FF]/g, ' ').replace(/\\u2212/g, '-').replace(/\\u2019/g, "'").replace(/\\s+/g, ' ').trim();
  const text = root => {
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), out = [];
    while (w.nextNode()) {
      const p = w.currentNode.parentElement, t = clean(w.currentNode.data);
      if (t && p.getClientRects().length && !p.closest('script,style')) out.push(t);
    }
    return out.join(' ');
  };
  const main = document.querySelector('main') || document.body;
  const days = [...main.querySelectorAll('h4')]
    .filter(h => /^(mon|tues|wednes|thurs|fri|satur|sun)day( night)?$/i.test(clean(h.textContent)))
    .map(h => [clean(h.textContent).toLowerCase(), text(h.parentElement)]);
  return { main: text(main), days };
}"""


def find(pattern, text, what):
    m = re.search(pattern, text, re.I | re.S)
    if not m:
        raise CheckFailed(f"Could not read {what} in: {text[:700]!r}")
    return m


def number(s):
    v = float(s)
    return int(v) if v == int(v) else v


def section(text, start, end):
    return find(re.escape(start) + r"(.*?)" + re.escape(end), text, f"the '{start}' section").group(1)


def describe(text):
    """Turn the resort's forecast sentence into a short label and an icon."""
    t = text.lower()
    has = lambda *words: any(w in t for w in words)
    if has("clear"):
        sky, icon = "Clear", "☀"
    elif has("sun") and has("cloud"):
        sky, icon = "Sun and cloud", "⛅"
    elif has("sun"):
        sky, icon = "Sunny", "☀"
    elif has("variable", "partly"):
        sky, icon = "Mixed skies", "⛅"
    elif has("cloud", "overcast"):
        sky, icon = "Cloudy", "☁"
    else:
        sky, icon = "", "☁"
    wet = ""
    if has("rain", "showers"):
        wet, icon = ("rain or snow" if has("snow", "flurr") else "rain"), "🌧"
    elif has("snow"):
        wet, icon = ("light snow" if has("light snow") else "heavy snow" if has("heavy snow") else "snow"), "🌨"
    elif has("flurr"):
        wet = "flurries"
        icon = icon if has("chance") else "🌨"
    if wet and has("chance"):
        wet = "chance of " + wet
    label = ", ".join(x for x in (sky, wet) if x) or "See full forecast"
    return label[0].upper() + label[1:], icon


def parse_weather(raw):
    text = raw["main"]
    today = section(text, "Today's Weather", "Snow Conditions")
    snow = section(text, "Snow Conditions", "Snow Base")
    base = section(text, "Snow Base", "Wind Speeds")
    wind = section(text, "Wind Speeds", "5-Day Forecast")
    num = r"(-?\d+(?:\.\d+)?)"

    temps = []
    for name in ("Top of the World", "Mid-mountain", "Top of Morrisey", "Valley"):
        m = find(re.escape(name) + r" Elevation: ?([\d,]+) ?m " + num + r" ?° ?C", today, f"temperature at {name}")
        temps.append([name, f"{m[1]} m", number(m[2])])

    winds = []
    for name in ("Top of the World", "Sunburst Express, Tower 18", "Morrisey Express, Tower 10"):
        m = find(re.escape(name) + r" Elevation: ?([\d,]+) ?m Direction ?([NSEW]{1,3})?.{0,20}?Average " + num + r" ?kph",
                 wind, f"wind at {name}")
        winds.append([name, f"{m[1]} m", m[2] or "–", number(m[3])])

    snowfall = []
    for label, pattern in (("New*", r"New Snow ?\*"), ("24 hr", r"24 Hr"), ("48 hr", r"48 Hr"), ("7 days", r"7 Days")):
        snowfall.append([label, number(find(pattern + " " + num + r" ?cm", snow, f"{label} snow")[1])])
    bases = [[label, number(find(label + " " + num + r" ?cm", base, f"{label} base")[1])]
             for label in ("Mid Mountain", "Alpine")]
    bases[0][0] = "Mid mountain"

    days = []
    for name, body in raw["days"]:
        low = re.search(r"Low ?" + num, body, re.I)
        high = re.search(r"High ?" + num, body, re.I)
        if low and high:
            days.append([name, describe(re.split(r"\bLow\b", body, flags=re.I)[0])[0], number(low[1]), number(high[1])])
    if not days:
        raise CheckFailed("Could not read the daily forecast")

    summary, icon = describe(today.split("Top of the World")[0])
    m = find(r"Updated (\w{3})\w* (\d+)(?:st|nd|rd|th)? at (\d+:\d+) ?([ap]m)", snow, "snow update time")
    for label, _, value in temps:
        if not -50 <= value <= 40:
            raise CheckFailed(f"Temperature at {label} looks wrong: {value}")
    return f"{m[1]} {m[2]}, {m[3]} {m[4].lower()}", {
        "icon": icon, "summary": summary, "temps": temps, "snow": snowfall, "base": bases,
        "wind": winds, "periods": [], "days": days, "synopsis": "", "outlook": "", "note": "",
    }


def read_weather(page):
    page.goto(WEATHER_URL, wait_until="domcontentloaded", timeout=60_000)
    page.get_by_role("heading", name="Snow Conditions").wait_for(timeout=30_000)
    page.wait_for_timeout(3_000)
    return parse_weather(page.evaluate(READ_TEXT))


# ---------- run ----------

def main():
    old = json.loads(STATUS.read_text(encoding="utf-8"))
    known = {n for k in ("groomed", "open", "closed") for n in old[k]}
    pause = int(os.environ.get("RETRY_SECONDS", "45"))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for attempt in range(1, 4):
            page = browser.new_page(viewport={"width": 1280, "height": 900}, locale="en-CA")
            try:
                trails = read_trails(page, known)
                snow_updated, wx = read_weather(page)
                break
            except Exception as e:  # any failure means "do not publish"
                print(f"Attempt {attempt} failed: {e}", file=sys.stderr)
                if attempt == 3:
                    print("Giving up. status.json was not changed.", file=sys.stderr)
                    return 1
                time.sleep(pause)
            finally:
                page.close()
        browser.close()

    new = {"updated": datetime.now(PACIFIC).isoformat(timespec="minutes"), "snowUpdated": snow_updated, **trails, "wx": wx}
    STATUS.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print({k: len(v) for k, v in trails.items()}, "| 24 hr snow:", wx["snow"][1][1], "cm | snow report:", snow_updated)
    for k in ("groomed", "open"):
        print(f"Newly {k}:", ", ".join(sorted(set(trails[k]) - set(old[k]))) or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
