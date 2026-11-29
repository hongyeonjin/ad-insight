# Beauty Ad Insight

매주 월요일 아침(한국 시간 7시)에 국내 뷰티 광고 트렌드를 자동으로 모으는 보드예요.

- YouTube Data API: 뷰티 광고 검색 결과를 조회수 순으로 모으고, 지난주 대비 조회수 증가량을 계산해요.
- 광고 속 키워드: 광고 제목·설명에 PDRN 같은 단어가 몇 번 나왔는지 세요 (무료, 키 필요 없음).
- 네이버 검색어트렌드 (선택): 네이버 클라우드 API 허브 키를 넣으면 주간 검색량 추이도 가져와요.
- 결과는 `data/latest.json`에 저장되고, `index.html`이 그걸 읽어 보여줘요.

## 키 넣는 곳

Settings → Secrets and variables → Actions → New repository secret

| 이름 | 값 |
|---|---|
| `YOUTUBE_API_KEY` | Google Cloud의 YouTube Data API v3 키 |
| `NAVER_CLIENT_ID` | 네이버 클라우드 API 허브 Client ID (선택) |
| `NAVER_CLIENT_SECRET` | 네이버 클라우드 API 허브 Client Secret (선택) |

## 수동 실행

Actions → Weekly collect → Run workflow

## 검색어·키워드 바꾸기

`collect.py` 맨 위의 `QUERIES`(YouTube 검색어)와 `KEYWORDS`(네이버 키워드)를 고치면 돼요.
