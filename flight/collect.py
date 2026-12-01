"""Poll adsb.lol for the tracked flights and write flight-data/data.json.
Runs inside GitHub Actions; pushes each update to the `flight-data` branch."""
import json, math, os, subprocess, time, urllib.request

CALLSIGNS = {"LJ513": ["JNA513", "ABL513"], "TW205": ["TWB205"]}
FUK = (33.5859, 130.4511)
URL = "https://api.adsb.lol/v2/point/35.0/128.6/250"   # Korea ~ Fukuoka 한 번에
OUT = "data/data.json"
MAX_SECONDS = 4.5 * 3600
INTERVAL = 30

def km(a, b, c, d):
    r = math.pi / 180
    h = math.sin((c - a) * r / 2) ** 2 + math.cos(a * r) * math.cos(c * r) * math.sin((d - b) * r / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))

def git(*args):
    subprocess.run(["git", "-C", "data", *args], check=False)

state = {k: {"last": None, "trail": []} for k in CALLSIGNS}
landed = {k: 0 for k in CALLSIGNS}
start = time.time()
while time.time() - start < MAX_SECONDS:
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "trip-flight-tracker"})
        d = json.load(urllib.request.urlopen(req, timeout=20))
        now = d.get("now", time.time() * 1000)
        for key, css in CALLSIGNS.items():
            hits = [a for a in d.get("ac", []) if (a.get("flight") or "").strip() in css and a.get("lat") is not None]
            if not hits:
                continue
            a = min(hits, key=lambda x: x.get("seen_pos", 999))
            t = now - 1000 * a.get("seen_pos", a.get("seen", 0))
            s = state[key]
            s["last"] = {"lat": a["lat"], "lon": a["lon"], "alt": a.get("alt_baro"), "gs": a.get("gs"),
                         "trk": a.get("track", a.get("true_heading")), "vr": a.get("baro_rate", a.get("geom_rate")),
                         "reg": a.get("r"), "type": a.get("t"), "cs": (a.get("flight") or "").strip(), "t": t}
            if not s["trail"] or s["trail"][-1] != [a["lat"], a["lon"]]:
                s["trail"].append([a["lat"], a["lon"]])
                s["trail"] = s["trail"][-600:]
            if a.get("alt_baro") == "ground" and km(a["lat"], a["lon"], *FUK) < 6:
                landed[key] += 1
        with open(OUT, "w") as f:
            json.dump({"updated": now, "flights": state}, f)
        git("add", "data.json")
        git("commit", "-q", "--amend", "-m", "flight data")
        git("push", "-q", "-f", "origin", "flight-data")
        print(time.strftime("%H:%M:%S"), {k: (v["last"] or {}).get("alt") for k, v in state.items()}, flush=True)
    except Exception as e:  # keep going on transient errors
        print("error", e, flush=True)
    if all(n >= 3 for n in landed.values()):
        print("both landed, stopping")
        break
    time.sleep(INTERVAL)
