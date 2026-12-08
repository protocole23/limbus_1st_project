"""림버스 위키(limbuscompany.wiki.gg)에서 적·인격 전투 수치를 받아 gamedata/ 에 저장한다.

    python tools/fetch_wiki_data.py            # 받아서 변환
    python tools/fetch_wiki_data.py --offline  # tools/.cache 에 받아 둔 원문으로 변환만

결과
- gamedata/enemies.json         : 일반 적({{ENPage}})과 부위가 하나인 환상체({{ABPage}})
- gamedata/identity_extra.json  : 인격 흐트러짐 구간, 방어 레벨 보정, 체력 성장, 스킬 공격 레벨 보정
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wikitext import clean, find_templates, num, split_params  # noqa: E402

API = "https://limbuscompany.wiki.gg/api.php"
ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(__file__).resolve().parent / ".cache"
OUT = ROOT / "gamedata"

SINS = ("wrath", "lust", "sloth", "gluttony", "gloom", "pride", "envy")
PHYS = ("slash", "pierce", "blunt")
RES_WORD = {"fatal": 2.0, "weak": 1.5, "normal": 1.0, "endure": 0.75, "ineffective": 0.5,
            "ineff": 0.5, "immune": 0.0}


def _get(params):
    params = {**params, "format": "json"}
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params),
                                 headers={"User-Agent": "combat-ai-data-script"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def fetch_category(cat: str) -> dict:
    titles, cont = [], {}
    while True:
        d = _get({"action": "query", "list": "categorymembers", "cmtitle": f"Category:{cat}",
                  "cmlimit": "500", "cmnamespace": "0", **cont})
        titles += [p["title"] for p in d["query"]["categorymembers"]]
        if "continue" not in d:
            break
        cont = {"cmcontinue": d["continue"]["cmcontinue"]}
    pages = {}
    for i in range(0, len(titles), 50):
        d = _get({"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                  "titles": "|".join(titles[i:i + 50])})
        for p in d["query"]["pages"].values():
            if "revisions" in p:
                pages[p["title"]] = p["revisions"][0]["slots"]["main"]["*"]
        time.sleep(0.3)
    return pages


def _res(v) -> float:
    s = str(v or "").strip().lower().rstrip(".")
    if s in RES_WORD:
        return RES_WORD[s]
    return num(s, 1.0)


def _skill(p: dict) -> dict:
    coin_eff = [clean(p.get(f"ce{i}", "")) for i in range(1, 9) if f"ce{i}" in p]
    return {
        "name": clean(p.get("name", "")),
        "sin": p.get("sin", "").strip().lower(),
        "type": p.get("type", "").strip().lower(),
        "base": int(num(p.get("spower"))),
        "coin_power": int(num(p.get("cpower"))),
        "coins": int(num(p.get("coin"), 1)) or 1,
        "copies": int(num(p.get("amt"), 1)) or 1,
        "atkmod": int(num(p.get("atkmod"))),
        "defmod": int(num(p.get("defmod"))),
        "weight": int(num(p.get("atkweight"), 1)) or 1,
        "effect": clean(p.get("se", "")),
        "coin_effects": coin_eff,
    }


def _stagger(p: dict) -> list:
    out = []
    for i in (1, 2, 3):
        v = p.get(f"stagger{i}")
        if v not in (None, ""):
            x = num(v, -1)
            if x > 0:
                out.append(x / 100)
    return sorted(out, reverse=True)


def _speed(v) -> list:
    import re
    xs = [int(x) for x in re.findall(r"\d+", str(v or ""))]
    return [min(xs), max(xs)] if xs else [3, 6]


def parse_enemies(pages: dict) -> list:
    out, seen = [], set()
    for title, text in pages.items():
        for kind in ("ENPage", "ABPage"):
            for body in find_templates(text, kind):
                p = split_params(body)
                if kind == "ABPage":
                    parts = [split_params(b) for b in find_templates(body, "AbnormalitiesParts")]
                    if len(parts) != 1:
                        continue                       # 부위가 여럿인 집중 전투는 아직 미지원
                    part = parts[0]
                    stats = {**p, **{k: v for k, v in part.items() if v != ""}}
                else:
                    stats = p
                skills = [_skill(split_params(b)) for k, b in _iter_skill_bodies(p)]
                skills = [s for s in skills if s["type"] in PHYS + ("guard", "evade", "counter")]
                if not skills:
                    continue
                eid = str(p.get("id") or title)
                if eid in seen:
                    continue
                seen.add(eid)
                out.append({
                    "id": eid,
                    "name": clean(p.get("name") or title),
                    "page": title,
                    "kind": "abnormality" if kind == "ABPage" else "enemy",
                    "faction": clean(p.get("faction", "")),
                    "location": clean(p.get("location", "")),
                    "level": int(num(p.get("level"))) or None,
                    "hp": int(num(stats.get("hp"), 50)) or 50,
                    "hp_growth": num(stats.get("hpgrowth")),
                    "speed": _speed(stats.get("speed")),
                    "defmod": int(num(stats.get("defmod"))),
                    "stagger": _stagger(stats),
                    "max_actions": int(num(p.get("maxactions"), 1)) or 1,
                    "resist": {k: _res(stats.get(k, 1)) for k in PHYS},
                    "sin_resist": {k: _res(stats.get(k, 1)) for k in SINS},
                    "panic": clean(p.get("panic", "")),
                    "sp_gain": clean(p.get("psanity", "")),
                    "sp_loss": clean(p.get("nsanity", "")),
                    "skills": skills,
                })
    return out


def _iter_skill_bodies(p: dict):
    for i in range(1, 11):
        v = p.get(f"skill{i}")
        if v:
            for b in find_templates(v, "Skill"):
                yield i, b


def parse_identities(pages: dict) -> dict:
    out = {}
    for title, text in pages.items():
        for body in find_templates(text, "IDPage"):
            p = split_params(body)
            name = f"{clean(p.get('prefix', ''))} {clean(p.get('sinner', ''))}".strip()
            skills = []
            for k in ("skill1", "skill2", "skill3"):
                b = next(find_templates(p.get(k, ""), "UptieSkills"), None)
                sp = split_params(b) if b else {}
                skills.append({"atkmod": int(num(sp.get("atkmod"))), "weight": int(num(sp.get("atkweight"), 1)) or 1,
                               "effect": clean(sp.get("se", ""))})
            dfn = next(find_templates(p.get("defense", ""), "UptieSkills"), None)
            dp = split_params(dfn) if dfn else {}
            out[name] = {
                "page": title,
                "hp": int(num(p.get("hp"))),
                "hp_growth": num(p.get("hpgrowth")),
                "speed": _speed(p.get("speed")),
                "defmod": int(num(p.get("defmod"))),
                "stagger": _stagger(p),
                "skills": skills,
                "defense": {"type": dp.get("type", "").strip().lower(), "defmod": int(num(dp.get("defmod"))),
                            "base": int(num(dp.get("spower"))), "coin_power": int(num(dp.get("cpower"))),
                            "coins": int(num(dp.get("coin"), 1)) or 1} if dp else None,
            }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    CACHE.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    raw = {}
    for key, cat in (("enemies", "Enemy"), ("identities", "Identities")):
        f = CACHE / f"{key}_raw.json"
        if a.offline and f.exists():
            raw[key] = json.loads(f.read_text(encoding="utf-8"))
        else:
            raw[key] = fetch_category(cat)
            f.write_text(json.dumps(raw[key], ensure_ascii=False), encoding="utf-8")
        print(f"{cat}: 문서 {len(raw[key])}개", file=sys.stderr)
    enemies = parse_enemies(raw["enemies"])
    ids = parse_identities(raw["identities"])
    meta = {"source": "https://limbuscompany.wiki.gg (CC BY-SA)", "fetched": time.strftime("%Y-%m-%d")}
    (OUT / "enemies.json").write_text(json.dumps({"meta": meta, "enemies": enemies}, ensure_ascii=False, indent=0),
                                      encoding="utf-8")
    (OUT / "identity_extra.json").write_text(json.dumps({"meta": meta, "identities": ids}, ensure_ascii=False,
                                                        indent=0), encoding="utf-8")
    print(f"적 {len(enemies)}명, 인격 보충 데이터 {len(ids)}개 저장", file=sys.stderr)


if __name__ == "__main__":
    main()
