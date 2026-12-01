"""보조 집계: KSPO DOME 공연일의 입차·출차 최다 시간대를 '공연 시작 시각 기준'으로 정렬한다.

입력  analysis/out/hourly_by_day.csv (analyze_parking.py 출력), data/manual/events_2024-07.csv
출력  analysis/out/start_relative.csv
정의  입차 최다: 12시대부터 시작 시각이 속한 시간대까지 중 입차 기록이 가장 많은 시간대
      출차 최다: 시작 다음 시간대부터 23시대까지 중 출차 기록이 가장 많은 시간대
과거 기록 정렬이며 예측이 아니다. 같은 날 다른 공연장 공연·공원 이용 차량이 섞여 있다.
실행  python analysis/start_relative.py
"""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
hourly = pd.read_csv(ROOT / "analysis" / "out" / "hourly_by_day.csv")
events = pd.read_csv(ROOT / "data" / "manual" / "events_2024-07.csv")
date_col, hour_col = hourly.columns[0], hourly.columns[1]
in_col = next(c for c in hourly.columns if "entr" in c.lower() or "입차" in c)
out_col = next(c for c in hourly.columns if "exit" in c.lower() or "출차" in c)

rows = []
for _, ev in events[events["venue"] == "KSPO DOME"].iterrows():
    start = int(str(ev["start_time"])[:2])
    day = hourly[hourly[date_col] == ev["date"]].set_index(hour_col)
    before = day.loc[12:start, in_col]
    after = day.loc[start + 1:23, out_col]
    rows.append({
        "date": ev["date"], "start_hour": start,
        "entry_peak_hour": int(before.idxmax()), "entry_peak_count": int(before.max()),
        "entry_peak_offset_h": int(before.idxmax()) - start,
        "exit_peak_hour": int(after.idxmax()), "exit_peak_count": int(after.max()),
        "exit_peak_offset_h": int(after.idxmax()) - start,
    })
out = pd.DataFrame(rows)
out.to_csv(ROOT / "analysis" / "out" / "start_relative.csv", index=False, encoding="utf-8-sig")
print(out.to_string(index=False))
n = len(out)
print(f"입차 최다가 시작 1~2시간 전: {out['entry_peak_offset_h'].isin([-1, -2]).sum()}/{n}일")
print(f"출차 최다가 시작 3시간 뒤: {(out['exit_peak_offset_h'] == 3).sum()}/{n}일, 2~4시간 뒤: {out['exit_peak_offset_h'].between(2, 4).sum()}/{n}일")
