# Beauty Ad Insight

매주 월요일 아침(한국 시간 7시)에 국내 뷰티 광고 트렌드를 자동으로 모으는 보드예요.

- YouTube Data API: 뷰티 광고 검색 결과를 조회수 순으로 모으고, 지난주 대비 조회수 증가량을 계산해요.
- 네이버 데이터랩 API: PDRN, 선세럼 같은 키워드의 주간 검색량 추이를 가져와요.
- 결과는 `data/latest.json`에 저장되고, `index.html`이 그걸 읽어 보여줘요.

## 키 넣는 곳

Settings → Secrets and variables → Actions → New repository secret

| 이름 | 값 |
|---|---|
| `YOUTUBE_API_KEY` | Google Cloud의 YouTube Data API v3 키 |
| `NAVER_CLIENT_ID` | 네이버 개발자센터 애플리케이션 Client ID |
| `NAVER_CLIENT_SECRET` | 네이버 개발자센터 애플리케이션 Client Secret |

## 수동 실행

Actions → Weekly collect → Run workflow

## 검색어·키워드 바꾸기

`collect.py` 맨 위의 `QUERIES`(YouTube 검색어)와 `KEYWORDS`(네이버 키워드)를 고치면 돼요.
