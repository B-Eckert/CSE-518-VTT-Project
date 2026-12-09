"""Reproduce the local SRD 5.1 compendium from the pinned English 2014 dataset."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import re
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
REF = "a6212beb4b278917c2cff41c2b04c4ef4f3e0d6f"
BASE = f"https://raw.githubusercontent.com/5e-bits/5e-database/{REF}/src/2014/en/"
KINDS = {
    "Races":"race", "Subraces":"subrace", "Classes":"class", "Subclasses":"subclass",
    "Backgrounds":"background", "Equipment":"equipment", "Spells":"spell", "Feats":"feat",
    "Monsters":"monster", "Features":"feature", "Traits":"trait", "Levels":"level",
    "Proficiencies":"proficiency", "Languages":"language", "Magic-Items":"magic-item",
    "Skills":"skill", "Equipment-Categories":"equipment-category",
}

def load(item):
    title, kind = item
    url = f"{BASE}5e-SRD-{title}.json"
    raw = json.loads(urllib.request.urlopen(url,timeout=30).read())
    result = []
    for row in raw:
        if "url" in row and not row["url"].startswith("/api/2014/"):
            raise ValueError("Non-2014 record")
        name = row.get("name") or row['index'].replace('-',' ').title()
        desc = row.get("desc") or ""
        if isinstance(desc,list): desc = "\n\n".join(desc)
        if kind == "background": desc = "\n\n".join(row["feature"]["desc"])
        result.append(dict(id=f"srd51:{kind}:{row['index']}", kind=kind, name=name,
                           source="SRD 5.1",edition="2014",license="CC-BY-4.0",description=desc,data=row))
    return result

if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=6) as pool:
        records = [record for group in pool.map(load, KINDS.items()) for record in group]
    path = ROOT / "data/srd51.json"
    path.write_text(json.dumps(records,ensure_ascii=False,separators=(",",":"))+"\n")
    print(f"{len(records)} records; sha256 {hashlib.sha256(path.read_bytes()).hexdigest()}")
