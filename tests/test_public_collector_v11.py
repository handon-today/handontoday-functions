"""
public_collector v1.1 테스트 — 네트워크·DB·AI 없이 저장된 샘플로 확인.
실행: python -m unittest tests/test_public_collector_v11.py  (저장소 루트에서)
"""
import os
import sys
import types
import unittest
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# sqlalchemy가 없는 환경에서도 import 되게
if "sqlalchemy" not in sys.modules:
    try:
        import sqlalchemy  # noqa: F401
    except ImportError:
        fake = types.ModuleType("sqlalchemy")
        fake.text = lambda s: s
        sys.modules["sqlalchemy"] = fake
try:
    import slugify  # noqa: F401
except ImportError:
    fs = types.ModuleType("slugify")
    fs.slugify = lambda t, **k: "test-slug"
    sys.modules["slugify"] = fs

import public_collector as pc  # noqa: E402

LIST_HTML = """
<html><body><nav><a href="/briefing/pressReleaseList.do">브리핑룸</a></nav>
<ul class="list">
 <li><a href="https://www.korea.kr/briefing/pressReleaseView.do?newsId=156794649&pageIndex=1&srchWord=돼지">
   <span class="text"><strong>역학농장에 대한 선제적인 예찰 검사에서 구제역이 추가 확인되어 방역관리 강화</strong>
   <span class="lead">충북 청주 돼지농장 ...</span></span>
   <span class="source"><span>2026.12.20</span><span>농림축산식품부</span></span></a></li>
 <li><a href="https://www.korea.kr/briefing/pressReleaseView.do?newsId=156794076&pageIndex=1">
   <strong>[12.16.행사종료(16시)이후] (관계부처합동) 동물 감시에서 사람 감염 예방까지, 인수공통감염병 공동 대응 강화</strong>
   <span>2026.12.16</span><span>질병관리청</span></a></li>
 <li><a href="https://www.korea.kr/briefing/pressReleaseView.do?newsId=156790188&pageIndex=1">
   <strong>겨울철 돼지 건강, 사육 단계별 온도·물 공급부터 챙기세요</strong>
   <span>2026.12.19</span><span>농촌진흥청</span></a></li>
 <li><a href="https://www.korea.kr/briefing/pressReleaseView.do?newsId=156786264&pageIndex=1">
   <strong>2026년 4분기 가축동향조사 결과 보도자료</strong>
   <span>2026.12.20</span><span>국가데이터처</span></a></li>
 <li><a href="https://www.korea.kr/briefing/pressReleaseView.do?newsId=156700001&pageIndex=1">
   <strong>돼지 관련 오래된 보도자료</strong>
   <span>2026.11.01</span><span>농촌진흥청</span></a></li>
 <li><a href="https://www.korea.kr/briefing/pressReleaseView.do?newsId=156700002&pageIndex=1">
   <strong>국방부 돼지 사육 부대 견학</strong>
   <span>2026.12.20</span><span>국방부</span></a></li>
</ul>
<div class="paging"><a href="#pageLink">1</a></div>
</body></html>
"""

BODY = ("농촌진흥청 국립축산과학원은 겨울철 돼지 사육 단계별 관리 요령을 안내했다. "
        "분만사는 25~27도, 자돈사는 22~25도를 유지하고 물 공급 장치가 얼지 않게 점검해야 한다. ") * 3

VIEW_HTML = f"""
<html><head><title>겨울철 돼지 건강, 사육 단계별 온도·물 공급부터 챙기세요 - 보도자료 | 브리핑룸 | 대한민국 정책브리핑</title></head>
<body><a href="#main">본문 바로가기</a><p>이 누리집은 대한민국 공식 전자정부 누리집입니다.</p>
<header><a>정책브리핑</a><a>브리핑룸</a></header>
<main><ul><li><a>홈</a></li><li><a>브리핑룸</a></li><li><a>보도자료</a></li></ul>
<header class="article_head"><h1>겨울철 돼지 건강, 사육 단계별 온도·물 공급부터 챙기세요</h1>
<div><span>2026.12.19</span><a href="/news/ministryNewsList.do?repCode=B00006">농촌진흥청<span class="blind">부처별 뉴스 이동</span></a></div></header>
<div><button>본문듣기 설정 열기</button><p>본문 듣기를 종료하였습니다.</p> 가 가 가 가 가 <a href="javascript:void(0);">목록</a></div>
<dl><dt>첨부파일</dt><dd><ul>
 <li><a href="/common/download.do?fileId=1"><img alt="한글파일">10-4_겨울철_돼지_건강_사육_단계별_관리(축산원).hwpx</a><a>바로보기</a></li>
 <li><a href="/common/download.do?fileId=2"><img alt="PDF파일">10-4_겨울철_돼지_건강_사육_단계별_관리(축산원).pdf</a><a>바로보기</a></li>
</ul></dd></dl>
<div class="view_cont"><p class="0"><span style="font-size:14pt">농촌진흥청</span><span>(</span><span>청장 이승돈</span><span>)은 겨울철 돼지 관리 요령을 안내했다고 밝혔다.</span></p><p>{BODY}</p><p></p><p>문의: 국립축산과학원 양돈과</p>
<p>“이 자료는 농촌진흥청의 보도자료를 전재하여 제공함을 알려드립니다.”</p></div>
<div><a href="https://www.kogl.or.kr/info/license.do"><img alt="공공누리 공공저작물 자유이용허락 1유형 출처표시"></a>
<span>이 자료는 <strong>텍스트에 한하여 공공누리 제1유형(출처표시)의 조건</strong>에 따라 이용할 수 있습니다.</span></div>
<div><a>다음 기사</a><strong>농업·산림·해양·관광 분야 치유정책 공유</strong></div>
<div><h3>사실은 이렇습니다</h3><a><span>국가데이터처</span><strong>보도 관련 설명자료</strong></a></div></main>
<footer>© Ministry of Culture, Sports and Tourism . All rights reserved</footer></body></html>
"""

# 첨부파일만 있고 공공누리 표시가 없는 실제 페이지 형태 (농식품부 구제역, 2026-12-20)
VIEW_NO_KOGL = """
<html><body><main><h1>역학농장에 대한 선제적인 예찰 검사에서 구제역이 추가 확인되어 방역관리 강화</h1>
<div><span>2026.12.20</span><a>농림축산식품부</a></div>
<dl><dt>첨부파일</dt><dd><p><a>(방역정책국-구제역방역과) 역학농장에 대한 선제적인 예찰 검사에서 구제역이 추가 확인되어 방역관리 강화(12. 20. 배포 시).hwpx</a></p></dd></dl>
<iframe src="/common/docViewer.do"></iframe>
<p>“이 자료는 농림축산식품부의 보도자료를 전재하여 제공함을 알려드립니다.”</p>
<p>공공누리가 부착되지 않은 자료는 담당자와 협의한 후에 사용하여 주시기 바랍니다.</p>
</main></body></html>
"""


class KoreaListTest(unittest.TestCase):
    def test_parse(self):
        items = pc.parse_korea_list(LIST_HTML)
        ids = [i["news_id"] for i in items]
        self.assertEqual(ids[:4], ["156794649", "156794076", "156790188", "156786264"])
        first = items[0]
        self.assertTrue(first["title"].startswith("역학농장에 대한 선제적인 예찰"))
        self.assertEqual(first["date"], date(2026, 12, 20))
        self.assertEqual(first["agency"], "농림축산식품부")
        self.assertEqual(items[1]["agency"], "질병관리청")  # 허용 목록 밖 → fetch 단계에서 제외

    def test_fetch_filters_and_order(self):
        got = pc.fetch_korea_press(today=date(2026, 12, 21), fetch=lambda url: LIST_HTML)
        titles = [g["title"] for g in got]
        self.assertTrue(titles[0].startswith("2026년 4분기 가축동향조사"))  # 가축동향 먼저
        self.assertIn("겨울철 돼지 건강, 사육 단계별 온도·물 공급부터 챙기세요", titles)
        self.assertFalse(any("인수공통감염병" in t for t in titles))     # 키워드 없음
        self.assertFalse(any("오래된" in t for t in titles))              # 기간 밖
        self.assertFalse(any("국방부" in t for t in titles))              # 허용 기관 아님
        self.assertEqual(len(got), 3)
        self.assertTrue(got[0]["url"].endswith("newsId=156786264"))

    def test_search_words_each_fetched(self):
        urls = []
        pc.fetch_korea_press(today=date(2026, 12, 21), fetch=lambda u: urls.append(u) or LIST_HTML)
        self.assertEqual(len(urls), len(pc.KOREA_SEARCH_WORDS))
        self.assertIn("startDate=2026-12-18", urls[0])
        self.assertIn("srchWord=%EB%8F%BC%EC%A7%80", urls[0])


class KoreaViewTest(unittest.TestCase):
    def test_extract(self):
        v = pc.extract_korea_view(VIEW_HTML, "겨울철 돼지 건강, 사육 단계별 온도·물 공급부터 챙기세요")
        self.assertTrue(v["kogl1"])
        self.assertEqual(v["agency"], "농촌진흥청")
        self.assertIn("분만사는 25~27도", v["body"])
        self.assertNotIn("공공누리", v["body"])
        self.assertNotIn("이전글", v["body"])
        self.assertNotIn("hwpx", v["body"])
        self.assertNotIn("전재하여", v["body"])
        self.assertNotIn("목록", v["body"])
        self.assertTrue(v["body"].startswith("농촌진흥청(청장 이승돈)은 겨울철 돼지 관리 요령을"))
        self.assertGreater(len(v["body"]), 200)

    def test_live_shape_without_kogl(self):
        v = pc.extract_korea_view(VIEW_NO_KOGL, "역학농장에 대한 선제적인 예찰 검사에서 구제역이 추가 확인되어 방역관리 강화")
        self.assertFalse(v["kogl1"])
        self.assertEqual(v["agency"], "농림축산식품부")

    def test_kogl_other_type_rejected(self):
        h = VIEW_HTML.replace("제1유형(출처표시)", "제4유형(출처표시+상업적이용금지+변경금지)")
        self.assertFalse(pc.extract_korea_view(h, "겨울철 돼지 건강")["kogl1"])

    def _fake_ai(self, md):
        def call(system_prompt, user_msg, max_tokens=0, retry=1):
            self.prompts.append(system_prompt)
            return {"text": md, "input_tokens": 10, "output_tokens": 10}
        return call

    def test_generate_article(self):
        self.prompts = []
        md = ("# 🐷 겨울철 돼지 사육 온도 관리\n**부제목**: 농진청 안내\n\n"
              "농촌진흥청(농진청)은 ~라고 밝혔다.\n\n## 1. 가\n내용\n## 2. 나\n내용\n## 3. 다\n내용\n"
              "## 4. 라\n내용\n## 5. 마\n내용\n> 📌 **한 줄 요약**: 요약\n---\n자료: 농촌진흥청 보도자료")
        orig_call, orig_val = pc.ag.call_openrouter_api, pc.ag.validate_article
        pc.ag.call_openrouter_api = self._fake_ai(md)
        pc.ag.validate_article = lambda a: {"passed": True, "issues": []}
        try:
            item = {"title": "겨울철 돼지 건강, 사육 단계별 온도·물 공급부터 챙기세요",
                    "url": "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156790188",
                    "source": None, "pub_date": "2026-12-19"}
            fetched = []
            art = pc.generate_korea_article(item, fetch=lambda u: fetched.append(u) or VIEW_HTML)
            self.assertEqual(fetched, ["https://m.korea.kr/briefing/pressReleaseView.do?newsId=156790188"])
            self.assertIsNotNone(art)
            self.assertTrue(art["validation"]["passed"])
            self.assertEqual(art["source_titles"][0],
                             "농촌진흥청 보도자료: 겨울철 돼지 건강, 사육 단계별 온도·물 공급부터 챙기세요")
            self.assertEqual(art["source_urls"], [item["url"]])
            self.assertIn("정부(농촌진흥청) 보도자료", self.prompts[0])
            self.assertIn("자료: 농촌진흥청 보도자료(정책브리핑, 공공누리 제1유형)", self.prompts[0])

            # 기관명이 기사에 없으면 검수 실패로 표시
            pc.ag.call_openrouter_api = self._fake_ai(md.replace("농촌진흥청(농진청)은", "정부는").replace("자료: 농촌진흥청", "자료:").replace("농진청 안내", "정부 안내"))
            art2 = pc.generate_korea_article(dict(item), max_retries=0, fetch=lambda u: VIEW_HTML)
            self.assertFalse(art2["validation"]["passed"])
        finally:
            pc.ag.call_openrouter_api, pc.ag.validate_article = orig_call, orig_val

    def test_no_kogl_no_article(self):
        h = VIEW_HTML.replace("제1유형(출처표시)", "제3유형(출처표시+변경금지)")
        item = {"title": "겨울철 돼지 건강", "url": "u", "source": "농촌진흥청"}
        self.assertIsNone(pc.generate_korea_article(item, fetch=lambda u: h))


class MafraPromptTest(unittest.TestCase):
    def test_mafra_prompt_unchanged_shape(self):
        p = pc.PRESS_SYSTEM_PROMPT
        self.assertIn("정부(농림축산식품부) 보도자료 1건", p)
        self.assertIn("자료: 농림축산식품부 보도자료(공공누리 제1유형)", p)
        self.assertNotIn("누리집 메뉴", p)


class WeeklyTest(unittest.TestCase):
    def setUp(self):
        def d(m, dd):
            return date(2026, m, dd)
        self.prices = {
            d(12, 7): {"대표가격": 5500, "탕박": 5450}, d(12, 8): {"대표가격": 5520, "탕박": 5470},
            d(12, 9): {"대표가격": 5480, "탕박": 5430}, d(12, 10): {"대표가격": 5500, "탕박": 5450},
            d(12, 11): {"대표가격": 5500, "탕박": 5450},
            d(12, 14): {"대표가격": 5600, "탕박": 5550}, d(12, 15): {"대표가격": 5620, "탕박": 5570},
            d(12, 16): {"대표가격": 5580, "탕박": 5530}, d(12, 17): {"대표가격": 5560, "탕박": 5510},
            d(12, 18): {"대표가격": 5640, "탕박": 5590},
            d(12, 21): {"대표가격": 5616, "탕박": 5566},
        }

    def test_build(self):
        a = pc.build_weekly_price_article(self.prices, today=date(2026, 12, 22))
        self.assertEqual(a["slug"], "dongga-week-20261214")
        self.assertIn("평균 5,600원/kg", a["title"])
        self.assertIn("+100원", a["title"])          # 전주 평균 5,500
        self.assertIn("12/18(금) 5,640원", a["body_markdown"])
        self.assertNotIn("12/21", a["body_markdown"])  # 이번 주는 빠짐
        self.assertTrue(a["validation"]["passed"])

    def test_not_enough_days(self):
        few = {k: v for k, v in self.prices.items() if k.day in (7, 8, 14, 15)}
        self.assertIsNone(pc.build_weekly_price_article(few, today=date(2026, 12, 22)))


STOCK_XML = """<response><header><resultCode>00</resultCode><resultMsg>NORMAL SERVICE.</resultMsg></header>
<body><items><item><standYm>{ym}</standYm><judgeKindNm>돼지</judgeKindNm><judgeKind>4304</judgeKind>
<totStock>{tot}</totStock><unit>톤</unit></item></items></body></response>"""

PRICE_XML = """<response><header><resultCode>00</resultCode><resultMsg>NORMAL SERVICE.</resultMsg></header>
<body><items>
<item><judgeKind>4304</judgeKind><judgeKindNm>돼지</judgeKindNm><itemNm>삼겹살</itemNm><itemCd>4304x</itemCd><grdNm>-</grdNm><unit>100g</unit><ntslPrc>{p1}</ntslPrc></item>
<item><judgeKind>4304</judgeKind><judgeKindNm>돼지</judgeKindNm><itemNm>목심</itemNm><itemCd>4304y</itemCd><grdNm>-</grdNm><unit>100g</unit><ntslPrc>{p2}</ntslPrc></item>
</items></body></response>"""

EMPTY_XML = """<response><header><resultCode>00</resultCode><resultMsg>NORMAL SERVICE.</resultMsg></header><body><items></items></body></response>"""


class MonthlyTest(unittest.TestCase):
    def setUp(self):
        os.environ["EKAPE_API_KEY"] = "TESTKEY"

    def fake(self, url):
        if "consumerPriceMonth" in url:
            if "standYm=202611" in url:
                return PRICE_XML.format(p1="2,850", p2="2,610")
            if "standYm=202610" in url:
                return PRICE_XML.format(p1="2,800", p2="2,650")
        if "LPStock" in url:
            if "standMm=11" in url:
                return STOCK_XML.format(ym="202611", tot="45,123")
            if "standMm=10" in url:
                return STOCK_XML.format(ym="202610", tot="44,000")
        return EMPTY_XML

    def test_build(self):
        cur = pc.fetch_pork_consumer_month("202611", fetch=self.fake)
        prev = pc.fetch_pork_consumer_month("202610", fetch=self.fake)
        st = pc.fetch_pork_stock(2026, 11, fetch=self.fake)
        pst = pc.fetch_pork_stock(2026, 10, fetch=self.fake)
        self.assertEqual(cur[0], {"item": "삼겹살", "grade": "-", "price": 2850, "unit": "100g"})
        self.assertEqual(st, {"total": 45123, "unit": "톤"})
        a = pc.build_monthly_pork_article(2026, 11, cur, prev, st, pst)
        md = a["body_markdown"]
        self.assertEqual(a["slug"], "pork-monthly-202611")
        self.assertIn("삼겹살: 2,850원/100g (전월 2,800원 대비 +50원)", md)
        self.assertIn("목심: 2,610원/100g (전월 2,650원 대비 -40원)", md)
        self.assertIn("11월 돼지고기 재고: 45,123톤 (전월 44,000톤 대비 +1,123톤)", md)

    def test_latest_stock_label(self):
        # 11월 기사인데 재고는 9월까지만 공개된 경우
        def fake(url):
            if "consumerPriceMonth" in url and "standYm=202611" in url:
                return PRICE_XML.format(p1="2,795", p2="2,610")
            if "LPStock" in url and "standMm=09" in url:
                return STOCK_XML.format(ym="202609", tot="16,213.6")
            if "LPStock" in url and "standMm=08" in url:
                return STOCK_XML.format(ym="202608", tot="16,000")
            return EMPTY_XML
        latest = pc.fetch_latest_pork_stock(2026, 11, fetch=fake)
        self.assertEqual(latest[:2], (2026, 9))
        st = dict(latest[2], year=2026, month=9)
        pst = pc.fetch_pork_stock(2026, 8, fetch=fake)
        cur = pc.fetch_pork_consumer_month("202611", fetch=fake)
        a = pc.build_monthly_pork_article(2026, 11, cur, [], st, pst)
        md = a["body_markdown"]
        self.assertIn("돼지고기 재고 (9월 최신): 16,213.6톤 (전월 16,000톤 대비 +213.6톤)", md)
        self.assertIn("재고 (9월 최신)", md)
        self.assertNotIn("11월 돼지고기 재고", md)
        self.assertIsNone(pc.fetch_latest_pork_stock(2025, 1, max_back=2, fetch=lambda u: EMPTY_XML))

    def test_real_units(self):
        cur = [{"item": "삼겹살", "grade": "00", "price": 2795, "unit": "원/100g"}]
        a = pc.build_monthly_pork_article(2026, 11, cur, [], {"total": 16213.6, "unit": "ton", "year": 2026, "month": 9}, None)
        md = a["body_markdown"]
        self.assertIn("- 삼겹살: 2,795원/100g", md)
        self.assertIn("돼지고기 재고 (9월 최신): 16,213.6톤", md)

    def test_empty(self):
        self.assertEqual(pc.fetch_pork_consumer_month("202501", fetch=self.fake), [])
        self.assertIsNone(pc.fetch_pork_stock(2025, 1, fetch=self.fake))
        self.assertIsNone(pc.build_monthly_pork_article(2025, 1, [], [], None, None))

    def test_error_code_raises(self):
        bad = "<response><header><resultCode>30</resultCode><resultMsg>SERVICE KEY IS NOT REGISTERED</resultMsg></header></response>"
        with self.assertRaises(RuntimeError):
            pc.fetch_pork_stock(2026, 11, fetch=lambda u: bad)


class TitleKeyTest(unittest.TestCase):
    def test_key(self):
        self.assertEqual(pc._title_key('농식품부, "돼지 방역 강화 대책" 시행'), "돼지 방역 강화 대책")
        self.assertEqual(pc._title_key("겨울철 돼지 건강, 사육 단계별 온도·물 공급부터 챙기세요"),
                         "겨울철 돼지 건강, 사육 단계별 온도·물 공급부터 챙기세요"[:40])


if __name__ == "__main__":
    unittest.main()
