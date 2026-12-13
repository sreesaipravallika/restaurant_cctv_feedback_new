import pandas as pd
import plotly.express as px

from config import PERIODS, SAMPLE_SECONDS, ALERT_MINUTES

PERIOD_NAMES = ["All day"] + list(PERIODS.keys())
MIN_VISIT_MIN = 10  # shorter stops are ignored for "no food" checks


def period_of(clock):
    for name, (a, b) in PERIODS.items():
        if a <= clock < b:
            return name
    return "Break"


def load_data(folder="."):
    tl = pd.read_csv(f"{folder}/table_timeline.csv", parse_dates=["time"])
    ses = pd.read_csv(f"{folder}/person_sessions.csv", parse_dates=["sat_at", "left_at"])
    try:
        orders = pd.read_csv(f"{folder}/orders.csv", parse_dates=["time"])
    except FileNotFoundError:
        orders = pd.DataFrame({"time": pd.to_datetime([]), "table": [], "item": []})
    try:
        kot = pd.read_csv(f"{folder}/kot.csv")
    except FileNotFoundError:
        kot = pd.DataFrame({"kot_id": [], "table": [], "items": [],
                            "order_time": [], "ready_time": [], "served_time": []})
    for c in ["order_time", "ready_time", "served_time"]:
        kot[c] = pd.to_datetime(kot[c])

    tl["period"] = tl["time"].dt.strftime("%H:%M").map(period_of)
    ses["period"] = ses["sat_at"].dt.strftime("%H:%M").map(period_of)
    ses["minutes"] = (ses["seconds"] / 60).round(1)
    orders["period"] = orders["time"].dt.strftime("%H:%M").map(period_of)
    kot["period"] = kot["order_time"].dt.strftime("%H:%M").map(period_of)
    return tl, ses, orders, kot


def by_period(df, period):
    if period == "All day":
        return df
    return df[df["period"] == period]


# ---------- Case 1: visits per table ----------
def table_visits(tl):
    cols = ["table", "sat_at", "left_at", "minutes", "max_people",
            "dining_minutes", "had_food", "period"]
    out = []
    for t, g in tl.sort_values("time").groupby("table"):
        occ = g["people"] > 0
        run = (occ != occ.shift()).cumsum()
        for _, r in g[occ].groupby(run[occ]):
            start = r["time"].iloc[0]
            end = r["time"].iloc[-1] + pd.Timedelta(seconds=SAMPLE_SECONDS)
            minutes = (end - start).total_seconds() / 60
            if minutes < MIN_VISIT_MIN:
                continue
            out.append({
                "table": int(t),
                "sat_at": start,
                "left_at": end,
                "minutes": round(minutes, 1),
                "max_people": int(r["people"].max()),
                "dining_minutes": round((r["status"] == "dining").sum() * SAMPLE_SECONDS / 60, 1),
                "had_food": bool((r["dishware"] > 0).any()),
            })
    v = pd.DataFrame(out, columns=cols[:-1])
    v["period"] = v["sat_at"].dt.strftime("%H:%M").map(period_of) if len(v) else []
    return v[cols]


def session_table(ses, period):
    d = by_period(ses, period)
    return d[["person_id", "table", "sat_at", "left_at", "minutes", "moved_tables"]] \
        .sort_values("sat_at")


# ---------- Case 2 and 3: food orders ----------
def orders_by_table(orders, period):
    d = by_period(orders, period)
    rows = []
    for t, g in d.groupby("table"):
        counts = g["item"].value_counts()
        rows.append({
            "table": int(t),
            "items ordered": ", ".join(f"{i} x{c}" for i, c in counts.items()),
            "total items": int(counts.sum()),
        })
    return pd.DataFrame(rows, columns=["table", "items ordered", "total items"])


def item_report(orders, period):
    d = by_period(orders, period)
    rows = []
    for item, g in d.groupby("item"):
        counts = g.groupby("table").size()
        rows.append({
            "item name": item,
            "tables": ", ".join(str(int(t)) for t in sorted(counts.index)),
            "multiple times": ", ".join(f"T{int(t)}: {c}x"
                                        for t, c in sorted(counts.items()) if c > 1),
            "total orders": int(counts.sum()),
        })
    rep = pd.DataFrame(rows, columns=["item name", "tables", "multiple times", "total orders"])
    return rep.sort_values("total orders", ascending=False) if len(rep) else rep


# ---------- Case 4: heatmap and peak summary ----------
def heatmap_fig(tl, period):
    d = by_period(tl, period).copy()
    if d.empty:
        return None
    d["slot"] = d["time"].dt.floor("30min").dt.strftime("%H:%M")
    heat = d.pivot_table(index="table", columns="slot", values="people",
                         aggfunc="mean").fillna(0).round(2)
    heat.index = [f"Table {t}" for t in heat.index]
    return px.imshow(heat, aspect="auto", color_continuous_scale="YlOrRd",
                     labels=dict(x="Time", y="Table", color="Avg people"))


def load_fig(tl, period):
    d = by_period(tl, period)
    if d.empty:
        return None
    total = d.groupby("time")["people"].sum()
    slot = total.groupby(total.index.floor("30min")).mean().round(1)
    return px.bar(x=slot.index.strftime("%H:%M"), y=slot.values,
                  labels={"x": "Time", "y": "Avg people seated"})


def peak_summary(tl, period):
    d = by_period(tl, period)
    if d.empty:
        return ["No data for this period."]

    total = d.groupby("time")["people"].sum()
    slot = total.groupby(total.index.floor("30min")).mean()

    def span(s):
        return f"{s:%I:%M %p} to {(s + pd.Timedelta(minutes=30)):%I:%M %p}"

    peak = slot.idxmax()
    lines = [f"Busiest half-hour: {span(peak)}, with about {slot.max():.0f} people seated on average."]

    if period == "All day":
        loads = d[d["period"] != "Break"].groupby(["period", "time"])["people"] \
            .sum().groupby("period").mean()
        if len(loads):
            lines.append(f"Busiest meal period: {loads.idxmax()}. Quietest: {loads.idxmin()}.")
    else:
        quiet = slot.idxmin()
        lines.append(f"Quietest half-hour in {period}: {span(quiet)}, about {slot.min():.0f} people.")

    mins = d.groupby("table")["people"].apply(lambda s: (s > 0).sum() * SAMPLE_SECONDS / 60)
    lines.append(f"Table {mins.idxmax()} was occupied the longest ({mins.max():.0f} min) "
                 f"and Table {mins.idxmin()} the least ({mins.min():.0f} min).")

    v = by_period(table_visits(tl), period)
    if len(v):
        nf = v[~v["had_food"]]
        pct = 100 * len(nf) / len(v)
        tables = sorted(nf["table"].unique())
        lines.append(f"{len(nf)} of {len(v)} table visits ({pct:.0f}%) had no food detected"
                     + (f", at tables {', '.join(map(str, tables))}." if tables else "."))
    return lines


# ---------- KOT: kitchen time, service time and delay alerts ----------
KOT_COLS = ["kot_id", "table", "items", "ordered_at", "ready_at", "kot_served_at",
            "camera_seen_at", "served_at", "left_at", "prep_min", "service_min",
            "wait_min", "alert_at", "stage", "status", "no_camera_proof", "period"]
TIME_COLS = ["ordered_at", "ready_at", "kot_served_at", "camera_seen_at",
             "served_at", "left_at", "alert_at"]
NAN = float("nan")


def kot_timeline(tl, kot, visits=None, limit=ALERT_MINUTES):
    """One row per KOT: kitchen time, ready-to-table time, total wait and the
    stage (Kitchen or Service) that caused a delay."""
    if visits is None:
        visits = table_visits(tl)
    by_table = {t: g for t, g in tl.groupby("table")}
    rows = []

    for _, k in kot.iterrows():
        t = int(k["table"])
        g = by_table.get(t)
        if g is None:
            continue
        ordered = k["order_time"]
        ready = k["ready_time"]

        v = visits[(visits["table"] == t) & (visits["sat_at"] <= ordered)
                   & (visits["left_at"] >= ordered)]
        end = v["left_at"].max() if len(v) else ordered + pd.Timedelta(minutes=90)

        # camera check: first time dishes appear on this table after the order
        seen = g[(g["time"] >= ordered) & (g["time"] <= end) & (g["dishware"] > 0)]
        cam = seen["time"].min() if len(seen) else pd.NaT

        cands = [x for x in (k["served_time"], cam) if pd.notna(x)]
        served = min(cands) if cands else pd.NaT

        prep = (ready - ordered).total_seconds() / 60 if pd.notna(ready) else NAN
        svc = max(0.0, (served - ready).total_seconds() / 60) \
            if pd.notna(served) and pd.notna(ready) else NAN
        wait = (served - ordered).total_seconds() / 60 if pd.notna(served) else NAN

        if pd.notna(served):
            alerted = wait >= limit
        else:
            alerted = (end - ordered).total_seconds() / 60 >= limit
        alert_at = ordered + pd.Timedelta(minutes=limit) if alerted else pd.NaT

        if alerted:
            stage = "Kitchen" if (pd.isna(ready) or ready > alert_at) else "Service"
            status = f"Delayed: {stage.lower()}"
        else:
            stage = ""
            status = "Not served" if pd.isna(served) else "On time"

        rows.append({
            "kot_id": k["kot_id"], "table": t, "items": k["items"],
            "ordered_at": ordered, "ready_at": ready,
            "kot_served_at": k["served_time"], "camera_seen_at": cam,
            "served_at": served, "left_at": end,
            "prep_min": prep, "service_min": svc, "wait_min": wait,
            "alert_at": alert_at, "stage": stage, "status": status,
            "no_camera_proof": bool(pd.notna(k["served_time"]) and pd.isna(cam)),
            "period": None,
        })

    df = pd.DataFrame(rows, columns=KOT_COLS)
    for c in TIME_COLS:
        df[c] = pd.to_datetime(df[c])
    df["period"] = df["ordered_at"].dt.strftime("%H:%M").map(period_of)
    return df


def live_alerts(delays, now, limit=ALERT_MINUTES):
    """Orders still waiting for food at time 'now' for at least 'limit' minutes."""
    if delays.empty:
        return delays.iloc[0:0].assign(waiting_min=0.0, stage_now="")
    now = pd.Timestamp(now)
    d = delays[(delays["ordered_at"] <= now) & (delays["left_at"] >= now)].copy()
    d = d[d["served_at"].isna() | (d["served_at"] > now)]
    d["waiting_min"] = (now - d["ordered_at"]).dt.total_seconds() / 60
    d["stage_now"] = (d["ready_at"].isna() | (d["ready_at"] > now)) \
        .map({True: "Kitchen", False: "Service"})
    return d[d["waiting_min"] >= limit].sort_values("waiting_min", ascending=False)


def stage_fig(delays):
    d = delays[delays["period"] != "Break"]
    if d.empty:
        return None
    g = d.groupby("period")[["prep_min", "service_min"]].mean().round(1)
    g = g.reindex([p for p in PERIODS if p in g.index])
    g = g.rename(columns={"prep_min": "Kitchen time", "service_min": "Ready to table"})
    return px.bar(g, x=g.index, y=["Kitchen time", "Ready to table"], barmode="group",
                  labels={"value": "Average minutes", "x": "Meal period", "variable": ""})


if __name__ == "__main__":
    tl, ses, orders, kot = load_data()
    d = kot_timeline(tl, kot)
    print(d["status"].value_counts())
    print(d[d["alert_at"].notna()][["kot_id", "table", "ordered_at", "alert_at", "stage"]]
          .head(8).to_string(index=False))
    for i, line in enumerate(peak_summary(tl, "All day"), 1):
        print(i, line)