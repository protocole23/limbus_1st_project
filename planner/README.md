# 별빛 사무소 — 거울던전 런 플래너 (독립 사이트판)

림버스컴퍼니 거울던전(시즌 8 시지프의 거울) 런 계획용 개인 사이트. 정적 파일만으로 동작하고, 공유 빌드만 Supabase를 씁니다.

- `index.html` 사이트 본체 / `data.json`, `img-*.json` 데이터·이미지(위키에서 수집, 파일 안에 포함)
- `config.js` Supabase 주소와 공개 키. 비워 두면 공유 탭만 꺼짐
- `supabase.sql` 공유 빌드 테이블과 권한 규칙 (SQL Editor에서 한 번 실행)
- `vendor/supabase.js` supabase-js 2.45.4 (MIT)

계획·메모는 각자 브라우저(localStorage)에 저장됩니다. 공유 빌드는 방문자마다 익명 계정이 자동으로 생겨 1인당 10개까지 올리고 자기 것만 지울 수 있습니다. 사이트 주인은 Supabase 대시보드 > Table Editor > builds 에서 아무 행이나 지울 수 있습니다.

데이터·이미지 출처: https://limbuscompany.wiki.gg (CC BY-SA), 한국어 텍스트: LocalizeLimbusCompany.
