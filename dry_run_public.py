"""
public_collector v1.1 확인용 (DB 쓰기·AI 호출 없음)
Cloud Shell 저장소 폴더에서:  python3 dry_run_public.py   (특정 글: python3 dry_run_public.py 156789004)
- 정책브리핑: 실제 목록을 읽어 양돈 후보와, 앞 3건의 기관·공공누리 1유형·본문 길이를 보여줌
- 축산물유통정보: EKAPE_API_KEY가 있으면 지난달 돼지고기 소비자가격·재고 응답을 보여줌
  (예: export EKAPE_API_KEY=$(gcloud secrets versions access latest --secret=EKAPE_API_KEY))
"""
import os
import sys
import types
from datetime import datetime

try:
    import sqlalchemy  # noqa: F401
except ImportError:
    fake = types.ModuleType("sqlalchemy")
    fake.text = lambda s: s
    sys.modules["sqlalchemy"] = fake

import public_collector as pc


def check_one(news_id):
    url = pc.KOREA_FETCH_URL.format(news_id)
    page = pc._fetch(url)
    lines = pc.html_to_lines(page)
    title = ""
    import re as _re
    for m in _re.finditer(r"<h1[^>]*>(.*?)</h1>", page, _re.S):
        t = pc._strip_tags(m.group(1))
        if len(t) > len(title) or title == "":
            title = t
    v = pc.extract_korea_view(page, title)
    print(f"  ▶ {news_id} {title[:60]}\n    기관: {v['agency']}  공공누리 1유형: {v['kogl1']}  본문 {len(v['body'])}자")
    print(f"    본문 앞부분: {v['body'][:300]!r}\n    본문 끝부분: {v['body'][-200:]!r}")


def main():
    if len(sys.argv) > 1:
        print("== 정책브리핑 상세 확인 ==")
        for nid in sys.argv[1:]:
            check_one(nid)
        return
    print("== 정책브리핑 후보 ==")
    items = pc.fetch_korea_press()
    if not items:
        print("  후보 0건 (목록 구조가 바뀌었거나 최근 3일 양돈 보도자료가 없음)")
    for it in items:
        print(f"  - [{it['source'] or '기관 미확인'}] {it['pub_date']} {it['title']}\n    {it['url']}")
    for it in items[:3]:
        nid = it["url"].split("newsId=")[-1]
        v = pc.extract_korea_view(pc._fetch(pc.KOREA_FETCH_URL.format(nid)), it["title"])
        print(f"\n  ▶ {it['title'][:50]}\n    기관: {it['source'] or v['agency']}  공공누리 1유형: {v['kogl1']}  "
              f"본문 {len(v['body'])}자\n    본문 앞부분: {v['body'][:200]!r}")

    print("\n== 축산물유통정보(돼지 4304) ==")
    if not os.getenv("EKAPE_API_KEY"):
        print("  EKAPE_API_KEY 없음 — 건너뜀")
        return
    now = datetime.now(pc.KST).date()
    y, m = pc._prev_month(now.year, now.month)
    for name, fn, args in [("소비자가격", pc.fetch_pork_consumer_month, (f"{y}{m:02d}",)),
                           ("재고", pc.fetch_pork_stock, (y, m))]:
        try:
            print(f"  {name} {y}-{m:02d}: {fn(*args)}")
        except Exception as e:
            print(f"  {name} 실패: {e}")


if __name__ == "__main__":
    main()
