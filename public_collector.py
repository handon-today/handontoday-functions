"""
================================================================
  국내 공공자료 수집·기사 생성 — public_collector.py
  v1.0.0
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

[기사]
  - 시세 기사: 새 경매일 데이터가 나오면 1건. 숫자는 API 값을 그대로 쓰고 AI를 쓰지 않음
    slug = dongga-YYYYMMDD (이미 있으면 다시 만들지 않음)
  - 보도자료 기사: 회차당 최대 1건. 원문 1건 → AI로 요약·재작성, 출처(농식품부) 명시
    같은 원문 URL로 이미 쓴 기사가 있으면 건너뜀
  - 중복 확인 쿼리가 실패하면 기사를 만들지 않음(중복 발행 방지)

[DB]
  - dong_price: 대표가격을 source='ekape'로 저장.
    날짜가 없으면 INSERT, 기존 값이 다른 출처(crawled/perplexity_daily)면 공식값으로 UPDATE
  - generated_articles: main.py가 db_manager.insert_generated_article로 저장

[환경변수]
  EKAPE_API_KEY, OPENROUTER_API_KEY, UNSPLASH_API_KEY (기존 Secret 그대로)

[테스트]
  test_public_collector.py 참고 (기본은 DB 쓰기·AI 호출 없음)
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


PRESS_SYSTEM_PROMPT = """당신은 양돈 전문 미디어 '한돈투데이(Handon Today)'의 수석 기자입니다.
정부(농림축산식품부) 보도자료 1건을 받아, 양돈 농가와 업계 실무자를 위한 한국어 기사를 씁니다.
이 보도자료는 공공누리 제1유형(출처표시) 자료라 출처를 밝히고 요약·재구성할 수 있습니다.

[★최우선★ 사실 정확성]
- 보도자료에 있는 사실만 사용 (수치, 날짜, 지역, 기관명, 조치 내용)
- 보도자료에 없는 정보·추측·일반론 추가 금지
- 수치는 원문 그대로 (반올림·단위 변경 금지)
- 큰따옴표 직접 인용은 보도자료 문장을 한 글자도 바꾸지 말고 그대로. 줄이거나 바꿔 말할 거면 따옴표 없이 "~라고 당부했다"처럼 간접 인용

[출처]
- 본문에서 "농림축산식품부(농식품부)는 ~라고 밝혔다"처럼 정부 발표임을 분명히 할 것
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
자료: 농림축산식품부 보도자료(공공누리 제1유형)
*한돈투데이 (Handon Today) | 팜스링크 기자 작성*

[톤]
- 블로그형 구어체, 중요 키워드는 **볼드**
- 분량 800~1,200자 내외. 보도자료가 짧으면 짧게
- "## 1." ~ "## 5." 다섯 섹션은 반드시 모두 있어야 함"""


def generate_press_article(item, max_retries=1):
    """보도자료 1건 → 기사 dict. 본문 추출 실패 시 None."""
    page = _fetch(item["url"])
    body = extract_mafra_body(page)
    if len(body) < 200:
        print(f"  ⚠️ 본문 추출 실패/너무 짧음 ({len(body)}자): {item['title'][:40]}")
        return None
    item["body"] = body

    user_msg = (f"[보도자료]\n제목: {item['title']}\n발표일: {item.get('pub_date') or '미상'}\n"
                f"본문:\n{body[:4000]}\n\n위 규칙대로 기사를 마크다운으로 작성해줘.")

    last = None
    for attempt in range(max_retries + 1):
        resp = ag.call_openrouter_api(PRESS_SYSTEM_PROMPT, user_msg,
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
            "source_titles": [f"{MAFRA_SOURCE} 보도자료: {item['title']}"],
            "source_urls": [item["url"]],
            "match_reason": "공공자료: 농식품부 보도자료",
            "read_minutes": ag.calculate_read_minutes(md),
            "generated_at": datetime.now().isoformat(),
            "tokens": {"input": resp["input_tokens"], "output": resp["output_tokens"]},
            "cost_usd": ag.calculate_cost(resp["input_tokens"], resp["output_tokens"]),
        }
        v = ag.validate_article(art)
        if "농림축산식품부" not in md and "농식품부" not in md:
            v["issues"].append("출처(농식품부) 표기 없음")
            v["passed"] = False
        art["validation"] = v
        if v["passed"]:
            return art
        print(f"  ⚠️ 검수 이슈: {v['issues']}")
        last = art
    return last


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
    except Exception as e:
        print(f"  ❌ 시세 수집 실패: {e}")

    # 보도자료
    try:
        items = fetch_mafra_press()
        print(f"  [보도자료] 양돈 관련 {len(items)}건 (최근 {PRESS_MAX_AGE_HOURS}시간)")
        made = 0
        for it in items:
            if made >= PRESS_PER_RUN:
                break
            try:
                if _url_used(engine, it["url"]):
                    continue
            except Exception as e:
                print(f"  ⚠️ 보도자료 중복 확인 실패 → 건너뜀: {e}")
                break
            art = generate_press_article(it)
            if art:
                out.append(art)
                made += 1
                print(f"  ✅ 보도자료 기사: {art['title'][:50]}")
    except Exception as e:
        print(f"  ❌ 보도자료 수집 실패: {e}")

    if with_images:
        for a in out:
            try:
                a["image_url"] = get_image_for_article("국내", a["title"])
            except Exception as e:
                print(f"  ⚠️ 이미지 실패: {e}")
    return out
