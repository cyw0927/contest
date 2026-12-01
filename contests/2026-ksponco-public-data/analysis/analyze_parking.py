"""
K-Show Day 분석: 2024년 7월 올림픽공원 주차장(동2·남2·북2문) 입출차 기록으로
같은 요일의 공연일·비공연일(또는 KSPO DOME 공연 유무) 시간대별 입차·출차를 비교한다.

실행 (공모전 폴더에서):
    python analysis/analyze_parking.py

입력
    data/raw/15138735/15138735_1.csv   한국체육산업개발_올림픽공원 입출차 정보 (data.go.kr 15138735)
    data/manual/events_2024-07.csv     기관 홈페이지 공연/행사 일정에서 옮겨 적은 2024년 7월 대형 공연장 일정
    data/manual/upcoming_events.csv    기관 홈페이지에서 옮겨 적은 2026.12~2027.1 공연 일정
출력
    analysis/out/*.csv, analysis/out/*.png, web/data/analysis.json

원칙
    - 기록이 없는 시간대를 0대로 채우지 않는다(이 파일에서는 8~22시 빈 시간대가 없음을 점검해 기록).
    - 행 수(기록 수)와 관측 일수를 구분해 표시한다.
    - 공연 종료 시각이 없으므로 '종료 후' 분석은 하지 않는다.
    - 여러 공연장이 운영된 날의 흐름을 특정 공연 관객의 흐름으로 단정하지 않는다.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parents[1]
RAW = BASE / "data/raw/15138735/15138735_1.csv"
EVENTS = BASE / "data/manual/events_2024-07.csv"
UPCOMING = BASE / "data/manual/upcoming_events.csv"
OUT = BASE / "analysis/out"
WEB = BASE / "web/data"
DOW_KO = ["월", "화", "수", "목", "금", "토", "일"]


def load_records() -> pd.DataFrame:
    d = pd.read_csv(RAW, encoding="cp949", dtype=str)
    d.columns = ["entry_date", "entry_at", "exit_at"]
    d["entry"] = pd.to_datetime(d["entry_at"], format="%Y-%m-%d %H:%M", errors="coerce")
    d["exit"] = pd.to_datetime(d["exit_at"], format="%Y-%m-%d %H:%M", errors="coerce")
    return d


def quality(d: pd.DataFrame) -> dict:
    dur = (d["exit"] - d["entry"]).dt.total_seconds() / 60
    dup_mask = d.duplicated(["entry_at", "exit_at"], keep="first")
    hourly = d.groupby([d["entry"].dt.date, d["entry"].dt.hour]).size().unstack(fill_value=0)
    q = {
        "rows": int(len(d)),
        "columns": ["입차일", "입차일시", "출차일시"],
        "time_resolution": "분 단위(초 없음)",
        "missing_values": int(d[["entry_date", "entry_at", "exit_at"]].isna().sum().sum()),
        "unparseable_entry": int(d["entry"].isna().sum()),
        "unparseable_exit": int(d["exit"].isna().sum()),
        "entry_min": str(d["entry"].min()),
        "entry_max": str(d["entry"].max()),
        "exit_min": str(d["exit"].min()),
        "exit_max": str(d["exit"].max()),
        "observed_days": int(d["entry"].dt.date.nunique()),
        "entry_date_mismatch": int((pd.to_datetime(d["entry_date"]).dt.date != d["entry"].dt.date).sum()),
        "exact_duplicate_rows": int(dup_mask.sum()),
        "negative_duration": int((dur < 0).sum()),
        "zero_duration": int((dur == 0).sum()),
        "over_24h": int((dur > 1440).sum()),
        "duration_median_min": float(dur.median()),
        "empty_hour_cells_08_22": int((hourly.loc[:, 8:22] == 0).sum().sum()),
        "daily_rows_min": int(d["entry"].dt.date.value_counts().min()),
        "daily_rows_max": int(d["entry"].dt.date.value_counts().max()),
        "notes": [
            "차량 식별자·주차구역 컬럼이 없어 같은 차량의 중복 기록인지 판별할 수 없다. "
            "입차·출차 시각이 분 단위까지 같은 행은 중복 후보로 세고, 제거 전/후 결과를 모두 확인한다.",
            "6월 말에 들어와 7월에 나간 차량은 파일에 없으므로 7월 1일 새벽 출차는 과소 집계된다.",
            "출차일시는 2024-08-18까지 있으나 출차 비교는 7월 날짜만 사용한다.",
        ],
    }
    q["exact_duplicate_share"] = round(q["exact_duplicate_rows"] / q["rows"], 4)
    q["short_stay_le10_share"] = round(float((dur <= 10).mean()), 4)
    q["duplicate_share_among_short_stay"] = round(float(dup_mask[dur <= 10].mean()), 4)
    return q


def hourly_table(d: pd.DataFrame, mode: str = "all") -> pd.DataFrame:
    """mode: all(전체 기록) | dedup(입·출차 시각이 같은 행 1건만) | stay10(체류 10분 초과만)"""
    if mode == "dedup":
        d = d.drop_duplicates(["entry_at", "exit_at"])
    elif mode == "stay10":
        d = d[(d["exit"] - d["entry"]).dt.total_seconds() > 600]
    ent = d.groupby([d["entry"].dt.date.rename("date"), d["entry"].dt.hour.rename("hour")]).size().rename("entries")
    ex = d[d["exit"].dt.month == 7]
    ext = ex.groupby([ex["exit"].dt.date.rename("date"), ex["exit"].dt.hour.rename("hour")]).size().rename("exits")
    t = pd.concat([ent, ext], axis=1).reset_index()
    # 기록이 있는 날짜 x 0~23시 전체 격자. 이 데이터는 하루 단위 원본 기록이므로
    # 기록된 날짜 안에서 해당 시간대 기록 0건은 '그 시간 입차 기록 없음'이다(누락 판단은 quality에서 별도 점검).
    days = sorted(d["entry"].dt.date.unique())
    grid = pd.MultiIndex.from_product([days, range(24)], names=["date", "hour"]).to_frame(index=False)
    t = grid.merge(t, on=["date", "hour"], how="left").fillna({"entries": 0, "exits": 0})
    t[["entries", "exits"]] = t[["entries", "exits"]].astype(int)
    t["date"] = pd.to_datetime(t["date"])
    t["dow"] = t["date"].dt.dayofweek.map(lambda i: DOW_KO[i])
    t["exits_partial"] = t["date"].eq(pd.Timestamp("2024-07-01"))  # 6월 입차 차량 미포함
    return t


def classify_days(events: pd.DataFrame) -> pd.DataFrame:
    days = pd.DataFrame({"date": pd.date_range("2024-07-01", "2024-07-31")})
    ev = events.copy()
    ev["date"] = pd.to_datetime(ev["date"])
    g = ev.groupby("date").agg(
        venues=("venue", lambda s: " + ".join(sorted(set(s)))),
        starts=("start_time", lambda s: ", ".join(f"{v} {t}" for v, t in zip(ev.loc[s.index, "venue"], s))),
        titles=("title", lambda s: " / ".join(f"{v}: {t}" for v, t in zip(ev.loc[s.index, "venue"], s))),
    ).reset_index()
    days = days.merge(g, on="date", how="left")
    days["dow"] = days["date"].dt.dayofweek.map(lambda i: DOW_KO[i])
    days["large_show"] = days["venues"].notna()
    days["kspo_dome"] = days["venues"].fillna("").str.contains("KSPO DOME")
    days["multi_venue"] = days["venues"].fillna("").str.contains(r"\+")
    return days


def compare(t: pd.DataFrame, target: list[str], base: list[str], label: str) -> pd.DataFrame:
    tt = t[t["date"].isin(pd.to_datetime(target))]
    bb = t[t["date"].isin(pd.to_datetime(base))]
    rows = []
    for h in range(24):
        a = tt[tt["hour"] == h]
        b = bb[bb["hour"] == h]
        rows.append({
            "comparison": label, "hour": h,
            "target_days": len(a), "base_days": len(b),
            "target_entries_mean": round(a["entries"].mean(), 1),
            "target_entries_min": int(a["entries"].min()), "target_entries_max": int(a["entries"].max()),
            "base_entries_mean": round(b["entries"].mean(), 1),
            "base_entries_min": int(b["entries"].min()), "base_entries_max": int(b["entries"].max()),
            "target_exits_mean": round(a["exits"].mean(), 1),
            "target_exits_min": int(a["exits"].min()), "target_exits_max": int(a["exits"].max()),
            "base_exits_mean": round(b["exits"].mean(), 1),
            "base_exits_min": int(b["exits"].min()), "base_exits_max": int(b["exits"].max()),
        })
    c = pd.DataFrame(rows)
    c["entries_diff"] = (c["target_entries_mean"] - c["base_entries_mean"]).round(1)
    c["exits_diff"] = (c["target_exits_mean"] - c["base_exits_mean"]).round(1)
    return c


def summarize(c: pd.DataFrame, window=(12, 24)) -> dict:
    w = c[(c["hour"] >= window[0]) & (c["hour"] < window[1])]
    pe = w.loc[w["target_entries_mean"].idxmax()]
    px = w.loc[w["target_exits_mean"].idxmax()]
    de = w.loc[w["entries_diff"].idxmax()]
    dx = w.loc[w["exits_diff"].idxmax()]
    return {
        "target_entry_peak_hour": int(pe["hour"]), "target_entry_peak": float(pe["target_entries_mean"]),
        "base_at_target_entry_peak": float(pe["base_entries_mean"]),
        "target_exit_peak_hour": int(px["hour"]), "target_exit_peak": float(px["target_exits_mean"]),
        "base_at_target_exit_peak": float(px["base_exits_mean"]),
        "max_entry_excess_hour": int(de["hour"]), "max_entry_excess": float(de["entries_diff"]),
        "max_exit_excess_hour": int(dx["hour"]), "max_exit_excess": float(dx["exits_diff"]),
        "window": f"{window[0]}~{window[1]}시",
        # 한 시간대 최댓값은 기준일 공연 시작 시각에 따라 이동할 수 있으므로 구간 합계도 함께 본다
        "entries_excess_sum_12_19": round(float(c[(c["hour"] >= 12) & (c["hour"] <= 19)]["entries_diff"].sum()), 1),
        "exits_excess_sum_17_23": round(float(c[(c["hour"] >= 17) & (c["hour"] <= 23)]["exits_diff"].sum()), 1),
    }


def plot(comps: dict, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for f in ["Malgun Gothic", "AppleGothic", "NanumGothic", "Noto Sans CJK KR", "Noto Sans KR"]:
        if any(f == x.name for x in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = f
            break
    plt.rcParams["axes.unicode_minus"] = False
    keys = list(comps)
    fig, axes = plt.subplots(len(keys), 2, figsize=(12, 3.8 * len(keys)), sharex=True, squeeze=False)
    for r, k in enumerate(keys):
        c, meta = comps[k]
        for j, (col, name) in enumerate([("entries", "입차"), ("exits", "출차")]):
            ax = axes[r][j]
            h = c["hour"]
            ax.fill_between(h, c[f"base_{col}_min"], c[f"base_{col}_max"], step="mid", color="#9aa5b1", alpha=.35, linewidth=0)
            ax.step(h, c[f"base_{col}_mean"], where="mid", color="#52606d", lw=1.6, label=f"{meta['base_label']} 평균 (n={meta['base_n']}일, 음영=최소~최대)")
            if meta["target_n"] > 1:
                ax.fill_between(h, c[f"target_{col}_min"], c[f"target_{col}_max"], step="mid", color="#e8590c", alpha=.18, linewidth=0)
            ax.step(h, c[f"target_{col}_mean"], where="mid", color="#d9480f", lw=2.2, label=f"{meta['target_label']} {'평균' if meta['target_n']>1 else ''} (n={meta['target_n']}일)")
            ax.set_title(meta["title"] + "\n" + f"시간대별 {name} 기록 수", fontsize=10, loc="left")
            ax.set_xticks(range(0, 24, 2))
            ax.set_xlim(-0.5, 23.5)
            ax.grid(axis="y", alpha=.3)
            ax.set_ylabel("기록 수(대)")
            if j == 0:
                ax.legend(fontsize=8, loc="upper left", frameon=False)
    for ax in axes[-1]:
        ax.set_xlabel("시각(시)")
    fig.suptitle("올림픽공원 동2·남2·북2문 주차구역 입출차 기록, 2024년 7월 (과거 기록 비교이며 예측이 아님)", fontsize=12, y=1.0)
    fig.text(0.01, -0.01, "출처: 한국체육산업개발_올림픽공원 입출차 정보(data.go.kr 15138735, 2024-07-01~31, 215,528건) · 공연 일정: 올림픽공원 홈페이지 공연/행사 일정. "
             "차량 기록이며 관객 수·대기시간이 아님.", fontsize=8, color="#52606d")
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WEB.mkdir(parents=True, exist_ok=True)
    d = load_records()
    q = quality(d)
    events = pd.read_csv(EVENTS)
    days = classify_days(events)
    t = hourly_table(d, "all")
    td = hourly_table(d, "dedup")
    ts = hourly_table(d, "stay10")
    t.to_csv(OUT / "hourly_by_day.csv", index=False, encoding="utf-8-sig")
    dd = d.assign(stay_min=(d["exit"] - d["entry"]).dt.total_seconds() / 60, date=d["entry"].dt.strftime("%Y-%m-%d"), hour=d["entry"].dt.hour)
    ss = dd.groupby(["date", "hour"]).agg(entries=("stay_min", "size"), short_le10_share=("stay_min", lambda x: round(float((x <= 10).mean()), 3))).reset_index()
    ss.to_csv(OUT / "short_stay_by_day_hour.csv", index=False, encoding="utf-8-sig")
    days.to_csv(OUT / "day_labels.csv", index=False, encoding="utf-8-sig")

    def ds(mask):
        return [x.strftime("%Y-%m-%d") for x in days.loc[mask, "date"]]

    fri_show = ds((days.dow == "금") & days.large_show)
    fri_base = ds((days.dow == "금") & ~days.large_show)
    sat_dome = ds((days.dow == "토") & days.kspo_dome)
    sat_nodome = ds((days.dow == "토") & ~days.kspo_dome)
    sun_dome = ds((days.dow == "일") & days.kspo_dome)
    sun_nodome = ds((days.dow == "일") & ~days.kspo_dome)
    weekday_base = ds(days.dow.isin(["월", "화", "수", "목"]) & ~days.large_show)

    specs = {
        "fri": dict(target=fri_show, base=fri_base, title="금요일: KSPO DOME 공연일 vs 공연 없는 금요일",
                    target_label="KSPO DOME 공연 금요일", base_label="대형 공연 없는 금요일",
                    condition="같은 요일(금) · 대형 공연일 vs 대형 공연 없는 날(소공연장 상시 공연은 양쪽 모두 있음)", clean=True),
        "sat": dict(target=sat_dome, base=sat_nodome, title="토요일: KSPO DOME 공연 유무 (기준일도 다른 공연장 공연)",
                    target_label="KSPO DOME 공연 토요일", base_label="KSPO DOME 공연 없는 토요일",
                    condition="같은 요일(토) · KSPO DOME 유무. 비공연 토요일이 없어 공연일 vs 비공연일 비교 불가", clean=False),
        "sun": dict(target=sun_dome, base=sun_nodome, title="일요일: KSPO DOME 공연 유무 (기준일도 올림픽홀 공연)",
                    target_label="KSPO DOME 공연 일요일", base_label="KSPO DOME 공연 없는 일요일",
                    condition="같은 요일(일) · KSPO DOME 유무. 비공연 일요일이 없어 공연일 vs 비공연일 비교 불가", clean=False),
    }
    comps, result = {}, {}
    frames = []
    for k, s in specs.items():
        c = compare(t, s["target"], s["base"], k)
        cd = compare(td, s["target"], s["base"], k + "_dedup")
        cs = compare(ts, s["target"], s["base"], k + "_stay10")
        frames += [c, cd, cs]
        meta = {**s, "target_n": len(s["target"]), "base_n": len(s["base"])}
        comps[k] = (c, meta)
        summ, summ_d, summ_s = summarize(c), summarize(cd), summarize(cs)
        result[k] = {
            **{x: meta[x] for x in ["title", "target_label", "base_label", "condition", "clean", "target", "base", "target_n", "base_n"]},
            "target_days_detail": days[days.date.isin(pd.to_datetime(s["target"]))][["date", "venues", "starts"]].assign(date=lambda x: x.date.dt.strftime("%Y-%m-%d")).to_dict("records"),
            "base_days_detail": days[days.date.isin(pd.to_datetime(s["base"]))][["date", "venues", "starts"]].fillna("").assign(date=lambda x: x.date.dt.strftime("%Y-%m-%d")).to_dict("records"),
            "summary": summ, "summary_dedup": summ_d, "summary_stay10": summ_s,
            "robust_entry_excess_hour": len({summ["max_entry_excess_hour"], summ_d["max_entry_excess_hour"], summ_s["max_entry_excess_hour"]}) == 1,
            "robust_exit_excess_hour": len({summ["max_exit_excess_hour"], summ_d["max_exit_excess_hour"], summ_s["max_exit_excess_hour"]}) == 1,
            "hourly": c[["hour", "target_entries_mean", "target_entries_min", "target_entries_max", "base_entries_mean", "base_entries_min", "base_entries_max",
                         "target_exits_mean", "target_exits_min", "target_exits_max", "base_exits_mean", "base_exits_min", "base_exits_max", "entries_diff", "exits_diff"]].to_dict("records"),
        }
    pd.concat(frames).to_csv(OUT / "comparison_hourly.csv", index=False, encoding="utf-8-sig")
    plot(comps, OUT / "fig_showday_vs_base.png")
    plot({"fri": comps["fri"]}, OUT / "fig_friday.png")  # 기획서용(같은 요일 공연일 vs 비공연일)

    # 평일(월~목) 대형 공연 기록 없음 → 앱에서 '비교 기록 부족' 안내에 사용
    weekday_shows = ds(days.dow.isin(["월", "화", "수", "목"]) & days.large_show)

    up = pd.read_csv(UPCOMING)
    shows = []
    for _, r in up.iterrows():
        for part in str(r["times_as_posted"]).split("|"):
            date, rest = part.split("(", 1)
            dow, tm = rest.split(")")
            shows.append({"date": date.strip(), "dow": dow, "start": tm.strip(), "venue": r["venue"], "title": r["title"],
                          "url": f"https://www.ksponco.or.kr/olympicpark/eventInfo/eventInfoView.es?evtSeq={r['evtSeq']}&mid=a20301010100"})

    payload = {
        "generated_by": "analysis/analyze_parking.py",
        "source": {
            "name": "한국체육산업개발주식회사_올림픽공원 입출차 정보",
            "url": "https://www.data.go.kr/data/15138735/fileData.do",
            "scope": "올림픽공원 주차장 동2문·남2문·북2문 주차구역 (포털 데이터 설명 기준)",
            "period": "2024-07-01 ~ 2024-07-31 (입차 기준)",
            "file_basis_date": "2024-07-31", "portal_modified": "2026-09-21", "downloaded": "2026-12-01",
        },
        "events_source": {
            "name": "올림픽공원 홈페이지 공연/행사 일정 (웹페이지, 개방 데이터 아님)",
            "url": "https://www.ksponco.or.kr/olympicpark/eventInfo/eventInfoList?mid=a20301010100",
            "checked": "2026-12-01",
        },
        "quality": q,
        "day_labels": days.assign(date=days.date.dt.strftime("%Y-%m-%d")).fillna("").to_dict("records"),
        "comparisons": result,
        "weekday_base_days": weekday_base,
        "weekday_large_show_days": weekday_shows,
        "upcoming_shows": shows,
    }
    (WEB / "analysis.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    (OUT / "quality.json").write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in result.items():
        print(k, v["target"], "vs", v["base"])
        print("  ", v["summary"])
        print("   dedup", v["summary_dedup"])
        print("   stay10", v["summary_stay10"])
        print("   robust entry/exit:", v["robust_entry_excess_hour"], v["robust_exit_excess_hour"])
    print("quality", {k: q[k] for k in ["rows", "observed_days", "exact_duplicate_rows", "empty_hour_cells_08_22"]})


if __name__ == "__main__":
    main()
