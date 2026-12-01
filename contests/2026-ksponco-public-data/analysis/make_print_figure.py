"""기획서 인쇄용 그림 2: (위) 금요일 공연일 vs 공연 없는 금요일, (아래) KSPO DOME 공연 7일을 시작 시각 기준으로 정렬.

입력  analysis/out/hourly_by_day.csv, data/manual/events_2024-07.csv
출력  analysis/out/fig_print.png
A4 본문 폭(약 160mm)으로 줄여도 글자가 읽히도록 글꼴을 키웠다. 과거 기록이며 예측이 아니다.
실행  python analysis/make_print_figure.py
"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
for cand in ["Malgun Gothic", "Noto Sans CJK KR", "Noto Sans KR", "NanumGothic", "AppleGothic"]:
    if any(f.name == cand for f in font_manager.fontManager.ttflist):
        plt.rcParams["font.family"] = cand
        break
plt.rcParams.update({"font.size": 15, "axes.unicode_minus": False})

h = pd.read_csv(ROOT / "analysis" / "out" / "hourly_by_day.csv")
ev = pd.read_csv(ROOT / "data" / "manual" / "events_2024-07.csv")
OR, GR = "#D9480F", "#495057"

def series(date, col):
    return h[h["date"] == date].set_index("hour")[col].reindex(range(24)).fillna(0)

fig, ax = plt.subplots(2, 2, figsize=(14, 8.2), gridspec_kw={"height_ratios": [1.15, 1]})
show, base = "2024-07-12", ["2024-07-05", "2024-07-19", "2024-07-26"]
for j, (col, name, peak) in enumerate([("entries", "입차", 17), ("exits", "출차", 22)]):
    a = ax[0][j]
    b = pd.concat([series(d, col) for d in base], axis=1)
    hrs = list(range(12, 24))
    a.fill_between(hrs, b.min(axis=1)[hrs], b.max(axis=1)[hrs], step="mid", color=GR, alpha=0.18, lw=0)
    a.step(hrs, b.mean(axis=1)[hrs], where="mid", color=GR, lw=2.5, label="대형 공연 없는 금요일 (3일 평균)")
    s = series(show, col)
    a.step(hrs, s[hrs], where="mid", color=OR, lw=3.5, label="KSPO DOME 공연 금요일 (1일, 19시 시작)")
    a.axvline(19, color="#868e96", ls=":", lw=1.5)
    a.text(19.08, 0.04, "공연 시작", transform=a.get_xaxis_transform(), color="#495057", fontsize=13)
    sv, bv = s[peak], b.mean(axis=1)[peak]
    tx = 19.6 if j == 0 else 19.3
    a.annotate(f"{peak}시대 {name}\n{sv:.0f}건 vs {bv:.1f}건", xy=(peak + (0.5 if j == 0 else -0.5), sv), xytext=(tx, sv * (0.98 if j == 0 else 1.2)),
               fontsize=15, fontweight="bold", color=OR, va="center", arrowprops=dict(arrowstyle="-", color=OR, lw=1.5))
    a.set_title(f"금요일 시간대별 {name} 기록 수", loc="left", fontsize=17, fontweight="bold")
    a.set_xticks(range(12, 24, 2)); a.set_xticklabels([f"{x}시" for x in range(12, 24, 2)])
    a.set_ylim(0, max(s[hrs].max(), b.max(axis=1)[hrs].max()) * 1.5)
    a.grid(axis="y", alpha=0.3); a.spines[["top", "right"]].set_visible(False)
    if j == 0:
        a.legend(loc="upper left", frameon=False, fontsize=13, borderaxespad=0.2)

kd = ev[ev["venue"] == "KSPO DOME"]
for j, (col, name, band, lab) in enumerate([("entries", "입차", (-2.5, -0.5), "시작 1~2시간 전"),
                                           ("exits", "출차", (2.5, 3.5), "시작 3시간 뒤")]):
    a = ax[1][j]
    rel = range(-5, 6)
    rows = []
    for _, e in kd.iterrows():
        st = int(str(e["start_time"])[:2]); s = series(e["date"], col)
        vals = [s.get(st + r, float("nan")) if 0 <= st + r <= 23 else float("nan") for r in rel]
        rows.append(vals); a.plot(list(rel), vals, color=OR, lw=1.4, alpha=0.45)
    a.plot(list(rel), pd.DataFrame(rows).mean(), color=OR, lw=3.5, label="7일 평균")
    a.axvspan(*band, color=OR, alpha=0.10, lw=0)
    a.text(sum(band) / 2, 0.92, lab, transform=a.get_xaxis_transform(), ha="center", fontsize=14, fontweight="bold", color=OR)
    a.axvline(0, color="#868e96", ls=":", lw=1.5)
    a.set_title(f"KSPO DOME 공연 7일: 시작 시각 기준 {name} 기록 수", loc="left", fontsize=17, fontweight="bold")
    a.set_xticks(list(rel)); a.set_xticklabels([("시작" if r == 0 else f"{r:+d}") for r in rel])
    a.set_xlabel("공연 시작 시각으로부터의 시간(시간대 단위)", fontsize=13)
    a.set_ylim(0, pd.DataFrame(rows).max().max() * 1.2)
    a.grid(axis="y", alpha=0.3); a.spines[["top", "right"]].set_visible(False)
    if j == 0:
        a.legend(loc="upper right", frameon=False, fontsize=13)
fig.text(0.008, 0.006, "자료: 한국체육산업개발주식회사_올림픽공원 입출차 정보(2024-07, 215,528건) · 공연 일정: 올림픽공원 홈페이지. 차량 기록 수이며 관객 수·대기시간이 아님. 과거 기록 비교이며 예측이 아님.",
         fontsize=11.5, color="#495057")
fig.tight_layout(rect=(0, 0.03, 1, 1), h_pad=1.6)
fig.savefig(ROOT / "analysis" / "out" / "fig_print.png", dpi=130)
print("saved analysis/out/fig_print.png")
