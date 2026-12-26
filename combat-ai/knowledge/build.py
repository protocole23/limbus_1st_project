"""src/*.txt(손으로 쓴 요약)를 combat-ai/knowledge/identity-guides.json 으로 묶는다.
사용: python build.py <planner 폴더> <출력 파일>"""
import glob, json, os, re, sys, unicodedata
here = os.path.dirname(os.path.abspath(__file__))
planner, out = sys.argv[1], sys.argv[2]
detail = {x['n']: x for x in json.load(open(f'{planner}/ids-detail.json'))}
meta = {f"{x['p']} {x['s']}": x for x in json.load(open(f'{planner}/data.json'))['ids']}
def norm(s):
    s = unicodedata.normalize('NFKD', s.lower())
    return ''.join(c for c in s if c.isalnum() and ord(c) < 128)
def key(s):
    s = s.replace('&', 'and').replace('ß', 'ss').replace('Öu', 'Oeu')
    return norm(re.sub(r'association|assoc\.?-?', '', s, flags=re.I))
names = {key(n): n for n in detail}
PRYD = 'https://www.prydwen.gg/limbus-company/identities'
KAMI = 'https://kamigame.jp/limbuscompany/page/449726181441290214.html'
SKILL_ONLY = {"District 20 Yurodivy Hong Lu", "S Corp. Ch'unokkun Hong Lu", "Cinq Assoc. East Section 3 Hong Lu"}
F = ('how', 'resource', 'team', 'caution')
rows = {}
for f in sorted(glob.glob(f'{here}/src/[a-z].txt')):
    for line in open(f):
        p = line.rstrip('\n').split('|')
        if len(p) == 6:
            n, body = f'{p[1]} {p[0]}', p[2:]
            src = [KAMI]
            if n in SKILL_ONLY:
                src = []
        else:
            n, body, src = names[key(p[0])], p[1:], [PRYD]
        assert n in detail and len(body) == 4, line
        assert n not in rows, n
        m = meta.get(n, {})
        rows[n] = dict(id=n, pid=detail[n]['pid'], sinner=m.get('s'), name_ko=m.get('kp'), rarity=m.get('r'),
                       keywords=m.get('k'), **dict(zip(F, body)),
                       basis='review' if src == [PRYD] else 'summary' if src else 'skill_text', sources=src)
missing = [n for n in detail if n not in rows]
json.dump(dict(updated='2026-12-26', count=len(rows), missing=missing,
               fields=dict(how='운용', resource='자원·조건', team='조합', caution='주의',
                           basis='review=공략 리뷰, summary=공략 사이트 한 줄 평가, skill_text=게임 스킬 설명만 보고 정리'),
               guides=[rows[n] for n in detail if n in rows]),
          open(out, 'w'), ensure_ascii=False, indent=1)
print(len(rows), 'missing', len(missing)); print('\n'.join(missing))
