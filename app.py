import base64
import os
from datetime import time as dtime

import pandas as pd
import plotly.express as px
import streamlit as st

import logic
from config import NUM_TABLES, PERIODS, ALERT_MINUTES

st.set_page_config(page_title="Restaurant Table Analytics", layout="wide")


def background_image():
    options = [("background.jpg", "jpeg"), ("background.jpeg", "jpeg"),
               ("background.png", "png")]
    for name, mime in options:
        if os.path.exists(name):
            with open(name, "rb") as img:
                b64 = base64.b64encode(img.read()).decode()
            return f'url("data:image/{mime};base64,{b64}") center / cover'
    return "linear-gradient(160deg, #1b1109, #2a1a0f)"   # used if no image is found


CSS = """
<style>
/* ---------- Background photo with a dark warm overlay ---------- */
.stApp {
    background:
        linear-gradient(rgba(20, 11, 5, 0.80), rgba(20, 11, 5, 0.90)),
        __BG__;
    background-attachment: fixed;
}
[data-testid="stHeader"] {background: transparent;}

/* ---------- Sidebar ---------- */
[data-testid="stSidebar"] {
    background: rgba(24, 14, 7, 0.86);
    backdrop-filter: blur(14px);
    border-right: 1px solid rgba(232, 160, 76, 0.20);
}

/* ---------- Frosted wood-toned cards ---------- */
div[data-testid="stVerticalBlockBorderWrapper"] {
    background: rgba(46, 28, 14, 0.62);
    border: 1px solid rgba(232, 160, 76, 0.25);
    border-radius: 14px;
    backdrop-filter: blur(10px);
}

/* ---------- Layout and headings ---------- */
.block-container {padding-top: 2rem; max-width: 1300px;}
h1 {font-weight: 700; letter-spacing: -0.5px; color: #F6E7D0;}
h2, h3 {margin-top: 1.2rem; color: #F2D0A4;}
</style>
"""

st.markdown(CSS.replace("__BG__", background_image()), unsafe_allow_html=True)

STATUS = {
    "dining": ":green[Eating]",
    "seated_no_food": ":orange[Seated, no food]",
    "empty": ":gray[Empty]",
}


@st.cache_data
def get_data(folder):
    return logic.load_data(folder)


def fmt_time(s):
    return s.dt.strftime("%I:%M %p")


def kot_table(d):
    return pd.DataFrame({
        "KOT": d["kot_id"],
        "Table": d["table"],
        "Ordered": fmt_time(d["ordered_at"]).fillna("-"),
        "Ready in kitchen": fmt_time(d["ready_at"]).fillna("Not ready"),
        "Food on table": fmt_time(d["served_at"]).fillna("Not served"),
        "Kitchen (min)": d["prep_min"].round(0),
        "Ready to table (min)": d["service_min"].round(0),
        "Total wait (min)": d["wait_min"].round(0),
        "Status": d["status"],
        "Items": d["items"],
    })


# ------------------------------------------------------------------
# Sidebar filters
# ------------------------------------------------------------------
st.sidebar.header("Filters")
source = st.sidebar.radio("Data source", ["Sample data", "Real analysis"])
folder = "." if source == "Sample data" else "results"
period = st.sidebar.selectbox("Meal period", logic.PERIOD_NAMES)
all_tables = list(range(1, NUM_TABLES + 1))
tables_sel = st.sidebar.multiselect("Tables", all_tables, default=all_tables)
if period != "All day":
    a, b = PERIODS[period]
    st.sidebar.caption(f"{period}: {a} to {b}")
if st.sidebar.button("Reload data"):
    st.cache_data.clear()

# ------------------------------------------------------------------
# Header
# ------------------------------------------------------------------
st.title("Restaurant Table Analytics")
st.caption("Table occupancy, dining activity, food orders, kitchen performance and peak hours from CCTV footage")

if source == "Sample data":
    st.info("Showing sample data generated for demonstration, not real footage or real KOT data.")

# ------------------------------------------------------------------
# Upload section
# ------------------------------------------------------------------
with st.expander("Upload CCTV footage", expanded=(source == "Real analysis")):
    st.caption("Supported formats: mp4, avi, mov, mkv. The analysis engine is connected in a later step.")
    up1, up2 = st.columns([3, 1])
    f = up1.file_uploader("Choose a video file", type=["mp4", "avi", "mov", "mkv"])
    start_time = up2.time_input("Clock time at start of video", value=dtime(9, 0))
    if f is not None:
        os.makedirs("uploads", exist_ok=True)
        path = os.path.join("uploads", f.name)
        with open(path, "wb") as out:
            out.write(f.getbuffer())
        st.success(f"Saved to {path}")
        if st.button("Analyze video"):
            st.info("The analysis engine is added in a later step. "
                    "Your video and start time are ready for it.")

# ------------------------------------------------------------------
# Load data
# ------------------------------------------------------------------
has_data = all(os.path.exists(os.path.join(folder, n))
               for n in ["table_timeline.csv", "person_sessions.csv"])
if not has_data:
    if source == "Real analysis":
        st.warning("No real analysis results yet. Upload a video above, "
                   "or switch to Sample data in the sidebar.")
    else:
        st.error("Sample data not found. Run:  python demo_data.py")
    st.stop()
if not tables_sel:
    st.warning("Select at least one table in the sidebar.")
    st.stop()

tl, ses, orders, kot = get_data(folder)
tl = tl[tl["table"].isin(tables_sel)]
ses = ses[ses["table"].isin(tables_sel)]
orders = orders[orders["table"].isin(tables_sel)]
kot = kot[kot["table"].isin(tables_sel)]

visits = logic.table_visits(tl)
visits_p = logic.by_period(visits, period)
ses_p = logic.by_period(ses, period)
orders_p = logic.by_period(orders, period)
tl_p = logic.by_period(tl, period)
delays = logic.kot_timeline(tl, kot, visits)

if tl_p.empty:
    st.warning("No data for this selection.")
    st.stop()

# ------------------------------------------------------------------
# Service alerts (filled in below, once the time slider has a value)
# ------------------------------------------------------------------
alert_box = st.container()

# ------------------------------------------------------------------
# KPI cards
# ------------------------------------------------------------------
st.subheader(f"Overview: {period}")
k = st.columns(5)
avg_stay = f"{visits_p['minutes'].mean():.0f} min" if len(visits_p) else "-"
no_food = int((~visits_p["had_food"]).sum()) if len(visits_p) else 0
kpis = [
    ("Table visits", len(visits_p)),
    ("People seated", ses_p["person_id"].nunique()),
    ("Average stay", avg_stay),
    ("Visits with no food", no_food),
    ("Items ordered", len(orders_p)),
]
for col, (label, value) in zip(k, kpis):
    with col, st.container(border=True):
        st.metric(label, value)

# ------------------------------------------------------------------
# Peak hours
# ------------------------------------------------------------------
st.subheader("Peak hours")
with st.container(border=True):
    for i, line in enumerate(logic.peak_summary(tl, period), 1):
        st.markdown(f"**{i}.** {line}")

h1, h2 = st.columns([3, 2])
with h1:
    st.markdown("**Table occupancy heatmap** (average people per 30 minutes)")
    fig = logic.heatmap_fig(tl, period)
    if fig:
        fig.update_layout(height=380, margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig)
with h2:
    st.markdown("**People seated through the day**")
    fig2 = logic.load_fig(tl, period)
    if fig2:
        fig2.update_layout(height=380, margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig2)

# ------------------------------------------------------------------
# Live table status
# ------------------------------------------------------------------
st.subheader("Table status at a chosen time")
five = tl_p["time"].dt.floor("5min")
slots = sorted(five.unique())
slots = [pd.Timestamp(s).to_pydatetime() for s in slots]
busiest = pd.Timestamp(tl_p.groupby(five)["people"].sum().idxmax()).to_pydatetime()
chosen = st.select_slider("Time", options=slots, value=busiest,
                          format_func=lambda t: t.strftime("%I:%M %p"))
snap = tl[tl["time"] == pd.Timestamp(chosen)]
st.caption(f"Showing {chosen:%I:%M %p}. Total people seated: {int(snap['people'].sum())}. "
           "The slider starts at the busiest time and also acts as the current time for alerts.")

for r in range(0, len(tables_sel), 5):
    cols = st.columns(5)
    for col, t in zip(cols, tables_sel[r:r + 5]):
        row = snap[snap["table"] == t]
        people = int(row["people"].iloc[0]) if len(row) else 0
        dishes = int(row["dishware"].iloc[0]) if len(row) else 0
        status = row["status"].iloc[0] if len(row) else "empty"
        with col, st.container(border=True):
            st.markdown(f"**Table {t}**")
            st.markdown(f"### {people}")
            st.caption(f"people | {dishes} dishes on table")
            st.markdown(STATUS.get(status, status))

# ---- fill the alert box at the top of the page ----
live = logic.live_alerts(delays, chosen)
with alert_box:
    st.subheader("Service alerts")
    if live.empty:
        st.success(f"At {chosen:%I:%M %p}: no delayed orders. "
                   f"Every order is being served within {ALERT_MINUTES} minutes.")
        upcoming = delays[delays["alert_at"].notna()]
        if len(upcoming):
            first = upcoming["alert_at"].min()
            st.caption(f"{len(upcoming)} delayed order(s) in this data. The first alert fires at "
                       f"{first:%I:%M %p}. Set Meal period to All day and move the time slider there.")
    else:
        for _, r in live.iterrows():
            if r["stage_now"] == "Kitchen":
                where = "Food is still in the kitchen (not marked ready yet)."
            else:
                where = (f"Food has been ready in the kitchen since {r['ready_at']:%I:%M %p} "
                         "but is not on the table yet.")
            st.error(f"**ALERT [{r['stage_now']} delay]: Table {int(r['table'])}** ({r['kot_id']}) "
                     f"ordered at {r['ordered_at']:%I:%M %p} and has waited {r['waiting_min']:.0f} minutes "
                     f"(limit {ALERT_MINUTES}). {where} Order: {r['items']}")

# ------------------------------------------------------------------
# Visits and table changes
# ------------------------------------------------------------------
st.subheader("Table visits")
only_nofood = st.checkbox("Show only visits where no food was detected")
vd = visits_p.sort_values(["sat_at", "table"])
if only_nofood:
    vd = vd[~vd["had_food"]]
if vd.empty:
    st.write("No visits in this selection.")
else:
    st.dataframe(
        pd.DataFrame({
            "Table": vd["table"],
            "Sat at": fmt_time(vd["sat_at"]),
            "Left at": fmt_time(vd["left_at"]),
            "Stay (min)": vd["minutes"],
            "Max people": vd["max_people"],
            "Eating time (min)": vd["dining_minutes"],
            "Food": vd["had_food"].map({True: "Yes", False: "No food"}),
            "Period": vd["period"],
        }),
        hide_index=True,
    )

st.markdown("**People who changed tables**")
moved = logic.session_table(ses, period)
moved = moved[moved["moved_tables"]].sort_values(["person_id", "sat_at"])
if moved.empty:
    st.write("No table changes in this selection.")
else:
    st.dataframe(
        pd.DataFrame({
            "Person ID": moved["person_id"],
            "Table": moved["table"],
            "Sat at": fmt_time(moved["sat_at"]),
            "Left at": fmt_time(moved["left_at"]),
            "Minutes": moved["minutes"],
        }),
        hide_index=True,
    )

# ------------------------------------------------------------------
# Food orders
# ------------------------------------------------------------------
st.subheader(f"Food orders: {period}")
if orders_p.empty:
    st.info("No orders in this selection.")
else:
    rep = logic.item_report(orders, period)
    o1, o2 = st.columns([3, 2])
    with o1:
        st.markdown("**Item report**")
        st.dataframe(rep, hide_index=True)
        st.download_button("Download item report (CSV)",
                           rep.to_csv(index=False), "item_report.csv", "text/csv")
    with o2:
        st.markdown("**Total orders per item**")
        figb = px.bar(rep, x="item name", y="total orders")
        figb.update_layout(height=320, margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(figb)

    st.markdown("**Orders per table**")
    st.dataframe(logic.orders_by_table(orders, period), hide_index=True)

# ------------------------------------------------------------------
# Kitchen and service performance (KOT)
# ------------------------------------------------------------------
st.subheader(f"Kitchen and service performance (KOT): {period}")
dp = logic.by_period(delays, period)
if dp.empty:
    st.info("No KOT data in this selection.")
else:
    prep = dp["prep_min"].mean()
    svc = dp["service_min"].mean()
    m = st.columns(5)
    metrics = [
        ("Avg kitchen time", f"{prep:.0f} min" if pd.notna(prep) else "-"),
        ("Avg ready to table", f"{svc:.0f} min" if pd.notna(svc) else "-"),
        ("Delayed in kitchen", int((dp["stage"] == "Kitchen").sum())),
        ("Delayed in service", int((dp["stage"] == "Service").sum())),
        ("Marked served, no camera proof", int(dp["no_camera_proof"].sum())),
    ]
    for col, (label, value) in zip(m, metrics):
        with col, st.container(border=True):
            st.metric(label, value)
    st.caption("Kitchen time = order to ready. Ready to table = ready to food reaching the table. "
               "A delay is counted when food is not on the table "
               f"{ALERT_MINUTES} minutes after the order.")

    c1, c2 = st.columns([2, 3])
    with c1:
        st.markdown("**Average time per stage, by meal period**")
        sf = logic.stage_fig(delays)
        if sf:
            sf.update_layout(height=340, margin=dict(l=0, r=0, t=10, b=0))
            st.plotly_chart(sf)
    with c2:
        st.markdown(f"**Delayed orders (over {ALERT_MINUTES} minutes)**")
        late = dp[dp["alert_at"].notna()].sort_values("ordered_at")
        if late.empty:
            st.success(f"No order waited more than {ALERT_MINUTES} minutes.")
        else:
            st.dataframe(kot_table(late), hide_index=True)

    with st.expander("All KOTs"):
        st.dataframe(kot_table(dp.sort_values("ordered_at")), hide_index=True)

st.divider()
st.caption("Restaurant Table Analytics")