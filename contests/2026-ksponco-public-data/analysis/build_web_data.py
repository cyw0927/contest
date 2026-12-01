"""
웹 시제품(web/index.html)이 설치 없이 file:// 로도 열리도록 분석 결과와 FAQ를 JS 파일로 감싼다.

실행 (공모전 폴더에서, analyze_parking.py 다음에):
    python analysis/build_web_data.py
입력: web/data/analysis.json, data/raw/15089962/15089962_1.csv (자주 묻는 질문정보)
출력: web/data/data.js
"""
import csv
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
analysis = json.loads((BASE / "web/data/analysis.json").read_text(encoding="utf-8"))

FAQ_KEYS = ["주차", "분실", "공연", "휠체어"]
rows = []
with open(BASE / "data/raw/15089962/15089962_1.csv", encoding="cp949", newline="") as f:
    for r in csv.DictReader(f):
        title = (r.get("제목") or "").strip()
        if any(k in title for k in FAQ_KEYS) and not any(x in title for x in ["소음", "화장실"]):
            rows.append({
                "id": r.get("일련번호", "").strip(),
                "category": (r.get("카테고리") or "").strip(),
                "q": title,
                "a": (r.get("내용") or "").strip(),
                "registered": (r.get("등록일") or "").strip(),
            })

faq = {
    "source": {"name": "한국체육산업개발주식회사_자주 묻는 질문정보", "url": "https://www.data.go.kr/data/15089962/fileData.do",
               "file_basis_date": "2026-08-19", "downloaded": "2026-12-01", "rows_total": 49},
    "items": rows,
}
js = "window.KSD_ANALYSIS = " + json.dumps(analysis, ensure_ascii=False) + ";\nwindow.KSD_FAQ = " + json.dumps(faq, ensure_ascii=False) + ";\n"
(BASE / "web/data/data.js").write_text(js, encoding="utf-8")
print("faq items:", len(rows), [r["q"] for r in rows])
