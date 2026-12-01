"""보조 집계: (1) 월별주차현황으로 분석 달(7월)의 연중 위치, (2) 주차장 혼잡도 정보의 요일·구역별 기록.

입력  data/raw/15131671/15131671_1.csv (월별주차현황), data/raw/15164156/15164156_1.csv (주차장 혼잡도 정보)
출력  analysis/out/monthly_rank.csv, analysis/out/congestion_dow.csv, analysis/out/congestion_zone.csv
주의  월별주차현황은 입출차 기록 수와 집계 기준이 달라 월 사이 상대 비교에만 쓴다.
      혼잡도 정보는 '등록시간'을 시각으로 쓸 수 없어 날짜·구역 단위로만 집계한다. 기록이 있는 날만 대상이다.
실행  python analysis/aux_context.py
"""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis" / "out"

def read(path):
    for enc in ("utf-8-sig", "cp949"):
        try:
            return pd.read_csv(path, encoding=enc)
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"cannot read {path}")

m = read(ROOT / "data" / "raw" / "15131671" / "15131671_1.csv")
m = m[m["주차장소"] == "올림픽공원"].copy()
m["month"] = m["월"].str.replace("월", "").astype(int)
rows = []
for year, g in m.groupby("연도"):
    rank = g["주차대수"].rank(ascending=False)
    july = g[g["month"] == 7].iloc[0]
    rows.append({"year": year, "july": int(july["주차대수"]), "year_mean": round(g["주차대수"].mean()),
                 "july_pct_of_mean": round(july["주차대수"] / g["주차대수"].mean() * 100, 1),
                 "july_rank_of_12": int(rank[july.name]),
                 "top_month": int(g.loc[g["주차대수"].idxmax(), "month"])})
monthly = pd.DataFrame(rows)
monthly.to_csv(OUT / "monthly_rank.csv", index=False, encoding="utf-8-sig")
print(monthly.to_string(index=False))

c = read(ROOT / "data" / "raw" / "15164156" / "15164156_1.csv")
c["date"] = pd.to_datetime(c["등록일"])
c["dow"] = c["date"].dt.dayofweek.map(dict(enumerate("월화수목금토일")))
full_days = c[c["혼잡도"] == "만차"].drop_duplicates("date")
dow = pd.DataFrame({"days_recorded": c.drop_duplicates("date")["dow"].value_counts(),
                    "days_with_full": full_days["dow"].value_counts()}).fillna(0).astype(int).reindex(list("월화수목금토일")).fillna(0).astype(int)
dow.to_csv(OUT / "congestion_dow.csv", encoding="utf-8-sig")
zone = c.groupby("주차구역")["혼잡도"].value_counts().unstack(fill_value=0).sort_values("만차", ascending=False)
zone.to_csv(OUT / "congestion_zone.csv", encoding="utf-8-sig")
print(f"기간 {c['date'].min().date()} ~ {c['date'].max().date()}, 기록 {len(c)}행, 기록일 {c['date'].nunique()}일")
print(dow.T.to_string())
wk = int(dow.loc[["토", "일"], "days_with_full"].sum())
print(f"만차 기록일 {len(full_days)}일 중 토·일 {wk}일")
print(zone.head(4).to_string())
