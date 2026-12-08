"""위키 템플릿(위키텍스트) 파서. {{Name|k=v|...}} 를 중첩까지 처리한다."""
from __future__ import annotations

import re


def find_templates(text: str, name: str):
    """text 안의 {{name ...}} 블록 본문들을 차례로 돌려준다."""
    pat = re.compile(r"\{\{\s*" + re.escape(name) + r"\s*(?=[|}\n])")
    for m in pat.finditer(text):
        end = _match_end(text, m.start())
        if end:
            yield text[m.start() + 2:end - 2]


def _match_end(text: str, start: int):
    depth, i = 0, start
    while i < len(text) - 1:
        two = text[i:i + 2]
        if two == "{{":
            depth += 1
            i += 2
            continue
        if two == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return i
            continue
        i += 1
    return None


def split_params(body: str) -> dict:
    """템플릿 본문을 최상위 | 기준으로 나눠 {키: 값}. 이름 없는 값은 '1','2'..."""
    parts, buf, depth_c, depth_s, i = [], [], 0, 0, 0
    while i < len(body):
        two = body[i:i + 2]
        if two == "{{":
            depth_c += 1; buf.append(two); i += 2; continue
        if two == "}}":
            depth_c -= 1; buf.append(two); i += 2; continue
        if two == "[[":
            depth_s += 1; buf.append(two); i += 2; continue
        if two == "]]":
            depth_s -= 1; buf.append(two); i += 2; continue
        ch = body[i]
        if ch == "|" and depth_c == 0 and depth_s == 0:
            parts.append("".join(buf)); buf = []
        else:
            buf.append(ch)
        i += 1
    parts.append("".join(buf))
    out, n = {}, 0
    for p in parts[1:]:                       # parts[0] = 템플릿 이름
        if "=" in p and re.match(r"^\s*[\w ]+\s*=", p):
            k, v = p.split("=", 1)
            out[k.strip()] = v.strip()
        else:
            n += 1
            out[str(n)] = p.strip()
    return out


_TPL = re.compile(r"\{\{([^{}]*)\}\}")


def clean(text: str) -> str:
    """효과 문구의 위키 마크업을 읽기 쉬운 평문으로 바꾼다."""
    if not text:
        return ""
    t = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    t = re.sub(r"<br\s*/?>", " / ", t)
    t = re.sub(r"<[^>]+>", "", t)
    for _ in range(5):
        def rep(m):
            parts = m.group(1).split("|")
            name = parts[0].strip()
            if name == "SkillCon":
                return f"[{parts[1].strip()}]" if len(parts) > 1 else ""
            if name in ("StatusEffect", "Keyword", "SkillHint", "Icons", "GiftTT"):
                return parts[1].strip() if len(parts) > 1 else ""
            return parts[1].strip() if len(parts) > 1 else name
        new = _TPL.sub(rep, t)
        if new == t:
            break
        t = new
    t = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", t)
    t = t.replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", t).strip()


def num(v, default=0.0) -> float:
    m = re.search(r"[-+]?\s*\d+(?:\.\d+)?", str(v or ""))
    return float(m.group().replace(" ", "")) if m else default
