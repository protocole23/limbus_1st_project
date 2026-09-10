# Limbus Mirror

Limbus Company 미러 던전용 비공식 덱빌더·빌드 공유 사이트입니다. Express/CommonJS, PostgreSQL, 순수 JavaScript와 Tailwind CDN으로 구성했습니다.

## 로컬 실행

1. Node.js 20+ 및 PostgreSQL 15+를 준비합니다.
2. 데이터베이스를 만듭니다: `createdb limbus_mirror`
3. `.env.example`을 `.env`로 복사하고 `DATABASE_URL`을 자신의 PostgreSQL 연결 문자열로 수정합니다.
4. 의존성을 설치합니다: `npm install`
5. 스키마를 적용합니다: `npm run migrate`
6. 개발용 최소 데이터를 넣습니다: `npm run seed`
7. 서버를 실행합니다: `npm run dev` 후 `http://localhost:3000`을 엽니다.

## API

- `GET /api/sinners`
- `GET /api/identities?sinner_id=1&rarity=3&keyword=Burn`
- `GET /api/egos?sinner_id=1&keyword=Burn`
- `GET /api/gifts?tier=2&keyword=Burn`
- `POST /api/builds`, `GET /api/builds/:shareId`, `PUT /api/builds/:shareId`
- `GET /api/floor-packs`
- `GET /api/gift-priorities?keyword=Burn`

빌드는 로그인 없이 8자리 `nanoid` 기반 `share_id`로 조회됩니다. 포메이션 코드는 게임 형식을 해석하지 않고 raw text로만 저장합니다.

## 데이터 수집과 라이선스

`scripts/lib.js`는 wiki.gg MediaWiki API 호출·wiki text·slug·upsert를 한 곳에 모은 공용 모듈입니다. 수집 순서는 `npm run ingest:sinners` → `npm run ingest:identities` / `npm run ingest:egos` / `npm run ingest:gifts`입니다. 수감자 소유자를 제목에서 확정할 수 없는 인격·에고는 잘못 연결하지 않도록 건너뛰고 수를 보고합니다.

게임 데이터는 [limbuscompany.wiki.gg](https://limbuscompany.wiki.gg/)에서 가져오며 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)에 따라 출처와 동일조건변경허락 고지를 유지합니다. 본 프로젝트는 Project Moon 또는 wiki.gg와 무관한 비공식 팬사이트입니다.

## 구조

```
server/       Express 앱, 모델·컨트롤러·라우트
public/       Tailwind CDN 기반 화면 및 fetch nav component
scripts/      마이그레이션, 시드, wiki.gg 수집 도구
migrations/   PostgreSQL 스키마 변경 이력
```
