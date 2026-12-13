import random
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from config import NUM_TABLES, PERIODS, SAMPLE_SECONDS, MENU

random.seed(7)
np.random.seed(7)

DAY = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
OPEN, CLOSE = 9 * 3600, 21 * 3600
N_STEPS = (CLOSE - OPEN) // SAMPLE_SECONDS

PARTIES = {"Breakfast": 12, "Lunch": 18, "Snacks": 10, "Dinner": 22}
PEAK = {"Breakfast": "10:00", "Lunch": "13:15", "Snacks": "17:00", "Dinner": "19:30"}


def secs(hhmm):
    h, m = map(int, hhmm.split(":"))
    return h * 3600 + m * 60


busy = {t: [] for t in range(1, NUM_TABLES + 1)}


def pick_table(s, e, exclude=None):
    options = [t for t in busy if t != exclude
               and all(e <= bs or s >= be for bs, be in busy[t])]
    return random.choice(options) if options else None


people = np.zeros((NUM_TABLES + 1, N_STEPS), int)
dish = np.zeros((NUM_TABLES + 1, N_STEPS), int)


def mark(arr, t, s, e, n):
    i0 = max(0, (s - OPEN) // SAMPLE_SECONDS)
    i1 = min(N_STEPS, (e - OPEN) // SAMPLE_SECONDS)
    if i1 > i0:
        arr[t, i0:i1] += n


sessions, orders, kots = [], [], []
pid = 0
kot_no = 100

for period, count in PARTIES.items():
    start_w, end_w = map(secs, PERIODS[period])
    peak = secs(PEAK[period])
    for _ in range(count):
        arrive = int(np.clip(np.random.normal(peak, 35 * 60), start_w, end_w - 15 * 60))

        ordered = random.random() > 0.15
        late = ordered and random.random() < 0.18      # slow service
        stay = random.randint(75, 100) if late else random.randint(25, 55)
        leave = min(arrive + stay * 60, CLOSE)
        if leave - arrive < 10 * 60:
            continue

        size = random.choice([1, 2, 2, 3, 4, 4, 5])
        switch = random.random() < 0.12
        first_leave = arrive + random.randint(3, 8) * 60 if switch else None

        if switch:
            a = pick_table(arrive, first_leave)
            if a is None:
                continue
            busy[a].append((arrive, first_leave))
            b = pick_table(first_leave, leave, exclude=a)
            if b is None:
                busy[a].remove((arrive, first_leave))
                continue
            busy[b].append((first_leave, leave))
            legs = [(a, arrive, first_leave), (b, first_leave, leave)]
            final_table, meal_start = b, first_leave
        else:
            t = pick_table(arrive, leave)
            if t is None:
                continue
            busy[t].append((arrive, leave))
            legs = [(t, arrive, leave)]
            final_table, meal_start = t, arrive

        for _p in range(size):
            pid += 1
            for k, (tb, s, e) in enumerate(legs):
                s2 = s + (random.randint(0, 60) if k == 0 else 0)
                e2 = e - (random.randint(0, 120) if k == len(legs) - 1 else 0)
                if e2 - s2 < 120:
                    continue
                mark(people, tb, s2, e2, 1)
                sessions.append((pid, tb, DAY + timedelta(seconds=s2),
                                 DAY + timedelta(seconds=e2), e2 - s2, switch))

        if ordered:
            kot_no += 1
            order_time = meal_start + random.randint(2, 6) * 60

            # kitchen time (order -> ready) and service time (ready -> on table)
            if late and random.random() < 0.6:        # slow kitchen
                prep = random.randint(30, 42) * 60
                gap = random.randint(1, 4) * 60
            elif late:                                 # fast kitchen, slow waiter
                prep = random.randint(6, 12) * 60
                gap = random.randint(26, 38) * 60
            else:                                      # normal
                prep = random.randint(6, 12) * 60
                gap = random.randint(1, 4) * 60

            ready = order_time + prep
            serve = ready + gap                        # food reaches the table
            finish = leave - 2 * 60

            chosen = random.choices(MENU[period], k=random.randint(1, size + 1))
            for item in chosen:
                orders.append((DAY + timedelta(seconds=order_time + random.randint(0, 120)),
                               final_table, item))

            counts = pd.Series(chosen).value_counts()
            kots.append((
                f"KOT-{kot_no}",
                final_table,
                ", ".join(f"{i} x{c}" for i, c in counts.items()),
                DAY + timedelta(seconds=order_time),
                DAY + timedelta(seconds=ready) if ready < leave else pd.NaT,
                DAY + timedelta(seconds=serve + random.randint(0, 90)) if serve < finish else pd.NaT,
            ))

            if serve < finish:
                mark(dish, final_table, serve, finish, size)

# ----- write the CSV files -----
times = [DAY + timedelta(seconds=OPEN + i * SAMPLE_SECONDS) for i in range(N_STEPS)]
rows = []
for t in range(1, NUM_TABLES + 1):
    for i, ts in enumerate(times):
        p, d = int(people[t, i]), int(dish[t, i])
        status = "empty" if p == 0 else ("dining" if d > 0 else "seated_no_food")
        rows.append((ts, t, p, d, status))

pd.DataFrame(rows, columns=["time", "table", "people", "dishware", "status"]) \
    .to_csv("table_timeline.csv", index=False)

sess = pd.DataFrame(sessions, columns=["person_id", "table", "sat_at", "left_at",
                                       "seconds", "moved_tables"])
sess.to_csv("person_sessions.csv", index=False)

pd.DataFrame(orders, columns=["time", "table", "item"]).sort_values("time") \
    .to_csv("orders.csv", index=False)

pd.DataFrame(kots, columns=["kot_id", "table", "items", "order_time",
                            "ready_time", "served_time"]) \
    .to_csv("kot.csv", index=False)

print("Sample day created:")
print("  table_timeline.csv rows:", len(rows))
print("  person_sessions.csv rows:", len(sess))
print("  orders.csv rows:", len(orders))
print("  kot.csv rows:", len(kots))