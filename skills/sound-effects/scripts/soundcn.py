#!/usr/bin/env python3
"""soundcn (https://www.soundcn.xyz): 700+ CC0 UI sounds, mostly from Kenney.

Search the catalogue and fetch sounds into the user's project, as an extra
manifest that sound_pass.py reads with --extra-manifest.

  soundcn.py search chime success --limit 15
  soundcn.py fetch chime-bright:ding coin-pickup:pop --out out/
  soundcn.py fetch chime-bright:ding --out out/ --kit      # also make it that category's default

Only CC0 sounds are fetched. soundcn also lists 110 World of Warcraft sounds
owned by Blizzard (all rights reserved). The website's registry
(soundcn.xyz/r/registry.json) wrongly labels them "CC0, Kenney" (checked
6 Dec 2026); only the GitHub registry marks them as Blizzard's. So licences
are read from the GitHub registry, the "warcraft" category is always
excluded, and search hides and fetch refuses anything else that isn't CC0. Sounds are decoded from the registry's base64 data URIs into
<out>/sound-effects-cache/soundcn/ and never stored in this skill folder.
Standard library only.
"""
import argparse, base64, json, os, re, subprocess, sys, urllib.request

# Licences come from the GitHub registry: the website copy mislabels the Blizzard sounds as CC0.
REGISTRY = "https://raw.githubusercontent.com/kapishdima/soundcn/main/registry.json"
ITEM = "https://www.soundcn.xyz/r/{}.json"
HOME = "https://www.soundcn.xyz/"
UA = {"User-Agent": "sound-effects-skill"}


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


def is_cc0(item):
    lic = ((item.get("meta") or {}).get("license") or "").strip()
    who = (item.get("author") or "") + lic
    return (lic.upper().startswith("CC0") and "warcraft" not in (item.get("categories") or [])
            and "blizzard" not in who.lower())


def sounds(cache):
    """The registry's sound items, cached in <out>/sound-effects-cache/soundcn/registry.json."""
    path = os.path.join(cache, "registry.json")
    if os.path.exists(path):
        reg = json.load(open(path))
    else:
        reg = get_json(REGISTRY)
        os.makedirs(cache, exist_ok=True)
        json.dump(reg, open(path, "w"))
    return [i for i in reg.get("items", []) if i.get("type") == "registry:block" and (i.get("meta") or {}).get("format")]


def search(a):
    words = [w.lower() for w in a.words]
    found = []
    for i in sounds(a.cache):
        if not is_cc0(i):
            continue
        m = i.get("meta") or {}
        hay = {
            "name": i["name"].lower(),
            "cats": " ".join(i.get("categories") or []).lower(),
            "tags": " ".join((m.get("tags") or []) + (m.get("keywords") or [])).lower(),
            "desc": (i.get("description") or "").lower(),
        }
        score = sum(3 * (w in hay["name"]) + 2 * (w in hay["cats"]) + 2 * (w in hay["tags"]) + (w in hay["desc"]) for w in words)
        if score:
            found.append((score, i))
    found.sort(key=lambda x: (-x[0], x[1]["name"]))
    for score, i in found[: a.limit]:
        m = i.get("meta") or {}
        print(f"{i['name']:<28} {m.get('duration', 0):>6.2f}s  {','.join(i.get('categories') or []):<18} {i.get('author', '').split(' <')[0]:<10} {(i.get('description') or '')[:90]}")
    if not found:
        print("No CC0 matches. Try other words, or browse", HOME)


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True)
    try:
        return round(float(r.stdout.strip()), 3)
    except ValueError:
        return None


def fetch(a):
    os.makedirs(a.cache, exist_ok=True)
    man_path = os.path.join(a.cache, "manifest.json")
    man = json.load(open(man_path)) if os.path.exists(man_path) else {
        "source": "soundcn (" + HOME + ")",
        "paths": "file paths are relative to this manifest",
        "bundled": [], "default_kit": []}
    for spec in a.sounds:
        if ":" not in spec:
            sys.exit(f"'{spec}': give name:category, e.g. chime-bright:ding (categories: see category_map in sfx/manifest.json)")
        name, cat = spec.split(":", 1)
        listed = next((i for i in sounds(a.cache) if i["name"] == name), None)
        if not listed:
            sys.exit(f"'{name}' is not in soundcn's GitHub registry; search for it first.")
        if not is_cc0(listed):
            sys.exit(f"'{name}' is not CC0 ({(listed.get('meta') or {}).get('license')}, {listed.get('categories')}); refusing to fetch it.")
        item = get_json(ITEM.format(name))
        ts = next((f["content"] for f in item["files"] if "/sounds/" in f["path"]), "")
        m = re.search(r'data:audio/([\w.+-]+);base64,([A-Za-z0-9+/=]+)', ts)
        if not m:
            sys.exit(f"'{name}': no audio data URI in the registry item")
        ext = {"mpeg": "mp3", "x-wav": "wav", "wave": "wav"}.get(m.group(1), m.group(1))
        rel = f"{name}.{ext}"
        open(os.path.join(a.cache, rel), "wb").write(base64.b64decode(m.group(2)))
        author = (item.get("author") or "unknown").split(" <")[0]
        entry = {
            "file": rel, "category": cat, "title": item.get("title") or name, "creator": author,
            "duration_s": duration(os.path.join(a.cache, rel)),
            "source": "soundcn (CC0)", "source_url": ITEM.format(name), "source_page": HOME,
            "license": "CC0 1.0", "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
            "attribution": f"{author} via soundcn (CC0; credit optional)",
            "credit": f"\"{item.get('title') or name}\" by {author}, via soundcn ({HOME}), CC0",
            "note": f"soundcn: {item.get('title') or name}", "bundled": False,
        }
        man["bundled"] = [e for e in man["bundled"] if e["file"] != rel] + [entry]
        if a.kit:
            man["default_kit"] = [e for e in man["default_kit"] if e["category"] != cat] + [entry]
        print(f"fetched {name} -> {cat} ({entry['duration_s']}s, CC0, {author})")
    json.dump(man, open(man_path, "w"), indent=1)
    print("extra manifest:", man_path)


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sub = ap.add_subparsers(dest="cmd", required=True)
s = sub.add_parser("search", help="search CC0 soundcn sounds by words")
s.add_argument("words", nargs="+")
s.add_argument("--limit", type=int, default=20)
s.add_argument("--out", default=".", help="project output folder (for the registry cache)")
f = sub.add_parser("fetch", help="fetch sounds as name:category into the project")
f.add_argument("sounds", nargs="+")
f.add_argument("--out", required=True, help="project output folder (same as sound_pass.py --out)")
f.add_argument("--kit", action="store_true", help="make each fetched sound its category's default")
a = ap.parse_args()
a.cache = os.path.join(a.out, "sound-effects-cache", "soundcn")
{"search": search, "fetch": fetch}[a.cmd](a)
