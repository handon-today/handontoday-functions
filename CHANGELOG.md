## public_collector.py v1.1.2 — 2026-12-23 (월간 기사 재고: 최근 공개된 달 사용)
**Cloud Functions**: handon-news-pipeline (main.py 변경 없음)

- 축평원 재고(LPStock)는 2~3개월 늦게 공개돼, 기사 달(지난달) 재고가 없으면 최대 4개월 전까지 거슬러 최근 공개된 달을 씀
- 기사 달과 다르면 "돼지고기 재고 (9월 최신)"처럼 달을 밝힘. 전월 대비는 그 재고 달의 전월과 비교
- 실제 응답 형식 반영: 등급 "00"은 표시 안 함, 단위 "원/100g"을 "2,795원/100g"으로, 재고 단위 ton을 톤으로
- 축산물유통정보 API 활용 승인(2026-12-23) 뒤 실제 응답 확인: 2026-11 소비자가격 4행, 재고는 2026-09가 최신

## public_collector.py v1.1.1 — 2026-12-23 (v1.1.0 + 정책브리핑 실제 페이지 형태 반영)
**Cloud Functions**: handon-news-pipeline (main.py 변경 없음)

### 국내 공공자료 출처 추가
- 정책브리핑(korea.kr) 보도자료 검색: '돼지'·'양돈'·'가축동향' 최근 3일, 허용 기관(농식품부·농진청·국가데이터처·기후에너지환경부·검역본부·식약처)만
  - 상세 페이지에 공공누리 제1유형 표시가 있을 때만 사용, 출처 "○○ 보도자료(정책브리핑, 공공누리 제1유형)"
  - 회차당 최대 1건, 가축동향조사 우선. 같은 URL·같은 제목으로 쓴 기사가 있으면 건너뜀(농식품부 RSS 중복 포함)
- 주간 돈가 정리: 지난주 대표가격 평균·전주 대비 (slug dongga-week-YYYYMMDD, AI 미사용)
- 월간 돼지고기 소비자가격·재고: 축산물유통정보 API consumerPriceMonth·LPStock, judgeKind=4304 (slug pork-monthly-YYYYMM, 매월 5일부터, AI 미사용)
- 농식품부 RSS 기사 프롬프트·출처 표기는 v1.0과 같음 (템플릿으로만 정리)
- tests/test_public_collector_v11.py, dry_run_public.py 추가

## main.py v3.6.0 / public_collector.py v1.0.0 — 2026-12-15
**Cloud Functions**: handon-news-pipeline

### 국내 공공자료 기사 추가
- public_collector.py 신규: 축산물품질평가원 돼지 대표가격 API + 농식품부 보도자료 RSS
- 시세 기사: 새 경매일마다 1건(slug dongga-YYYYMMDD), API 숫자 그대로, AI 미사용
- 보도자료 기사: 양돈 키워드 제목만, 회차당 최대 1건, 출처(농식품부·공공누리 1유형) 명시
- dong_price: 대표가격 source='ekape'로 저장, 다른 출처 값은 공식값으로 갱신
- 중복 확인 실패 시 기사 생성 안 함

## main.py v3.5.0 — 2026-12-15
**Cloud Functions**: handon-news-pipeline

### 국내 전문지 크롤링 중단
- korea_crawler.crawl_all() 호출 중단 (돼지와사람·한돈뉴스·양돈타임스·라이브한돈뉴스)
- 돼지와사람 기사 본문 돈가 파싱(parse_dongga_from_articles → dong_price) 중단
- 국내 0건 시 article_generator 기존 로직으로 글로벌 4건 생성
- korea_crawler.py 파일과 import는 유지 (되돌리기용)
- 후속: 공공·공개 자료 수집기(public_collector.py)로 국내 기사 대체

## review_collector v1.0.0 ~ v1.0.2 — 2026-06-12
**Cloud Functions**: handon-2016review-pipeline, handon-2006review-pipeline
**배포일**: 2026-06-12 (KST)

### 신규 파이프라인: "N년 전 오늘" 회고 콘텐츠
- 10년 전(2016review): 매주 수요일 09:00 KST
- 20년 전(2006review): 매주 토요일 09:00 KST
- 양돈타임스 크롤링 → Gemini 기사 생성 → DB INSERT → Slack 알림

### v1.0.0 — 초기 작성
- 양돈타임스 ±4일 범위 크롤링
- article:published_time 기준 목표 연도 기사만 필터링 (가짜 기사 제거)
- 비양돈 콘텐츠 필터: [칼럼]/[한시]/[신화]/[의학상식]/[퀴즈]/[현장25시] 등
- NON_PIG_KEYWORDS: 그리스 신화 관련 키워드 차단
- Gemini 2.5 Flash Lite로 블로그형 기사 생성
- "그 주 대한민국" + "그 주 미국" 시사 박스
- "반복된 것 / 달라진 것" 인사이트 박스
- 히어로 이미지: GCS 고정 (hero_10y.png, hero_20y.png)
- slug 형식: 2016review-YYYY-MM-DD / 2006review-YYYY-MM-DD
- category: '회고' (DB ALTER TABLE 완료)
- main.py에 진입점 import 등록 (Cloud Functions 필수)

### v1.0.1 — Red/Purple Team 리뷰 반영 (7건)
- Slack 알림 URL에 article id 포함 (Django URL 패턴 일치)
- 인사이트 라벨 "N년 전과 오늘" 올바르게 표시 (target_year → years_ago)
- _build_title 불필요 변수(month/week_num/week_kor) 제거
- 윤년 2월 29일 방어 코드 추가 (ValueError 대응)
- HTML 엔티티 처리 html.unescape()로 통합 (&ldquo; 등 잔류 해결)
- Gemini 응답 korea_events/us_events 리스트 타입 검증
- db_manager.close_engine() 호출 추가

### v1.0.2 — DB INSERT 컬럼 수정
- body_markdown NOT NULL 컬럼 누락 수정 (body와 동일 값 삽입)
- notifier.send_slack → send_simple_message 수정
- DB 컬럼 is_published → publish_status 수정

### DB 변경
- ALTER TABLE generated_articles: category CHECK에 '회고' 추가

### GCS 변경
- gs://handontoday-articles/review/hero_10y.png 업로드
- gs://handontoday-articles/review/hero_20y.png 업로드

### 변경 파일
- review_collector.py (신규)
- main.py (import 추가)

---


## v3.2.0 — 2026-05-24
**리비전**: handon-news-pipeline-00028-loq
**배포일**: 2026-05-24 새벽 (KST)

### 변경 내용
- `article_generator.py` 국내/글로벌 기사 비율 고정 (2:2 반반)
  - 기존: AI 매칭에 국내+해외 전체를 넘겨 글로벌 쏠림 발생
  - 변경: 국내 풀 / 해외 풀 분리 후 각각 독립 매칭
  - 국내 2쌍 + 글로벌 2쌍 = 항상 4건 생성
  - 국내 기사 부족 시 글로벌로 보충해서 합계 4건 유지
- `generate_article_from_pair()`: `_category_override` 우선 적용
  - 매칭 단계에서 명시한 카테고리가 기사 생성까지 정확히 전달됨

### 변경 파일
- `article_generator.py`
  - `generate_article_from_pair()` 상단 카테고리 결정 로직 수정
  - `run_pipeline_from_data()` 전체 재작성

### 백업
- `article_generator.py.bak` (v3.1.7 기준)

## v3.2.1 — 2026-05-24
**리비전**: handon-news-pipeline-00029-rid

### 변경 내용
- 브리핑 Slack 알림 별도 전송 (06시에만)
  - `notifier.py`: `send_briefing_result()` 함수 추가
  - 성공 시: 제목, 기사 ID, URL, 비용 표시
  - 실패 시: 오류 내용 표시
- `daily_briefing.py`: 성공 반환값에 `title`, `slug` 추가 (URL 완성용)
- `main.py`: 예외 발생 시에도 실패 알림 전송되도록 보강

### 변경 파일
- `notifier.py` — `send_briefing_result()` 추가
- `daily_briefing.py` — 반환값 `title`, `slug` 추가
- `main.py` — 예외 처리 보강

## v3.2.2 — 2026-05-24
**리비전**: handon-news-pipeline-00030-cuj

### 변경 내용
- 데일리 브리핑 모바일 가독성 개선 (iPhone 15 Pro 기준)
  - viewport 메타태그 추가 (모바일 스케일링 정상화)
  - 전체 폰트 사이즈 +3~4px 업스케일

### 변경 파일
- `daily_briefing.py` — CSS 폰트 사이즈 전체 업스케일 + viewport 추가

## v3.2.3 — 2026-05-24
**리비전**: (korea_crawler 수정만, 별도 배포 없음)

### 변경 내용
- `korea_crawler.py`: 각 기사에 `source_type="korea"` 필드 추가

## v3.2.4 — 2026-05-24
**리비전**: handon-news-pipeline-00031-lof

### 변경 내용
- `article_generator.py`: 글로벌 매칭을 아시아 1쌍 + 영어권 1쌍으로 분리
- `main.py`: 중복 풀 구성 제거, overseas_result 직접 전달

### 변경 파일
- `article_generator.py` — 글로벌 매칭 아시아/영어권 분리
- `main.py` — overseas_result 직접 전달

## v3.2.5 — 2026-05-24
**리비전**: handon-news-pipeline-00032-raf

### 변경 내용
- 돈가 DB 연동 완료 (ekape API 완전 대체)
  - `dong_price` 테이블 생성
  - `korea_crawler.py`: pigpeople.net 기사에서 돈가 파싱 → DB 저장
  - `daily_briefing.py`: DB에서 조회

### 변경 파일
- `korea_crawler.py` — parse_dongga_from_articles(), save_dongga_to_db() 추가
- `daily_briefing.py` — _fetch_dongga() DB 조회로 교체
- `main.py` — 돈가 파싱 + 저장 단계 추가

## v3.3.0 — 2026-05-25
**리비전**: handon-news-pipeline-00037-boc ~ 00038-gab

### 변경 내용
- `daily_briefing.py`: 브리핑 UI 대폭 개선
  - 시장 지표 소제목 4섹션 추가 (국내증시/해외증시/사료·선물/환율)
  - 돈가 섹션 소제목 추가
  - 헤더 텍스트 수정: "HANDON TODAY · 06:00 KST" → "매일 아침 오전 6시 · 하루를 시작하는 뉴스"
  - 돈가 레이블 중복 수정 ("작년 동일 (작년 동월 평균)" → "작년 동월 평균")

### 변경 파일
- `daily_briefing.py` — 소제목, 헤더, 레이블 수정

## v3.3.1 — 2026-05-25
**리비전**: handon-news-pipeline-00039-gus

### 변경 내용
- `unsplash_helper.py` 완전 재작성
  - 프롬프트 개선: 2~3단어 → 4~5단어, Unsplash 촬영 가능 장면 기반
  - pig/pork/hog/piglet 중 랜덤 강제 포함
  - 폴백 체인 4단계: Gemini키워드 → 마지막단어제거 → 또제거 → 단어1개
  - Unsplash timeout 10초 → 5초

### 변경 파일
- `unsplash_helper.py` — 전면 재작성

## v3.3.2 — 2026-05-25
**리비전**: handon-news-pipeline-00040-loh

### 변경 내용
- `article_generator.py`: 이미지 병렬처리 버그 수정
  - 기존: run_pipeline()에만 ThreadPoolExecutor 있었음
  - 수정: main.py가 호출하는 run_pipeline_from_data()에 올바르게 추가
  - generate_article_from_pair()에서 image_url 호출 제거 → None으로
- `db_manager.py`: slug 중복 충돌 처리
  - 23505 에러 시 uuid suffix 추가 후 최대 3회 재시도

### 변경 파일
- `article_generator.py` — 이미지 병렬처리 올바른 함수에 적용
- `db_manager.py` — slug 중복 uuid 재시도

## v3.3.3 — 2026-05-25
**리비전**: handon-news-pipeline-00041-quc

### 변경 내용
- `daily_briefing.py`: 브리핑 썸네일 image_url 추가
  - INSERT 쿼리에 image_url 컬럼 추가
  - 브리핑 전용 커버 이미지 고정: https://handontoday.com/static/images/briefing_cover.png

### 변경 파일
- `daily_briefing.py` — image_url INSERT 추가

## v3.3.4 — 2026-05-26
**리비전**: handon-news-pipeline-00043-web ~ 00044-pal

### 변경 내용
- `daily_briefing.py`: 브리핑 이미지 절대 URL 수정
  - 기존: /static/images/briefing_cover.png (상대경로)
  - 수정: https://handontoday.com/static/images/briefing_cover.png (절대 URL)
- `korea_crawler.py`: 돈가 파싱 패턴 개선
  - 모든 소스(돼지와사람, 한돈뉴스 등)에서 파싱 시도
  - 우선순위: 돼지와사람 → 한돈뉴스 → 나머지
  - 1차 단위 패턴(kg당, /㎏) + 2차 맥락 패턴(앞뒤 50자 돼지 키워드 필수)
  - 오탐 방지: 원선/원대/평균가격 패턴 제거, 한우/닭 오탐 차단

### 변경 파일
- `daily_briefing.py` — 절대 URL 수정
- `korea_crawler.py` — 돈가 파싱 패턴 개선

## v3.4.0 — 2026-05-26
**리비전**: handon-news-pipeline-00045-kix ~ 00046-jej

### 변경 내용
- `daily_briefing.py`: 돈가 실시간 검색으로 전환 (가장 큰 변경)
  - 기존: 뉴스 기사 파싱 → 매일 실패
  - 변경: Perplexity Sonar 실시간 웹 검색 (제주·등외 제외 기준 명시)
  - 검색 성공 시 dong_price 테이블에 자동 축적 (1년 후 일별 비교 가능)
  - 작년 동월 평균은 DB에서 조회 유지
- `dong_price` DB 기준값 교체
  - 기존: mtrace.go.kr 전체 등급 (2025년 5월: 5,204원)
  - 변경: pigpeople.net 전광판 기준, 제주·등외 제외 (2025년 5월: 5,812원)
  - 2025년 1~12월 전체 월별 평균값 재입력
- `daily_briefing.py`: BRIEFING_COVER SQL 안에 들어간 버그 수정
  - image_url params 딕셔너리에 누락된 값 추가

### 변경 파일
- `daily_briefing.py` — Perplexity 돈가 검색, 버그 수정
- `dong_price` DB — 기준값 전면 교체 (pigpeople.net 기준)


## v3.4.1 — 2026-05-29
**리비전**: handon-news-pipeline-00052-rel

### 변경 내용
- `daily_briefing.py`: max_tokens 800→2000 (JSON 잘림 방지)
- `daily_briefing.py`: 입력 기사 수 30→15건 제한 (토큰 절약)
- `daily_briefing.py`: slugify ImportError 처리 추가 (Cloud Shell 호환)
- `daily_briefing.py`: error 키 반환 추가 (Slack "알 수 없는 오류" 해소)
- `daily_briefing.py`: category 국내→시황으로 변경
- `daily_briefing.py`: 버전 v1.0.0→v1.1.0

### 변경 파일
- `daily_briefing.py`

## v3.4.2 — 2026-05-29
**리비전**: handon-news-pipeline-00053~

### 변경 내용
- `daily_briefing.py`: 전일 돈가 비교 N/A 수정
  - 기존: chg/chg_pct 하드코딩 "N/A"
  - 변경: dong_price DB에서 day_before 조회 → 실제 전일대비 표시
  - v1.1.0 → v1.2.0

### 변경 파일
- `daily_briefing.py`
