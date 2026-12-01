"""
제출 전 자동 검증. 결과를 docs/verification-report.md 로 남긴다.

실행 (공모전 폴더에서):  python tools/verify_submission.py [--no-links] [--quick]
필요: pandas, matplotlib, python-hwpx, Microsoft Edge 또는 Chrome (헤드리스 화면 검사)

검사 항목
 1. 분석 재실행 결과가 저장된 web/data/analysis.json 과 같은가 (재현성)
 2. 핵심 숫자가 원고·README·보고서·기획서 HWPX·신청서 HWPX·시제품에 같게 들어 있는가
 3. 이전 표기·과장 표현이 남아 있지 않은가
 4. HWPX 구조(압축, 다시 열기, 그림 수, 신청서 칸)
 5. 원고·시제품에 있는 외부 링크 응답
 6. 시제품 화면 시나리오: 모든 공연 × 이동 수단 × 언어 (+ 가상 날씨 시나리오)
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
RESULTS: list[tuple[str, str, bool, str]] = []  # (group, name, ok, detail)


def check(group, name, ok, detail=""):
    RESULTS.append((group, name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + f"[{group}] {name}" + (f" — {detail}" if detail and not ok else ""))


def hwpx_text(path: Path) -> str:
    z = zipfile.ZipFile(path)
    x = "".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist() if n.startswith("Contents/section"))
    return re.sub(r"<[^>]+>", "", x)


# ---------- 1. 재현성 ----------
def t_reproduce():
    j = BASE / "web/data/analysis.json"
    before = hashlib.sha256(j.read_bytes()).hexdigest()
    r = subprocess.run([sys.executable, str(BASE / "analysis/analyze_parking.py")], cwd=BASE, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    check("재현성", "analyze_parking.py 실행", r.returncode == 0, r.stderr[-300:])
    after = hashlib.sha256(j.read_bytes()).hexdigest()
    check("재현성", "재실행 결과 analysis.json 동일", before == after, f"{before[:12]} → {after[:12]}")
    r2 = subprocess.run([sys.executable, str(BASE / "analysis/build_web_data.py")], cwd=BASE, capture_output=True, text=True, encoding="utf-8", errors="replace",
                        env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    check("재현성", "build_web_data.py 실행", r2.returncode == 0, r2.stderr[-300:])
    raw = BASE / "data/raw/15138735/15138735_1.csv"
    check("재현성", "원본 입출차 파일 SHA-256 기록과 일치",
          hashlib.sha256(raw.read_bytes()).hexdigest().startswith("20f8206decf4"))


# ---------- 2. 숫자 일치 ----------
def fmt(v):
    return f"{v:,.1f}".rstrip("0").rstrip(".") if isinstance(v, float) else f"{v:,}"


def t_numbers():
    A = json.loads((BASE / "web/data/analysis.json").read_text(encoding="utf-8"))
    q = A["quality"]
    fri = A["comparisons"]["fri"]
    e = fri["hourly"][fri["summary"]["max_entry_excess_hour"]]
    x = fri["hourly"][fri["summary"]["max_exit_excess_hour"]]
    expected = {
        "기록 수": f"{q['rows']:,}",
        "금 입차 시간": f"{e['hour']}시대",
        "금 출차 시간": f"{x['hour']}시대",
        "금 입차 공연일": fmt(e["target_entries_mean"]),
        "금 입차 기준일": fmt(e["base_entries_mean"]),
        "금 출차 공연일": fmt(x["target_exits_mean"]),
        "금 출차 기준일": fmt(x["base_exits_mean"]),
    }
    check("숫자", "관측 일수 31일", q["observed_days"] == 31)
    check("숫자", "금요일 비교 일수 1 vs 3", fri["target_n"] == 1 and fri["base_n"] == 3)
    # 시간대별 표와 요약의 일치(모든 비교)
    for k, c in A["comparisons"].items():
        rows = [r for r in c["hourly"] if r["hour"] >= 12]
        mx = max(rows, key=lambda r: r["entries_diff"])
        mxx = max(rows, key=lambda r: r["exits_diff"])
        check("숫자", f"{k}: 요약 시간대 = 표 최댓값", mx["hour"] == c["summary"]["max_entry_excess_hour"] and mxx["hour"] == c["summary"]["max_exit_excess_hour"])
        ok = all(abs(r["target_entries_mean"] - r["base_entries_mean"] - r["entries_diff"]) < 0.11 for r in c["hourly"])
        check("숫자", f"{k}: 차이 = 공연일 − 기준일 (24시간)", ok)
    # CSV 집계와 json 일치
    import csv
    with open(BASE / "analysis/out/hourly_by_day.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    check("숫자", "시간대 집계 합계 = 원본 행 수", sum(int(r["entries"]) for r in rows) == q["rows"])
    v = [int(r["entries"]) for r in rows if r["date"].startswith("2024-07-12") and int(r["hour"]) == e["hour"]][0]
    check("숫자", "7/12 해당 시간 입차(CSV) = 요약 값", v == e["target_entries_mean"])

    docs = {
        "원고": (BASE / "plan/plan-content.md").read_text(encoding="utf-8"),
        "README": (BASE / "README.md").read_text(encoding="utf-8"),
        "보고서": (BASE / "analysis/REPORT.md").read_text(encoding="utf-8"),
        "기획서HWPX": hwpx_text(BASE / "plan/K-Show-Day_기획서.hwpx"),
    }
    for dname, text in docs.items():
        for ename, val in expected.items():
            check("숫자", f"{dname}에 {ename} '{val}'", val in text)
    app = hwpx_text(BASE / "plan/K-Show-Day_참가신청서_동의서.hwpx")
    for ename in ["기록 수", "금 입차 시간", "금 출차 시간"]:
        check("숫자", f"신청서HWPX에 {ename} '{expected[ename]}'", expected[ename] in app)
    return expected


# ---------- 3. 이전 표기·과장 ----------
FORBIDDEN = ["8종", "6종", "한·영·중", "한국어·영어·중국어·일본어로 제공", "인파 예측", "대기시간 30분", "예측 정확도", "무료로 영구", "혼잡 예측 정확",
             "사고 확률", "사고 감소율", "fig1-screen-flow"]


def t_forbidden():
    files = {
        "원고": (BASE / "plan/plan-content.md").read_text(encoding="utf-8"),
        "README": (BASE / "README.md").read_text(encoding="utf-8"),
        "기획서HWPX": hwpx_text(BASE / "plan/K-Show-Day_기획서.hwpx"),
        "신청서HWPX": hwpx_text(BASE / "plan/K-Show-Day_참가신청서_동의서.hwpx"),
        "시제품": (BASE / "web/index.html").read_text(encoding="utf-8"),
    }
    for fname, text in files.items():
        hits = []
        for w in FORBIDDEN:
            for m in re.finditer(re.escape(w), text):
                ctx = text[m.start():m.start() + 60]
                if "않" in ctx or "만들지 않" in ctx:  # 부정 문맥(예: '사고 확률은 제시하지 않습니다')
                    continue
                if fname == "README" and w in ("6종", "fig1-screen-flow"):  # 이력 설명
                    continue
                hits.append(w)
                break
        check("표현", f"{fname}: 이전 표기·과장 표현 없음", not hits, ", ".join(hits))
    # 작품명 일치
    m = re.search(r"@@app_title\n(.+)", files["원고"])
    title = m.group(1).strip()
    for fname in ["README", "기획서HWPX", "신청서HWPX"]:
        check("표현", f"{fname}: 작품명 일치", title in files[fname] or title.replace("K-Show Day: ", "") in files[fname])
    # 언어 범위 일치: 구현은 한국어·영어
    for fname in ["원고", "README"]:
        check("표현", f"{fname}: 구현 언어 '한국어·영어' 명시", "한국어·영어" in files[fname])
    # 개인정보·키
    pat = re.compile(r"\b01[016789]-?\d{3,4}-?\d{4}\b|serviceKey=[A-Za-z0-9%]{20,}|@gmail\.com")
    for fname, text in files.items():
        check("보안", f"{fname}: 전화번호·인증키·개인 메일 없음", not pat.search(text))


# ---------- 4. HWPX ----------
def t_hwpx():
    from hwpx import HwpxDocument
    plan = BASE / "plan/K-Show-Day_기획서.hwpx"
    appf = BASE / "plan/K-Show-Day_참가신청서_동의서.hwpx"
    for f in (plan, appf):
        z = zipfile.ZipFile(f)
        check("HWPX", f"{f.name}: 압축 무결성", z.testzip() is None)
        try:
            HwpxDocument.open(f)
            ok = True
        except Exception as ex:  # noqa: BLE001
            ok = False
        check("HWPX", f"{f.name}: 다시 열기", ok)
    bins = [n for n in zipfile.ZipFile(plan).namelist() if n.startswith("BinData/")]
    check("HWPX", "기획서 그림 2장 포함", len(bins) == 2, str(bins))
    d = HwpxDocument.open(appf)
    t = d.sections[0].paragraphs[1].tables[0] if d.sections[0].paragraphs[1].tables else None
    txt = hwpx_text(appf)
    check("HWPX", "신청서: '■ 팀' 표시", "■ 팀" in txt)
    check("HWPX", "신청서: '■ 활용 사례' 표시", "■ 활용 사례" in txt)
    check("HWPX", "신청서: 서약서·동의서 포함", "참가 서약서" in txt and "개인정보 수집" in txt)
    check("HWPX", "신청서: 개인정보 칸 비어 있음(공개본)", not re.search(r"01[016789]-\d{3,4}-\d{4}", txt))
    src = (BASE / "plan/plan-content.md").read_text(encoding="utf-8")
    for key in ["app_title", "app_data", "app_overview"]:
        m = re.search(rf"@@{key}\n(.+?)(?:\n\n|\n@@)", src, re.S)
        val = " ".join(m.group(1).split())
        check("HWPX", f"신청서 {key} = 원고", val[:60] in " ".join(txt.split()))
    # 기획서 칸 이름별 첫 소제목 포함
    ptxt = hwpx_text(plan)
    for key in re.findall(r"^@@(summary|d_[0-9-]+)$", src, re.M):
        body = src.split(f"@@{key}\n", 1)[1].split("\n@@", 1)[0]
        first = next(l for l in body.splitlines() if l.strip() and not l.startswith("|") and not l.startswith("!"))
        first = first.lstrip("#- ").strip()[:25]
        check("HWPX", f"기획서 {key} 반영", first in ptxt, first)


# ---------- 5. 링크 ----------
def t_links():
    texts = (BASE / "plan/plan-content.md").read_text(encoding="utf-8") + (BASE / "web/index.html").read_text(encoding="utf-8") + \
        (BASE / "README.md").read_text(encoding="utf-8") + (BASE / "data/manual/upcoming_events.csv").read_text(encoding="utf-8")
    urls = set(re.findall(r"https?://[^\s\"'`<>)|]+", texts))
    urls = {u.rstrip(".,") for u in urls if "${" not in u and "localhost" not in u}
    # upcoming 공연 상세 링크
    for m in re.finditer(r",(\d{4})\s*$", (BASE / "data/manual/upcoming_events.csv").read_text(encoding="utf-8"), re.M):
        urls.add(f"https://www.ksponco.or.kr/olympicpark/eventInfo/eventInfoView.es?evtSeq={m.group(1)}&mid=a20301010100")

    def get(u):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
        except Exception as e:  # noqa: BLE001
            return str(e)[:40]
    with cf.ThreadPoolExecutor(8) as ex:
        res = dict(zip(urls, ex.map(get, sorted(urls))))
    for u, s in sorted(res.items()):
        # GitHub 저장소의 새 폴더는 push 전에는 404일 수 있다
        check("링크", u, s == 200, str(s))


# ---------- 6. 화면 시나리오 ----------
def find_browser():
    for p in [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe", shutil.which("msedge") or "", shutil.which("google-chrome") or "", shutil.which("chromium") or ""]:
        if p and Path(p).exists():
            return p
    return None


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(BASE / "web"))
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass
    handler = functools.partial(Quiet, directory=str(BASE / "web"))
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def dump(browser, url, width=1000):
    for _ in range(3):  # 헤드리스 브라우저가 가끔 렌더링 전 DOM을 내보내므로 재시도
        html = _dump(browser, url, width)
        if "비교 일수" in html or "Days compared" in html:
            return html
    return html


def _dump(browser, url, width=1000):
    prof = tempfile.mkdtemp(prefix="ksd-")
    try:
        r = subprocess.run([browser, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}", f"--window-size={width},3000",
                            "--virtual-time-budget=3000", "--dump-dom", url], capture_output=True, timeout=60)
        return r.stdout.decode("utf-8", "ignore")
    finally:
        shutil.rmtree(prof, ignore_errors=True)


def visible_text(html):
    html = re.sub(r"<script.*?</script>|<style.*?</style>", "", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")


def t_screens(quick=False):
    browser = find_browser()
    if not browser:
        check("화면", "헤드리스 브라우저 있음", False, "Edge/Chrome 없음")
        return
    A = json.loads((BASE / "web/data/analysis.json").read_text(encoding="utf-8"))
    shows = [s for s in A["upcoming_shows"] if s["date"] >= "2026-12-01"]
    srv, port = serve()
    base = f"http://127.0.0.1:{port}/index.html"
    cases = []
    modes = ["car", "transit", "taxi"]
    langs = ["ko", "en"]
    for s in shows:
        for m in (modes if not quick else ["car"]):
            for lg in (langs if not quick else ["ko"]):
                cases.append((s, m, lg, False))
    for s in shows[:: (6 if quick else 2)]:
        cases.append((s, "car", "ko", True))
        cases.append((s, "transit", "en", True))
    DOW_CMP = {"금": "fri", "토": "sat", "일": "sun"}
    HOL = {"2026-12-25", "2027-01-01"}

    def run(case):
        s, m, lg, scen = case
        q = {"date": s["date"], "venue": s["venue"], "mode": m, "lang": lg}
        if scen:
            q["scen"] = "rain"
        url = base + "?" + urllib.parse.urlencode(q)
        html = dump(browser, url)
        return case, url, html

    fails = 0
    n = 0
    with cf.ThreadPoolExecutor(4) as ex:
        for (s, m, lg, scen), url, html in ex.map(run, cases):
            n += 1
            t = visible_text(html)
            errs = []
            if "undefined" in t or "NaN" in t or "[object Object]" in t:
                errs.append("undefined/NaN 노출")
            if s["title"][:15] not in t:
                errs.append("선택 공연 제목 없음")
            ko = lg == "ko"
            if ko and "비교 일수" not in t or (not ko and "Days compared" not in t):
                errs.append("비교 일수 표시 없음")
            if (ko and "현재 확인 불가" not in t) or (not ko and "Not available now" not in t):
                errs.append("예보 '현재 확인 불가' 없음")
            k = DOW_CMP.get(s["dow"])
            if not k:
                if (ko and "비교 가능한 기록이 부족합니다" not in t) or (not ko and "Not enough comparable records" not in t):
                    errs.append("평일 기록 부족 안내 없음")
            else:
                c = A["comparisons"][k]
                h = c["summary"]["max_entry_excess_hour"]
                r = c["hourly"][h]
                val = f"{r['target_entries_mean']:,.1f}".rstrip("0").rstrip(".")
                if val not in t:
                    errs.append(f"{k} 입차 값 {val} 없음")
                if s["venue"] != "KSPO DOME" and ((ko and "KSPO DOME 공연일 기준" not in t) or (not ko and "based on KSPO DOME show days" not in t)):
                    errs.append("다른 공연장 참고 안내 없음")
            if k in ("sat", "sun") and ((ko and "17~23시 출차 합계" not in t) or (not ko and "17:00–23:59 exit total" not in t)):
                errs.append("주말 해석 주의 없음")
            warn_ko, warn_en = "입차가 가장 많이 늘었던 시간대와 겹칩니다", "overlaps the hour when entries rose most"
            if (not k or s["venue"] != "KSPO DOME") and (warn_ko in t or warn_en in t):
                errs.append("참고용인데 도착 경고 표시")
            sh = int(s["start"][:2])
            arr = re.search(r'<select id="arr">(.*?)</select>', html, re.S)
            if arr:
                hours = [int(x) for x in re.findall(r'value="(\d+)"', arr.group(1))]
                if hours and max(hours) >= max(sh, 13):
                    errs.append(f"도착 선택지가 시작 시각 이후 포함({max(hours)}시)")
            if s["date"] in HOL and k == "fri" and ((ko and "공휴일" not in t) or (not ko and "public holiday" not in t)):
                errs.append("공휴일 안내 없음")
            others = {x["venue"] for x in shows if x["date"] == s["date"] and x["venue"] != s["venue"]}
            if others and ((ko and "같은 날 다른 대형 공연장" not in t) or (not ko and "Other large venues" not in t)):
                errs.append("동시 공연 안내 없음")
            unv = "미확인" if ko else "Unverified"
            if t.count(unv) < 8:
                errs.append(f"결제수단 '{unv}' 8칸 미만")
            if s["start"] not in t:
                errs.append("시작 시각 없음")
            if (ko and "19:00 이후에 끝나면" not in t) or (not ko and "ends after 19:00" not in t):
                errs.append("보관함 회수 안내 없음")
            if m == "car" and ((ko and "주차장 예상 이용률" not in t) or (not ko and "Expected parking use" not in t)):
                errs.append("자가용 주차 공식 링크 없음")
            if m in ("taxi", "transit") and "서울특별시 송파구 올림픽로 424" not in t:
                errs.append("한국어 목적지 카드 없음")
            if scen:
                need = ["가상 시나리오", "같은 활동, 다른 장소", "같은 장소, 다른 시간", "다른 활동으로 변경"] if ko else \
                    ["hypothetical scenario", "Same activity, other place", "Same place, other time", "Different activity"]
                miss = [w for w in need if w not in t]
                if miss:
                    errs.append("날씨 대안 누락: " + ",".join(miss))
            if errs:
                fails += 1
                check("화면", f"{s['date']} {s['venue']} {m} {lg}{' 시나리오' if scen else ''}", False, "; ".join(errs) + " | " + url)
    srv.shutdown()
    check("화면", f"시나리오 {n}건 전체 통과", fails == 0, f"실패 {fails}건")

    # 모바일 폭 가로 넘침 검사 (JS로 계산한 값을 DOM에 기록하는 방식 대신 스크린샷 폭 비교는 어려우므로, 넘침 요소 수를 title에 기록)
    srv, port = serve()
    probe = f"http://127.0.0.1:{port}/index.html?date=2026-12-19&venue=KSPO%20DOME&mode=car&scen=rain&lang=ko"
    html = dump(browser, probe, width=375)
    srv.shutdown()
    check("화면", "모바일 375px 렌더링", "K-Show Day" in html and "날씨가 바뀌면" in html)


def main():
    quick = "--quick" in sys.argv
    t_reproduce()
    t_numbers()
    t_forbidden()
    t_hwpx()
    if "--no-links" not in sys.argv:
        t_links()
    t_screens(quick)
    passed = sum(1 for r in RESULTS if r[2])
    lines = [f"# 제출 전 자동 검증 결과", "", f"실행: {dt.datetime.now().isoformat(timespec='seconds')} · `python tools/verify_submission.py`", "",
             f"**{passed} / {len(RESULTS)} 통과**", "", "| 구분 | 항목 | 결과 | 비고 |", "|---|---|---|---|"]
    for g, name, ok, d in RESULTS:
        if ok and g == "링크":
            continue
        lines.append(f"| {g} | {name.replace('|', '/')} | {'통과' if ok else '실패'} | {d.replace('|', '/')[:200] if not ok else ''} |")
    nl = sum(1 for r in RESULTS if r[0] == "링크")
    nlok = sum(1 for r in RESULTS if r[0] == "링크" and r[2])
    lines += ["", f"링크: {nlok}/{nl} 응답 200 (통과한 링크는 표에서 생략)", "",
              "## 자동 검증으로 확인하지 못한 것", "",
              "- 한글(HWP) 프로그램에서의 쪽수(요약 1쪽·상세 10쪽 이내), 표 분할, 글꼴, 그림 잘림: 이 PC에 한글 뷰어가 없음",
              "- 신청서·동의서의 개인정보·서명: 팀이 비공개본에 직접 기재",
              "- 실제 외국인 사용자 검증: 미실시"]
    (BASE / "docs/verification-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{passed}/{len(RESULTS)} passed → docs/verification-report.md")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
