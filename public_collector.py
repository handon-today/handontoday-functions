"""
================================================================
  국내 공공자료 수집·기사 생성 — public_collector.py
  v1.1.2
  public_collector.py
================================================================

[배경]
  2026-12-15 결정: 국내 전문지 기사 수집·재작성 중단.
  국내 기사는 공공·공개 자료로만 만든다.

[수집처]
  1. 축산물품질평가원 돼지 대표가격 오픈API (공공누리 1유형)
     http://data.ekape.or.kr/openapi-data/service/user/grade/auct/pigRepresentativePrice
     - HTTP만 응답. 경매일(평일)마다 박피·탕박·대표가격 3행
     - 박피는 물량이 적어 값이 크게 튐(836원, 2,705원 등) → 기사·DB에는 대표가격·탕박만 사용
  2. 농림축산식품부 보도자료 RSS (공공누리 1유형, 출처표시)
     https://www.mafra.go.kr/bbs/home/792/rssList.do?row=50
     - RSS에는 제목·링크·날짜만 있음 → 상세 페이지의 div.view_contents에서 본문 추출
     - 양돈 관련 키워드가 제목에 있는 것만 사용
  3. (v1.1) 축산물품질평가원 축산물유통정보 오픈API (이용허락범위 제한 없음)
     http://data.ekape.or.kr/openapi-data/service/user/grade/consumerPriceMonth (judgeKind=4304)
     http://data.ekape.or.kr/openapi-data/service/user/grade/LPStock (judgeKind=4304)
     - 돼지고기 월별 소비자가격·재고. 같은 EKAPE_API_KEY 사용
     - 문서 예시가 소(4301)뿐이라 돼지(4304) 응답이 비면 조용히 건너뜀
  4. (v1.1) 정책브리핑(korea.kr) 보도자료 검색 (항목별 공공누리 1유형, 본문만)
     https://www.korea.kr/briefing/pressReleaseList.do?srchWord=돼지&startDate=..&endDate=..
     - 농진청·국립축산과학원, 국가데이터처(가축동향), 기후에너지환경부(멧돼지 ASF) 등
       농식품부 RSS에 없는 기관 보도자료를 받음
     - 허용 기관(KOREA_AGENCIES)만, 제목에 양돈 키워드가 있는 것만
     - 상세 페이지에 '공공누리 제1유형' 표시가 없으면 쓰지 않음
     - 가축동향조사(국가데이터처)는 같은 회차에서 먼저 씀

[기사]
  - 시세 기사: 새 경매일 데이터가 나오면 1건. 숫자는 API 값을 그대로 쓰고 AI를 쓰지 않음
    slug = dongga-YYYYMMDD (이미 있으면 다시 만들지 않음)
  - 보도자료 기사: 회차당 최대 1건. 원문 1건 → AI로 요약·재작성, 출처(농식품부) 명시
    같은 원문 URL로 이미 쓴 기사가 있으면 건너뜀
  - 중복 확인 쿼리가 실패하면 기사를 만들지 않음(중복 발행 방지)
  - (v1.1) 주간 돈가 정리: 지난주(월~금) 대표가격 평균·전주 대비. slug dongga-week-YYYYMMDD(그 주 월요일)
           이미 받는 대표가격 데이터로 만들고 AI를 쓰지 않음
  - (v1.1) 월간 돼지고기 소비자가격·재고: 지난달 값. slug pork-monthly-YYYYMM. AI 안 씀
  - (v1.1) 정책브리핑 보도자료 기사: 회차당 최대 1건. 같은 원문 URL이나 같은 제목으로
           이미 쓴 기사(농식품부 RSS로 쓴 것 포함)가 있으면 건너뜀

[DB]
  - dong_price: 대표가격을 source='ekape'로 저장.
    날짜가 없으면 INSERT, 기존 값이 다른 출처(crawled/perplexity_daily)면 공식값으로 UPDATE
  - generated_articles: main.py가 db_manager.insert_generated_article로 저장

[환경변수]
  EKAPE_API_KEY, OPENROUTER_API_KEY, UNSPLASH_API_KEY (기존 Secret 그대로)

[테스트]
  tests/test_public_collector_v11.py (네트워크·DB·AI 없이 저장된 샘플로 확인)
  dry_run_public.py : Cloud Shell에서 실제 사이트를 읽어 목록만 출력 (DB 쓰기·AI 호출 없음)
"""

import os
import re
import html
import json
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

import article_generator as ag
from unsplash_helper import get_image_for_article


KST = timezone(timedelta(hours=9))

EKAPE_URL = ("http://data.ekape.or.kr/openapi-data/service/user/grade/auct/"
             "pigRepresentativePrice")
EKAPE_SOURCE_URL = "https://www.ekape.or.kr"
EKAPE_SOURCE_TITLE = "축산물품질평가원 돼지 대표가격(공공데이터)"

MAFRA_RSS_URL = "https://www.mafra.go.kr/bbs/home/792/rssList.do?row=50"
MAFRA_SOURCE = "농림축산식품부"

PRESS_KEYWORDS = [
    "돼지", "양돈", "한돈", "돈육", "아프리카돼지열병", "ASF",
    "구제역", "가축전염병", "축산물 수급", "축산물수급",
]
PRESS_MAX_AGE_HOURS = 72
PRESS_PER_RUN = 1

# v1.1 축산물유통정보
EKAPE_DIST_BASE = "http://data.ekape.or.kr/openapi-data/service/user/grade/"
EKAPE_PIG_KIND = "4304"
EKAPE_DIST_SOURCE_URL = "https://www.data.go.kr/data/15000577/openapi.do"
EKAPE_DIST_SOURCE_TITLE = "축산물품질평가원 축산물유통정보(공공데이터)"

# v1.1 정책브리핑
KOREA_LIST_URL = "https://www.korea.kr/briefing/pressReleaseList.do"
KOREA_VIEW_URL = "https://www.korea.kr/briefing/pressReleaseView.do?newsId={}"
# PC 페이지는 본문을 화면에서 그려 넣어 HTML에 없음 → 본문은 모바일 페이지에서 읽음 (2026-12-23 확인)
KOREA_FETCH_URL = "https://m.korea.kr/briefing/pressReleaseView.do?newsId={}"
_KOREA_UI_LINES = ("본문 듣기", "본문듣기", "글자크기", "말하기 속도", "뉴스레터", "인쇄하기")
KOREA_SEARCH_WORDS = ["돼지", "양돈", "가축동향"]
KOREA_AGENCIES = {
    # 기관명: 기사 본문에서 허용하는 표기
    "농림축산식품부": ["농림축산식품부", "농식품부"],
    "농촌진흥청": ["농촌진흥청", "농진청"],
    "국가데이터처": ["국가데이터처"],
    "기후에너지환경부": ["기후에너지환경부", "기후부"],
    "농림축산검역본부": ["농림축산검역본부", "검역본부"],
    "식품의약품안전처": ["식품의약품안전처", "식약처"],
}
KOREA_EXTRA_KEYWORDS = ["가축동향", "흑돈", "돈사", "멧돼지"]
KOREA_MAX_AGE_DAYS = 3
KOREA_PER_RUN = 1

UA = {"User-Agent": "Mozilla/5.0 (compatible; HandonTodayBot/1.0; +https://handontoday.com)"}

FOOTER = "*한돈투데이 (Handon Today) | 팜스링크 기자 작성*"


# ──────────────────────────────────────────────────
# 공통
# ──────────────────────────────────────────────────

def _fetch(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("euc-kr", errors="ignore")


def _won(n):
    return f"{n:,}원"


def _signed(n):
    if n > 0:
        return f"+{n:,}원"
    if n < 0:
        return f"-{abs(n):,}원"
    return "변동 없음"


def _pct(n, base):
    if not base:
        return ""
    p = n / base * 100
    return f"{p:+.1f}%"


# ──────────────────────────────────────────────────
# 1. 돼지 대표가격
# ──────────────────────────────────────────────────

def fetch_pig_prices(days=45, end=None):
    """
    {date: {"대표가격": int, "탕박": int, "박피": int}} 반환 (날짜 오름차순 dict).
    실패 시 예외.
    """
    key = os.getenv("EKAPE_API_KEY", "").strip()
    if not key:
        raise ValueError("EKAPE_API_KEY 환경변수 없음")
    end = end or datetime.now(KST).date()
    start = end - timedelta(days=days)
    # 서비스키는 이미 인코딩된 값일 수 있어 그대로 붙임
    url = (f"{EKAPE_URL}?serviceKey={key}&pageNo=1&numOfRows=500"
           f"&startYmd={start:%Y%m%d}&endYmd={end:%Y%m%d}")
    xml_text = _fetch(url)
    root = ET.fromstring(xml_text.encode("utf-8"))
    code = (root.findtext("./header/resultCode") or "").strip()
    if code != "00":
        msg = root.findtext("./header/resultMsg") or ""
        raise RuntimeError(f"EKAPE resultCode={code} {msg}")

    prices = {}
    for it in root.iter("item"):
        ymd = (it.findtext("sumYmd") or "").strip()
        kind = (it.findtext("sableGubn") or "").strip()
        amt = (it.findtext("costAmt") or "").strip()
        if not (ymd and kind and amt.isdigit()):
            continue
        d = datetime.strptime(ymd, "%Y%m%d").date()
        prices.setdefault(d, {})[kind] = int(amt)
    # 대표가격 없는 날은 버림
    prices = {d: v for d, v in prices.items() if "대표가격" in v}
    return dict(sorted(prices.items()))


def save_prices_to_db(engine, prices, dry_run=False):
    """대표가격을 dong_price에 반영. 반환: {"inserted": n, "updated": n}"""
    res = {"inserted": 0, "updated": 0}
    if not prices:
        return res
    with engine.begin() as conn:
        for d, v in prices.items():
            price = v["대표가격"]
            row = conn.execute(text(
                "SELECT price, source FROM dong_price WHERE date = :d"
            ), {"d": d}).fetchone()
            if row is None:
                print(f"  [돈가] {d} INSERT {price:,}원" + (" (dry-run)" if dry_run else ""))
                if not dry_run:
                    conn.execute(text(
                        "INSERT INTO dong_price (date, price, source) "
                        "VALUES (:d, :p, 'ekape')"
                    ), {"d": d, "p": price})
                res["inserted"] += 1
            elif row[1] != "ekape" and int(row[0]) != price:
                print(f"  [돈가] {d} UPDATE {int(row[0]):,}원({row[1]}) → {price:,}원(ekape)"
                      + (" (dry-run)" if dry_run else ""))
                if not dry_run:
                    conn.execute(text(
                        "UPDATE dong_price SET price = :p, source = 'ekape' WHERE date = :d"
                    ), {"d": d, "p": price})
                res["updated"] += 1
    return res


def _slug_exists(engine, slug):
    with engine.connect() as conn:
        row = conn.execute(text(
            "SELECT 1 FROM generated_articles WHERE slug = :s LIMIT 1"
        ), {"s": slug}).fetchone()
    return row is not None


def build_price_article(prices):
    """가장 최근 경매일 기준 시세 기사(dict). 데이터 부족 시 None."""
    if len(prices) < 2:
        return None
    dates = list(prices.keys())
    d = dates[-1]
    today = prices[d]
    prev_d = dates[-2]
    prev = prices[prev_d]

    rep = today["대표가격"]
    tang = today.get("탕박")
    chg = rep - prev["대표가격"]

    # 전주 같은 요일(없으면 7일 전 이전의 가장 가까운 경매일)
    week_d = None
    for x in reversed(dates[:-1]):
        if x <= d - timedelta(days=7):
            week_d = x
            break
    week_chg = rep - prices[week_d]["대표가격"] if week_d else None

    # 최근 10경매일
    recent = dates[-10:]
    recent_vals = [prices[x]["대표가격"] for x in recent]
    hi, lo = max(recent_vals), min(recent_vals)
    avg = round(sum(recent_vals) / len(recent_vals))

    # 이번 달 / 지난달 평균
    this_m = [v["대표가격"] for x, v in prices.items() if (x.year, x.month) == (d.year, d.month)]
    pm = (d.replace(day=1) - timedelta(days=1))
    last_m = [v["대표가격"] for x, v in prices.items() if (x.year, x.month) == (pm.year, pm.month)]
    this_avg = round(sum(this_m) / len(this_m)) if this_m else None
    last_avg = round(sum(last_m) / len(last_m)) if last_m else None

    wd = "월화수목금토일"[d.weekday()]
    pwd = "월화수목금토일"[prev_d.weekday()]
    if chg > 0:
        move = f"{chg:,}원 올랐습니다"
    elif chg < 0:
        move = f"{abs(chg):,}원 내렸습니다"
    else:
        move = "변동이 없었습니다"

    title = (f"📊 {d.month}월 {d.day}일 돼지 대표가격 {_won(rep)}/kg, "
             f"전 경매일 대비 {_signed(chg)}")
    deck = (f"{d.month}월 {d.day}일({wd}) 축산물품질평가원 돼지 대표가격은 kg당 {_won(rep)}으로, "
            f"직전 경매일({prev_d.month}/{prev_d.day})보다 {move}.")

    lines_md = []
    lines_html = []

    def para(md, h=None):
        lines_md.append(md)
        lines_html.append(f"<p>{h if h is not None else html.escape(md)}</p>")

    def h2(t):
        lines_md.append(f"## {t}")
        lines_html.append(f"<h2>{html.escape(t)}</h2>")

    def ul(items):
        lines_md.extend(f"- {i}" for i in items)
        lines_html.append("<ul>" + "".join(f"<li>{html.escape(i)}</li>" for i in items) + "</ul>")

    lines_md.append(f"# {title}")
    lines_html.append(f"<h1>{html.escape(title)}</h1>")
    para(f"**부제목**: {deck}",
         f"<strong>부제목</strong>: {html.escape(deck)}")

    h2("1. 오늘의 돼지 대표가격")
    items = [f"대표가격: kg당 {_won(rep)} (직전 경매일 {prev_d.month}/{prev_d.day}({pwd}) "
             f"{_won(prev['대표가격'])} 대비 {_signed(chg)}, {_pct(chg, prev['대표가격'])})"]
    if tang:
        tchg = tang - prev.get("탕박", tang)
        items.append(f"탕박: kg당 {_won(tang)} (직전 경매일 대비 {_signed(tchg)})")
    if week_d:
        items.append(f"전주 대비: {week_d.month}/{week_d.day} {_won(prices[week_d]['대표가격'])}보다 "
                     f"{_signed(week_chg)} ({_pct(week_chg, prices[week_d]['대표가격'])})")
    ul(items)

    h2(f"2. 최근 {len(recent)}경매일 흐름")
    ul([f"{x.month}/{x.day}({'월화수목금토일'[x.weekday()]}) {_won(prices[x]['대표가격'])}" for x in recent])
    para(f"이 기간 최고는 {_won(hi)}, 최저는 {_won(lo)}, 평균은 {_won(avg)}입니다.")

    if this_avg:
        h2("3. 월평균 비교")
        t = f"{d.month}월 평균(현재까지 {len(this_m)}경매일)은 {_won(this_avg)}"
        if last_avg:
            diff = this_avg - last_avg
            t += f"으로, {pm.month}월 평균 {_won(last_avg)}보다 {_signed(diff)} ({_pct(diff, last_avg)})입니다."
        else:
            t += "입니다."
        para(t)

    summary = (f"{d.month}/{d.day} 돼지 대표가격 {_won(rep)}/kg, "
               f"전 경매일 대비 {_signed(chg)}" + (f", 전주 대비 {_signed(week_chg)}" if week_d else ""))
    lines_md.append(f"> 📌 **한 줄 요약**: {summary}")
    lines_html.append(f"<blockquote>📌 <strong>한 줄 요약</strong>: {html.escape(summary)}</blockquote>")

    src = "자료: 축산물품질평가원 돼지 대표가격(공공데이터포털 오픈API, 공공누리 제1유형). 경매가 없는 날은 집계되지 않습니다."
    lines_md.append("---")
    lines_md.append(src)
    lines_md.append(FOOTER)
    lines_html.append("<hr>")
    lines_html.append(f"<p>{html.escape(src)}</p>")
    lines_html.append("<p><em>한돈투데이 (Handon Today) | 팜스링크 기자 작성</em></p>")

    body_md = "\n\n".join(lines_md)
    return {
        "title": title,
        "deck": deck,
        "slug": f"dongga-{d:%Y%m%d}",
        "category": "국내",
        "image_url": None,
        "body": body_md,
        "body_markdown": body_md,
        "body_html": "\n".join(lines_html),
        "tags": ["돈가", "한돈", "시세"],
        "source_titles": [EKAPE_SOURCE_TITLE],
        "source_urls": [EKAPE_SOURCE_URL],
        "match_reason": "공공자료: 축산물품질평가원 대표가격",
        "read_minutes": 1,
        "generated_at": datetime.now().isoformat(),
        "tokens": {"input": 0, "output": 0},
        "cost_usd": 0.0,
        "validation": {"passed": True, "issues": []},
        "_price_date": d.isoformat(),
    }


# ──────────────────────────────────────────────────
# 2. 농식품부 보도자료
# ──────────────────────────────────────────────────

class _ViewContents(HTMLParser):
    """div.view_contents 안의 텍스트만 모음 (style/script 제외)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0          # view_contents 내부 div 깊이
        self.skip = 0           # style/script 깊이
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            if self.depth:
                self.skip += 1
            return
        if tag == "div":
            if self.depth:
                self.depth += 1
            else:
                cls = dict(attrs).get("class") or ""
                if "view_contents" in cls.split():
                    self.depth = 1
        if self.depth and tag in ("p", "br", "div", "li", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            if self.skip:
                self.skip -= 1
            return
        if tag == "div" and self.depth:
            self.depth -= 1

    def handle_data(self, data):
        if self.depth and not self.skip:
            self.parts.append(data)


def extract_mafra_body(page_html):
    p = _ViewContents()
    p.feed(page_html)
    txt = "".join(p.parts)
    txt = re.sub(r"[ \t ]+", " ", txt)
    txt = re.sub(r"\n\s*\n+", "\n", txt)
    return txt.strip()


def _norm_url(u):
    u = (u or "").strip()
    if u.startswith("http://"):
        u = "https://" + u[len("http://"):]
    return u


def fetch_mafra_press(max_age_hours=PRESS_MAX_AGE_HOURS):
    """양돈 관련 농식품부 보도자료 목록 (오래된 것 먼저). 본문은 아직 안 가져옴."""
    rss = _fetch(MAFRA_RSS_URL)
    items = []
    cutoff = datetime.now(KST) - timedelta(hours=max_age_hours)
    for block in re.findall(r"<item>(.*?)</item>", rss, re.S):
        t = re.search(r"<title>(.*?)</title>", block, re.S)
        l = re.search(r"<link>(.*?)</link>", block, re.S)
        p = re.search(r"<pubDate>(.*?)</pubDate>", block, re.S)
        if not (t and l):
            continue
        title = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", t.group(1))).strip()
        title = re.sub(r"\s+", " ", title)
        if not any(k in title for k in PRESS_KEYWORDS):
            continue
        pub = None
        if p:
            try:
                pub = datetime.strptime(p.group(1).strip()[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=KST)
            except ValueError:
                pub = None
        if pub and pub < cutoff:
            continue
        items.append({
            "source": MAFRA_SOURCE,
            "title": title,
            "url": _norm_url(l.group(1)),
            "pub_date": pub.isoformat() if pub else None,
            "source_type": "public",
            "license": "KOGL-1",
        })
    items.sort(key=lambda x: x["pub_date"] or "")
    return items


def _url_used(engine, url):
    """이미 이 원문으로 쓴 기사가 있나 (http/https 둘 다 확인)."""
    alt = url.replace("https://", "http://", 1)
    with engine.connect() as conn:
        row = conn.execute(text(
            "SELECT 1 FROM generated_articles "
            "WHERE source_urls::text LIKE :a OR source_urls::text LIKE :b LIMIT 1"
        ), {"a": f"%{url}%", "b": f"%{alt}%"}).fetchone()
    return row is not None


PRESS_SYSTEM_PROMPT_TEMPLATE = """당신은 양돈 전문 미디어 '한돈투데이(Handon Today)'의 수석 기자입니다.
정부({agency}) 보도자료 1건을 받아, 양돈 농가와 업계 실무자를 위한 한국어 기사를 씁니다.
이 보도자료는 공공누리 제1유형(출처표시) 자료라 출처를 밝히고 요약·재구성할 수 있습니다.

[★최우선★ 사실 정확성]
- 보도자료에 있는 사실만 사용 (수치, 날짜, 지역, 기관명, 조치 내용)
- 보도자료에 없는 정보·추측·일반론 추가 금지
- 수치는 원문 그대로 (반올림·단위 변경 금지)
- 큰따옴표 직접 인용은 보도자료 문장을 한 글자도 바꾸지 말고 그대로. 줄이거나 바꿔 말할 거면 따옴표 없이 "~라고 당부했다"처럼 간접 인용
- 본문 앞뒤에 누리집 메뉴·첨부파일 이름 같은 글자가 섞여 있으면 무시

[출처]
- 본문에서 "{agency_long}는 ~라고 밝혔다"처럼 정부 발표임을 분명히 할 것
- 다른 언론사·매체 이름은 쓰지 말 것

[문장]
- 보도자료 문장을 그대로 길게 옮기지 말고 독자 눈높이로 다시 정리
- 양돈 농가가 해야 할 일, 영향을 받는 범위가 있으면 따로 정리

[기사 구조 - 반드시 이 순서대로]
# 제목 (이모지 1개 포함)
**부제목**: 핵심 내용 2~3줄 요약

도입부 2~3문장

## 1. [소제목] - 무엇이 발표됐나
## 2. [소제목] - 주요 내용·수치
## 3. [소제목] - 대상·지역·일정
## 4. [소제목] - 양돈 농가에 주는 의미 (보도자료 근거 한도 내)
## 5. [소제목] - 농가 확인 사항 (보도자료에 있는 것만)

> 📌 **한 줄 요약**: 핵심 메시지

---
{source_line}
*한돈투데이 (Handon Today) | 팜스링크 기자 작성*

[톤]
- 블로그형 구어체, 중요 키워드는 **볼드**
- 분량 800~1,200자 내외. 보도자료가 짧으면 짧게
- "## 1." ~ "## 5." 다섯 섹션은 반드시 모두 있어야 함"""

# v1.0 호환 (농식품부 RSS 기사는 이전과 같은 프롬프트)
PRESS_SYSTEM_PROMPT = PRESS_SYSTEM_PROMPT_TEMPLATE.format(
    agency="농림축산식품부",
    agency_long="농림축산식품부(농식품부)",
    source_line="자료: 농림축산식품부 보도자료(공공누리 제1유형)",
).replace("- 본문 앞뒤에 누리집 메뉴·첨부파일 이름 같은 글자가 섞여 있으면 무시\n", "")


def _write_press_article(item, body, system_prompt, agency_aliases,
                         source_label, match_reason, max_retries=1):
    """보도자료 본문 → 기사 dict (AI 재작성 + 검수)."""
    user_msg = (f"[보도자료]\n제목: {item['title']}\n발표일: {item.get('pub_date') or '미상'}\n"
                f"본문:\n{body[:4000]}\n\n위 규칙대로 기사를 마크다운으로 작성해줘.")
    last = None
    for attempt in range(max_retries + 1):
        resp = ag.call_openrouter_api(system_prompt, user_msg,
                                      max_tokens=ag.MAX_TOKENS_ARTICLE, retry=1)
        md = resp["text"].strip()
        md = re.sub(r"^```(?:markdown)?\s*", "", md)
        md = re.sub(r"\s*```$", "", md)
        m = re.search(r"^#\s+(.+)$", md, re.MULTILINE)
        title = m.group(1).strip() if m else item["title"]
        art = {
            "title": title,
            "deck": ag.extract_deck(md),
            "slug": ag.generate_slug_simple(title),
            "category": "국내",
            "image_url": None,
            "body": md,
            "body_markdown": md,
            "body_html": ag.markdown_to_html_simple(md),
            "tags": ag.extract_tags_simple(title, md),
            "source_titles": [f"{source_label}: {item['title']}"],
            "source_urls": [item["url"]],
            "match_reason": match_reason,
            "read_minutes": ag.calculate_read_minutes(md),
            "generated_at": datetime.now().isoformat(),
            "tokens": {"input": resp["input_tokens"], "output": resp["output_tokens"]},
            "cost_usd": ag.calculate_cost(resp["input_tokens"], resp["output_tokens"]),
        }
        v = ag.validate_article(art)
        if not any(a in md for a in agency_aliases):
            v["issues"].append(f"출처({agency_aliases[0]}) 표기 없음")
            v["passed"] = False
        art["validation"] = v
        if v["passed"]:
            return art
        print(f"  ⚠️ 검수 이슈: {v['issues']}")
        last = art
    return last


def generate_press_article(item, max_retries=1):
    """농식품부 보도자료 1건 → 기사 dict. 본문 추출 실패 시 None."""
    page = _fetch(item["url"])
    body = extract_mafra_body(page)
    if len(body) < 200:
        print(f"  ⚠️ 본문 추출 실패/너무 짧음 ({len(body)}자): {item['title'][:40]}")
        return None
    item["body"] = body
    return _write_press_article(
        item, body, PRESS_SYSTEM_PROMPT, ["농림축산식품부", "농식품부"],
        f"{MAFRA_SOURCE} 보도자료", "공공자료: 농식품부 보도자료", max_retries)


# ──────────────────────────────────────────────────
# 2b. (v1.1) 정책브리핑 보도자료
# ──────────────────────────────────────────────────

_BLOCK_TAGS = {"p", "br", "div", "li", "tr", "td", "th", "dd", "dt", "h1", "h2",
               "h3", "h4", "h5", "h6", "ul", "ol", "table", "section", "article"}
# header는 빼지 않음: 정책브리핑은 기사 제목·날짜·기관을 <header class="article_head"> 안에 둠
_SKIP_TAGS = {"script", "style", "noscript", "footer", "button", "select",
              "head", "title", "iframe"}


class _TextLines(HTMLParser):
    """HTML → 줄 단위 텍스트 (script·style·header·footer·nav 제외)."""

    def __init__(self, span_block=False):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.parts = []
        # 목록에서는 날짜·기관이 <span>으로 나뉘어 있어 줄로 끊고,
        # 상세 본문에서는 <span>이 글자 서식이라 끊지 않음
        self.block = _BLOCK_TAGS | ({"span"} if span_block else set())

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_TAGS:
            self.skip += 1
            return
        if tag in self.block:
            self.parts.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag == "br":
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP_TAGS:
            if self.skip:
                self.skip -= 1
            return
        if tag in self.block:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_lines(page_html, span_block=False):
    p = _TextLines(span_block)
    p.feed(page_html)
    out = []
    for ln in "".join(p.parts).split("\n"):
        ln = re.sub(r"[ \t\u00a0\u3000]+", " ", ln).strip()
        if ln:
            out.append(ln)
    return out


def _strip_tags(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


_DATE_RE = re.compile(r"(20\d{2})[.\-/](\d{1,2})[.\-/](\d{1,2})")


_AGENCY_LIKE = re.compile(r"^[가-힣·]{2,14}(부|청|처|원|위원회|실|본부|공사|공단)$")


def _agency_in_lines(lines):
    """허용 기관 줄이 있으면 그 이름, 없으면 기관처럼 보이는 짧은 줄(허용 밖), 둘 다 없으면 None."""
    pieces = []
    for ln in lines:
        pieces.append(ln)
        if len(ln) <= 40 and re.search(r"[|·/]", ln):
            pieces.extend(x.strip() for x in re.split(r"[|·/]", ln) if x.strip())
    for ln in pieces:
        if ln in KOREA_AGENCIES:
            return ln
    for ln in pieces:
        for a in KOREA_AGENCIES:
            if ln.startswith(a) and len(ln) <= len(a) + 12:
                return a
    for ln in pieces:
        if _AGENCY_LIKE.match(ln):
            return ln
    return None


def _title_from_lines(lines):
    for ln in lines:
        if _DATE_RE.fullmatch(ln.strip(" .")) or _DATE_RE.match(ln) and len(ln) <= 12:
            continue
        if ln in KOREA_AGENCIES or _AGENCY_LIKE.match(ln):
            continue
        if len(ln) >= 6:
            return ln
    return ""


def parse_korea_list(page_html):
    """정책브리핑 보도자료 목록 HTML → [{news_id, title, date, agency}] (페이지 순서)."""
    anchors = {}
    order = []
    pat = re.compile(r'<a\b[^>]*href="([^"]*pressReleaseView\.do\?[^"]*?newsId=(\d+)[^"]*)"[^>]*>(.*?)</a>',
                     re.S | re.I)
    for m in pat.finditer(page_html):
        nid = m.group(2)
        txt = _strip_tags(m.group(3))
        if nid not in anchors:
            anchors[nid] = {"texts": [], "pos": m.start(), "end": m.end()}
            order.append(nid)
        anchors[nid]["texts"].append(txt)

    items = []
    for nid in order:
        a = anchors[nid]
        st = page_html.rfind("<li", 0, a["pos"])
        en = page_html.find("</li>", a["end"])
        if st < 0 or en < 0 or en - st > 8000:
            st, en = max(0, a["pos"] - 1500), a["end"] + 1500
        block = page_html[st:en]
        lines = html_to_lines(block, span_block=True)
        joined = " ".join(lines)
        dm = _DATE_RE.search(joined)
        d = None
        if dm:
            try:
                d = datetime(int(dm.group(1)), int(dm.group(2)), int(dm.group(3))).date()
            except ValueError:
                d = None
        # 앵커 안에 날짜·기관·요약문이 함께 있을 수 있어 줄 단위로 제목만 고름
        title = ""
        for m2 in pat.finditer(page_html, a["pos"]):
            if m2.group(2) != nid:
                break
            t = _title_from_lines(html_to_lines(m2.group(3), span_block=True))
            if len(t) > len(title):
                title = t
        if not title:
            title = _title_from_lines(lines)
        title = re.sub(r"\s+", " ", title).strip()
        if not title:
            continue
        items.append({"news_id": nid, "title": title, "date": d,
                      "agency": _agency_in_lines(lines)})
    return items


def _korea_title_ok(title):
    return any(k in title for k in PRESS_KEYWORDS + KOREA_EXTRA_KEYWORDS)


def fetch_korea_press(today=None, max_age_days=KOREA_MAX_AGE_DAYS, fetch=None):
    """
    정책브리핑에서 양돈 관련 보도자료 후보 목록. 본문은 아직 안 가져옴.
    가축동향을 맨 앞, 나머지는 오래된 것 먼저.
    """
    fetch = fetch or _fetch
    today = today or datetime.now(KST).date()
    start = today - timedelta(days=max_age_days)
    seen = {}
    for w in KOREA_SEARCH_WORDS:
        q = urllib.parse.urlencode({
            "pageIndex": 1, "repCodeType": "", "repCode": "",
            "startDate": f"{start:%Y-%m-%d}", "endDate": f"{today:%Y-%m-%d}",
            "srchWord": w, "period": "",
        })
        try:
            page = fetch(f"{KOREA_LIST_URL}?{q}")
        except Exception as e:
            print(f"  ⚠️ 정책브리핑 목록 실패({w}): {e}")
            continue
        for it in parse_korea_list(page):
            if it["news_id"] in seen:
                continue
            if it["date"] and it["date"] < start:
                continue
            if not _korea_title_ok(it["title"]):
                continue
            if it["agency"] and it["agency"] not in KOREA_AGENCIES:
                continue
            seen[it["news_id"]] = it
    items = []
    for it in seen.values():
        items.append({
            "source": it["agency"],          # None이면 상세 페이지에서 확인
            "title": it["title"],
            "url": KOREA_VIEW_URL.format(it["news_id"]),
            "pub_date": it["date"].isoformat() if it["date"] else None,
            "source_type": "public",
            "license": "KOGL-1",
            "_priority": 0 if "가축동향" in it["title"] else 1,
        })
    items.sort(key=lambda x: (x["_priority"], x["pub_date"] or ""))
    return items


_KOGL_ANY = re.compile(r"공공누리")
_KOGL_1 = re.compile(r"제\s*1\s*유형")
_KOGL_OTHER = re.compile(r"제\s*[234]\s*유형")
_KOREA_END = ("공공누리", "이전글", "다음글", "목록으로", "저작권정책")


def _norm_title(t):
    return re.sub(r"[^0-9A-Za-z가-힣]", "", t or "")


def extract_korea_view(page_html, title):
    """
    상세 페이지 → {"body", "agency", "kogl1"}.
    본문: 제목 줄 다음부터 공공누리/이전글 등 끝 표시 전까지 중 가장 긴 구간.
    """
    lines = html_to_lines(page_html)
    full = "\n".join(lines)
    kogl1 = bool(_KOGL_ANY.search(full) and _KOGL_1.search(full) and not _KOGL_OTHER.search(full))
    key = _norm_title(title)[:20]
    best = []
    best_i = None
    if key:
        for i, ln in enumerate(lines):
            if key and key in _norm_title(ln):
                seg = []
                for ln2 in lines[i + 1:]:
                    if any(m in ln2 for m in _KOREA_END):
                        break
                    seg.append(ln2)
                if len("".join(seg)) > len("".join(best)):
                    best = seg
                    best_i = i
    # 기관은 제목 바로 아래 몇 줄에서 먼저 찾음 (페이지 아래 배너에 다른 기관명이 나올 수 있음).
    # 날짜와 기관이 <span>으로만 나뉜 경우가 있어 <span>도 줄로 끊은 텍스트에서 찾음
    lines_b = html_to_lines(page_html, span_block=True)
    ti = next((i for i, ln in enumerate(lines_b) if key and key in _norm_title(ln)
               and i + 1 < len(lines_b)), None)
    agency = None
    if ti is not None:
        # 같은 제목이 여러 번 나오면 기관 줄이 바로 붙은 쪽을 씀
        for i, ln in enumerate(lines_b):
            if key in _norm_title(ln):
                a = _agency_in_lines(lines_b[i + 1:i + 8])
                if a in KOREA_AGENCIES:
                    agency = a
                    break
    if agency is None:
        agency = _agency_in_lines(lines_b)
    # 앞쪽의 날짜·기관·글자크기·첨부파일 이름 같은 줄은 버리고 첫 문단부터.
    # 첨부파일 목록(바로보기·내려받기)이 있으면 그 뒤부터 봄
    last_ui = -1
    for i, ln in enumerate(best[:40]):
        if ln in ("바로보기", "내려받기", "첨부파일") or any(u in ln for u in _KOREA_UI_LINES):
            last_ui = i
    best = best[last_ui + 1:]
    start = 0
    for i, ln in enumerate(best):
        sentence = len(ln) >= 15 and ln.rstrip().endswith(("다.", "다", "다.”", "요."))
        if (len(ln) >= 40 or sentence) and not re.search(r"\.(hwpx?|pdf|docx?|xlsx?|zip)$", ln, re.I):
            start = i
            break
    else:
        start = len(best)
    best = [ln for ln in best[start:] if "전재하여 제공함" not in ln]
    body = "\n".join(best).strip()
    return {"body": body, "agency": agency, "kogl1": kogl1}


def _press_prompt_for(agency):
    long = {"농림축산식품부": "농림축산식품부(농식품부)", "농촌진흥청": "농촌진흥청(농진청)",
            "기후에너지환경부": "기후에너지환경부(기후부)", "농림축산검역본부": "농림축산검역본부(검역본부)",
            "식품의약품안전처": "식품의약품안전처(식약처)"}.get(agency, agency)
    return PRESS_SYSTEM_PROMPT_TEMPLATE.format(
        agency=agency, agency_long=long,
        source_line=f"자료: {agency} 보도자료(정책브리핑, 공공누리 제1유형)")


def generate_korea_article(item, max_retries=1, fetch=None):
    """정책브리핑 보도자료 1건 → 기사 dict. 조건이 안 맞으면 None."""
    fetch = fetch or _fetch
    nid = re.search(r"newsId=(\d+)", item["url"])
    page = fetch(KOREA_FETCH_URL.format(nid.group(1)) if nid else item["url"])
    v = extract_korea_view(page, item["title"])
    if not v["kogl1"]:
        print(f"  ⚠️ 공공누리 1유형 표시 확인 안 됨 → 건너뜀: {item['title'][:40]}")
        return None
    agency = item.get("source") or v["agency"]
    if agency not in KOREA_AGENCIES:
        print(f"  ⚠️ 기관 확인 안 됨({agency}) → 건너뜀: {item['title'][:40]}")
        return None
    if len(v["body"]) < 200:
        print(f"  ⚠️ 본문 추출 실패/너무 짧음 ({len(v['body'])}자): {item['title'][:40]}")
        return None
    item["source"] = agency
    item["body"] = v["body"]
    reason = "공공자료: 국가데이터처 가축동향조사" if "가축동향" in item["title"] \
        else f"공공자료: {agency} 보도자료(정책브리핑)"
    return _write_press_article(item, v["body"], _press_prompt_for(agency),
                                KOREA_AGENCIES[agency], f"{agency} 보도자료", reason, max_retries)


def _title_key(title):
    """DB 제목 비교용 조각: 따옴표·역슬래시 없는 가장 긴 부분, 최대 40자."""
    parts = re.split(r'["“”\\]', title or "")
    k = max(parts, key=len).strip() if parts else ""
    return k[:40]


def _title_used(engine, title):
    k = _title_key(title)
    if len(k) < 8:
        return False
    with engine.connect() as conn:
        row = conn.execute(text(
            "SELECT 1 FROM generated_articles WHERE strpos(source_titles::text, :k) > 0 LIMIT 1"
        ), {"k": k}).fetchone()
    return row is not None


# ──────────────────────────────────────────────────
# 1b. (v1.1) 주간 돈가 정리 / 월간 돼지고기 소비자가격·재고
# ──────────────────────────────────────────────────

def _num(x):
    s = (x or "").replace(",", "").strip()
    try:
        f = float(s)
    except ValueError:
        return None
    return int(f) if f.is_integer() else f


def _fmt(n):
    return f"{n:,}" if isinstance(n, int) else f"{n:,.1f}"


def _render(title, deck, sections, summary, src, slug, tags, src_title, src_url, reason):
    lines_md = [f"# {title}", f"**부제목**: {deck}"]
    lines_html = [f"<h1>{html.escape(title)}</h1>",
                  f"<p><strong>부제목</strong>: {html.escape(deck)}</p>"]
    for h, items, para in sections:
        lines_md.append(f"## {h}")
        lines_html.append(f"<h2>{html.escape(h)}</h2>")
        if items:
            lines_md.extend(f"- {i}" for i in items)
            lines_html.append("<ul>" + "".join(f"<li>{html.escape(i)}</li>" for i in items) + "</ul>")
        if para:
            lines_md.append(para)
            lines_html.append(f"<p>{html.escape(para)}</p>")
    lines_md.append(f"> 📌 **한 줄 요약**: {summary}")
    lines_html.append(f"<blockquote>📌 <strong>한 줄 요약</strong>: {html.escape(summary)}</blockquote>")
    lines_md += ["---", src, FOOTER]
    lines_html += ["<hr>", f"<p>{html.escape(src)}</p>",
                   "<p><em>한돈투데이 (Handon Today) | 팜스링크 기자 작성</em></p>"]
    body_md = "\n\n".join(lines_md)
    return {
        "title": title, "deck": deck, "slug": slug, "category": "국내", "image_url": None,
        "body": body_md, "body_markdown": body_md, "body_html": "\n".join(lines_html),
        "tags": tags, "source_titles": [src_title], "source_urls": [src_url],
        "match_reason": reason, "read_minutes": 1,
        "generated_at": datetime.now().isoformat(),
        "tokens": {"input": 0, "output": 0}, "cost_usd": 0.0,
        "validation": {"passed": True, "issues": []},
    }


def build_weekly_price_article(prices, today=None):
    """지난주(월~금) 대표가격 정리. 지난주 경매일 3일 미만이거나 전주 자료가 없으면 None."""
    today = today or datetime.now(KST).date()
    this_mon = today - timedelta(days=today.weekday())
    last_mon = this_mon - timedelta(days=7)
    prev_mon = last_mon - timedelta(days=7)
    wk = {d: v for d, v in prices.items() if last_mon <= d < this_mon}
    pw = {d: v for d, v in prices.items() if prev_mon <= d < last_mon}
    if len(wk) < 3 or not pw:
        return None
    vals = [v["대표가격"] for v in wk.values()]
    avg = round(sum(vals) / len(vals))
    pavg = round(sum(v["대표가격"] for v in pw.values()) / len(pw))
    chg = avg - pavg
    hi_d = max(wk, key=lambda d: wk[d]["대표가격"])
    lo_d = min(wk, key=lambda d: wk[d]["대표가격"])
    first, last = min(wk), max(wk)
    span = f"{first.month}/{first.day}~{last.month}/{last.day}"
    wd = "월화수목금토일"

    title = f"📈 지난주({span}) 돼지 대표가격 평균 {_won(avg)}/kg, 전주 대비 {_signed(chg)}"
    deck = (f"{span} {len(wk)}경매일 축산물품질평가원 돼지 대표가격 평균은 kg당 {_won(avg)}으로, "
            f"전주 평균 {_won(pavg)}보다 {_signed(chg)}({_pct(chg, pavg)}) 움직였습니다.")
    daily = [f"{d.month}/{d.day}({wd[d.weekday()]}) {_won(v['대표가격'])}" for d, v in sorted(wk.items())]
    sec2 = [f"평균: {_won(avg)} (전주 {_won(pavg)} 대비 {_signed(chg)}, {_pct(chg, pavg)})",
            f"최고: {hi_d.month}/{hi_d.day} {_won(wk[hi_d]['대표가격'])}",
            f"최저: {lo_d.month}/{lo_d.day} {_won(wk[lo_d]['대표가격'])}"]
    tang = [v["탕박"] for v in wk.values() if v.get("탕박")]
    ptang = [v["탕박"] for v in pw.values() if v.get("탕박")]
    if tang and ptang:
        ta, pta = round(sum(tang) / len(tang)), round(sum(ptang) / len(ptang))
        sec2.append(f"탕박 평균: {_won(ta)} (전주 대비 {_signed(ta - pta)})")
    summary = f"지난주 돼지 대표가격 평균 {_won(avg)}/kg, 전주 대비 {_signed(chg)}"
    src = "자료: 축산물품질평가원 돼지 대표가격(공공데이터포털 오픈API, 공공누리 제1유형). 경매가 없는 날은 집계되지 않습니다."
    art = _render(title, deck,
                  [("1. 경매일별 대표가격", daily, None), ("2. 한 주 요약", sec2, None)],
                  summary, src, f"dongga-week-{last_mon:%Y%m%d}", ["돈가", "한돈", "시세", "주간"],
                  EKAPE_SOURCE_TITLE, EKAPE_SOURCE_URL, "공공자료: 축산물품질평가원 대표가격(주간)")
    art["_week"] = last_mon.isoformat()
    return art


def _ekape_dist(op, params, fetch=None):
    """축산물유통정보 API 호출 → item dict 리스트. 키 없음·오류는 예외."""
    fetch = fetch or _fetch
    key = os.getenv("EKAPE_API_KEY", "").strip()
    if not key:
        raise ValueError("EKAPE_API_KEY 환경변수 없음")
    url = f"{EKAPE_DIST_BASE}{op}?serviceKey={key}&{urllib.parse.urlencode(params)}"
    xml_text = fetch(url)
    root = ET.fromstring(xml_text.encode("utf-8"))
    code = (root.findtext("./header/resultCode") or "").strip()
    if code and code not in ("00", "0"):
        raise RuntimeError(f"EKAPE {op} resultCode={code} {root.findtext('./header/resultMsg') or ''}")
    rows = []
    for it in root.iter("item"):
        rows.append({c.tag: (c.text or "").strip() for c in it})
    return rows


def fetch_pork_consumer_month(ym, fetch=None):
    """ym='YYYYMM' → [{item, grade, price, unit}] (가격 숫자인 행만)."""
    out = []
    for r in _ekape_dist("consumerPriceMonth", {"standYm": ym, "judgeKind": EKAPE_PIG_KIND}, fetch):
        if r.get("judgeKind") and r["judgeKind"] != EKAPE_PIG_KIND:
            continue
        price = _num(r.get("ntslPrc"))
        if price is None or not r.get("itemNm"):
            continue
        out.append({"item": r["itemNm"], "grade": r.get("grdNm", ""), "price": price,
                    "unit": r.get("unit", "")})
    return out


def fetch_pork_stock(year, month, fetch=None):
    """→ {"total": n, "unit": str} 또는 None."""
    rows = _ekape_dist("LPStock", {"standYyyy": str(year), "standMm": f"{month:02d}",
                                   "judgeKind": EKAPE_PIG_KIND}, fetch)
    for r in rows:
        if r.get("judgeKind") and r["judgeKind"] != EKAPE_PIG_KIND:
            continue
        tot = _num(r.get("totStock"))
        if tot is not None:
            return {"total": tot, "unit": r.get("unit", "")}
    return None


def fetch_latest_pork_stock(year, month, max_back=4, fetch=None):
    """(year, month)부터 거슬러 올라가며 공개된 가장 최근 달 재고.
    재고는 2~3개월 늦게 공개됨. → (y, m, {"total", "unit"}) 또는 None."""
    y, m = year, month
    for _ in range(max_back + 1):
        st = fetch_pork_stock(y, m, fetch)
        if st:
            return y, m, st
        y, m = _prev_month(y, m)
    return None


def build_monthly_pork_article(year, month, prices, prev_prices, stock, prev_stock):
    """지난달 돼지고기 소비자가격·재고 기사. 자료가 하나도 없으면 None."""
    if not prices and not stock:
        return None
    prev_map = {(p["item"], p["grade"]): p["price"] for p in (prev_prices or [])}
    sections = []
    price_items = []
    for p in prices[:12]:
        name = p["item"] + (f" {p['grade']}" if p["grade"] and p["grade"] not in ("-", "0", "00") else "")
        u = (p["unit"] or "").strip()
        if u.startswith("원"):          # 실제 API 단위는 "원/100g"
            u = u[1:]
        unit = u if u.startswith("/") else (f"/{u}" if u else "")
        line = f"{name}: {_fmt(p['price'])}원{unit}"
        pp = prev_map.get((p["item"], p["grade"]))
        if isinstance(pp, (int, float)) and isinstance(p["price"], (int, float)) and pp:
            d = p["price"] - pp
            d = int(d) if float(d).is_integer() else round(d, 1)
            line += f" (전월 {_fmt(pp)}원 대비 {'+' if d > 0 else ''}{_fmt(d) if d else '변동 없음'}{'원' if d else ''})"
        price_items.append(line)
    if price_items:
        sections.append(("1. 부위별 소비자가격", price_items, None))
    stock_line = None
    stock_tag = ""
    if stock:
        sm = stock.get("month", month)
        # 기사 달보다 이전 달 자료면 "9월 최신"처럼 달을 밝힘
        stock_tag = f" ({sm}월 최신)" if (stock.get("year", year), sm) != (year, month) else ""
        sunit = {"ton": "톤"}.get(stock["unit"], stock["unit"])
        stock_line = (f"돼지고기 재고{stock_tag}: {_fmt(stock['total'])}{sunit}" if stock_tag
                      else f"{sm}월 돼지고기 재고: {_fmt(stock['total'])}{sunit}")
        if prev_stock and prev_stock.get("total"):
            d = stock["total"] - prev_stock["total"]
            d = int(d) if float(d).is_integer() else round(d, 1)
            stock_line += f" (전월 {_fmt(prev_stock['total'])}{sunit} 대비 {'+' if d > 0 else ''}{_fmt(d)}{sunit})"
        sections.append((f"{len(sections) + 1}. 재고{stock_tag}", [stock_line], None))

    title = f"🥩 {year}년 {month}월 돼지고기 소비자가격·재고"
    if price_items:
        deck = f"축산물품질평가원이 공개한 {year}년 {month}월 돼지고기 부위별 소비자가격"
        deck += f"과 재고{stock_tag} 현황입니다." if stock_line else "입니다."
    else:
        deck = f"축산물품질평가원이 공개한 돼지고기 재고{stock_tag} 현황입니다."
    summary = price_items[0] if price_items else stock_line
    src = "자료: 축산물품질평가원 축산물유통정보(공공데이터포털 오픈API). 공개된 값을 그대로 옮겼습니다."
    return _render(title, deck, sections, summary, src, f"pork-monthly-{year}{month:02d}",
                   ["돼지고기", "소비자가격", "재고", "한돈"],
                   EKAPE_DIST_SOURCE_TITLE, EKAPE_DIST_SOURCE_URL,
                   "공공자료: 축산물품질평가원 축산물유통정보(월간)")


def _prev_month(y, m):
    return (y - 1, 12) if m == 1 else (y, m - 1)


# ──────────────────────────────────────────────────
# 3. main.py에서 부르는 진입점
# ──────────────────────────────────────────────────

def run_domestic(engine, with_images=True):
    """
    국내 공공자료 기사 리스트 반환 (DB 저장은 main.py가 함).
    각 단계 실패는 로그만 남기고 다음 단계로.
    """
    print("\n[3.5/5] 국내 공공자료 기사")
    out = []

    # 시세
    try:
        prices = fetch_pig_prices()
        print(f"  [돈가] API {len(prices)}경매일 수신 (최근 {list(prices)[-1] if prices else '-'})")
        try:
            save_prices_to_db(engine, prices)
        except Exception as e:
            print(f"  [돈가 DB 오류] {e}")
        art = build_price_article(prices)
        if art:
            try:
                exists = _slug_exists(engine, art["slug"])
            except Exception as e:
                print(f"  ⚠️ 시세 기사 중복 확인 실패 → 건너뜀: {e}")
                exists = True
            if exists:
                print(f"  [시세] {art['slug']} 이미 있음 — 건너뜀")
            else:
                out.append(art)
                print(f"  ✅ 시세 기사: {art['title']}")
        # (v1.1) 주간 정리
        try:
            wart = build_weekly_price_article(prices)
            if wart:
                if _slug_exists(engine, wart["slug"]):
                    print(f"  [주간 돈가] {wart['slug']} 이미 있음 — 건너뜀")
                else:
                    out.append(wart)
                    print(f"  ✅ 주간 돈가 기사: {wart['title']}")
        except Exception as e:
            print(f"  ⚠️ 주간 돈가 건너뜀: {e}")
    except Exception as e:
        print(f"  ❌ 시세 수집 실패: {e}")

    # (v1.1) 월간 돼지고기 소비자가격·재고 (지난달, 매월 5일부터)
    try:
        now = datetime.now(KST).date()
        if now.day >= 5:
            y, m = _prev_month(now.year, now.month)
            slug = f"pork-monthly-{y}{m:02d}"
            if _slug_exists(engine, slug):
                print(f"  [월간 돼지고기] {slug} 이미 있음 — 건너뜀")
            else:
                py_, pm_ = _prev_month(y, m)
                def _safe(fn, *a):
                    try:
                        return fn(*a)
                    except Exception as e:
                        print(f"  ⚠️ {fn.__name__} 실패: {e}")
                        return None
                cur_p = _safe(fetch_pork_consumer_month, f"{y}{m:02d}") or []
                prev_p = (_safe(fetch_pork_consumer_month, f"{py_}{pm_:02d}") or []) if cur_p else []
                st, pst = None, None
                latest = _safe(fetch_latest_pork_stock, y, m)
                if latest:
                    sy, sm, st = latest
                    st = dict(st, year=sy, month=sm)
                    psy, psm = _prev_month(sy, sm)
                    pst = _safe(fetch_pork_stock, psy, psm)
                print(f"  [월간 돼지고기] 소비자가격 {len(cur_p)}행, "
                      f"재고 {str(st['month']) + '월분' if st else '없음'}")
                mart = build_monthly_pork_article(y, m, cur_p, prev_p, st, pst)
                if mart:
                    out.append(mart)
                    print(f"  ✅ 월간 돼지고기 기사: {mart['title']}")
    except Exception as e:
        print(f"  ⚠️ 월간 돼지고기 건너뜀: {e}")

    used_titles = set()

    # 보도자료
    try:
        items = fetch_mafra_press()
        print(f"  [보도자료] 양돈 관련 {len(items)}건 (최근 {PRESS_MAX_AGE_HOURS}시간)")
        made = 0
        for it in items:
            if made >= PRESS_PER_RUN:
                break
            try:
                if _url_used(engine, it["url"]) or _title_used(engine, it["title"]):
                    used_titles.add(_norm_title(it["title"]))
                    continue
            except Exception as e:
                print(f"  ⚠️ 보도자료 중복 확인 실패 → 건너뜀: {e}")
                break
            art = generate_press_article(it)
            if art:
                out.append(art)
                made += 1
                used_titles.add(_norm_title(it["title"]))
                print(f"  ✅ 보도자료 기사: {art['title'][:50]}")
    except Exception as e:
        print(f"  ❌ 보도자료 수집 실패: {e}")

    # (v1.1) 정책브리핑 보도자료 (농진청·국가데이터처·기후부 등)
    try:
        items = fetch_korea_press()
        print(f"  [정책브리핑] 양돈 관련 후보 {len(items)}건 (최근 {KOREA_MAX_AGE_DAYS}일)")
        made = 0
        for it in items:
            if made >= KOREA_PER_RUN:
                break
            if _norm_title(it["title"]) in used_titles:
                continue
            try:
                if _url_used(engine, it["url"]) or _title_used(engine, it["title"]):
                    continue
            except Exception as e:
                print(f"  ⚠️ 정책브리핑 중복 확인 실패 → 건너뜀: {e}")
                break
            art = generate_korea_article(it)
            if art:
                out.append(art)
                made += 1
                used_titles.add(_norm_title(it["title"]))
                print(f"  ✅ 정책브리핑 기사({it['source']}): {art['title'][:50]}")
    except Exception as e:
        print(f"  ❌ 정책브리핑 수집 실패: {e}")

    if with_images:
        for a in out:
            try:
                a["image_url"] = get_image_for_article("국내", a["title"])
            except Exception as e:
                print(f"  ⚠️ 이미지 실패: {e}")
    return out
