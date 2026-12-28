"""Reproduce the portfolio sample against entirely synthetic data."""
from pathlib import Path
from datetime import date, datetime, timedelta
import argparse
import csv
import random

import duckdb

ROOT = Path(__file__).resolve().parent
VIEWS = ("marketplace_health", "booking_funnel", "owner_retention", "owner_cohorts", "monthly_forecast")


def connect():
    con = duckdb.connect(":memory:")
    con.execute((ROOT / "sql/schema.sql").read_text())
    rng = random.Random(431)
    accounts = [(i, "owner", date(2023, 12, 1)) for i in range(1, 101)]
    accounts += [(i, "provider", date(2023, 12, 1)) for i in range(101, 121)]
    con.executemany("INSERT INTO accounts VALUES (?, ?, ?)", accounts)
    events, chats, messages, bookings = [], [], [], []
    for m in range(1, 7):
        month = date(2024, m, 1)
        scale = 100 + 12 * m
        for stage, multiplier in (
            ("install", 10), ("open", 8), ("session", 7),
            ("engagement", 5), ("profile_view", 3),
        ):
            events.append((month, stage, multiplier * scale))
        # More conversations over time, with a mix of new and returning customers.
        for j in range(20 + 4 * m):
            chat_id = len(chats) + 1
            # Expand the set of eligible owners monthly.
            owner = rng.randint(1, 20 + 12 * m)
            provider = rng.randint(101, 120)
            timestamp = datetime(2024, m, (j % 24) + 1, 10)
            chats.append((chat_id, owner, provider, timestamp))
            intent = j % 5 != 0
            num_messages = 1 if not intent else rng.randint(2, 6)
            for k in range(num_messages):
                messages.append((len(messages) + 1, chat_id,
                                 timestamp + timedelta(minutes=30*k), bool(intent and k == 1)))
            # Not all conversations yield a booking; not all bookings are paid.
            if intent and j % 4 != 0:
                amount = rng.choice((40, 60, 80, 100, 120, 140))
                status = "paid" if j % 7 != 0 else rng.choice(("cancelled", "created"))
                fee = round(amount * 0.12, 2)
                bookings.append((len(bookings) + 1, owner, provider, chat_id,
                                 timestamp + timedelta(hours=4), rng.choice(("day_care", "overnight", "walk")),
                                 status, amount, fee))
    con.executemany("INSERT INTO monthly_events VALUES (?, ?, ?)", events)
    con.executemany("INSERT INTO conversations VALUES (?, ?, ?, ?)", chats)
    con.executemany("INSERT INTO messages VALUES (?, ?, ?, ?)", messages)
    con.executemany("INSERT INTO bookings VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", bookings)
    con.execute((ROOT / "sql/analytics.sql").read_text())
    return con


def export_csv(con, output):
    output.mkdir(parents=True, exist_ok=True)
    for view in VIEWS:
        result = con.execute(f"SELECT * FROM {view} ORDER BY 1, 2")
        with (output / f"{view}.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow([description[0] for description in result.description])
            writer.writerows(result.fetchall())


def render_dashboard(con, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False})
    blue, teal, gray = "#23619B", "#127C7E", "#5D7082"
    fig, axes = plt.subplots(2, 2, figsize=(13.6, 8.4), layout="constrained")
    fig.set_facecolor("#F7F9FC")
    funnel = con.execute("SELECT stage_name,observations FROM booking_funnel ORDER BY stage_order").fetchall()
    ax = axes[0,0]
    ax.barh(range(len(funnel)), [x[1] for x in funnel], color=[blue]*5 + [teal]*5)
    ax.set_yticks(range(len(funnel)), [x[0] for x in funnel], fontsize=9)
    ax.invert_yaxis(); ax.set_title("10-stage activity funnel", loc="left", fontweight="bold")
    ax.set_xlabel("Stage observations (different grains)")
    ax.grid(axis="x", alpha=.18)
    ax = axes[0,1]
    health = con.execute("SELECT month,SUM(gmv),SUM(platform_revenue) FROM marketplace_health GROUP BY month ORDER BY month").fetchall()
    months = [x[0].strftime("%b") for x in health]
    ax.plot(months, [float(x[1]) for x in health], "o-", color=blue, label="GMV")
    ax.plot(months, [float(x[2]) for x in health], "s-", color=teal, label="Platform fees")
    ax.set_title("Marketplace health", loc="left", fontweight="bold")
    ax.set_ylabel("Synthetic currency units"); ax.legend(frameon=False); ax.grid(axis="y", alpha=.18)
    ax = axes[1,0]
    cohorts = con.execute("SELECT cohort_month,month_offset,retention_rate FROM owner_cohorts ORDER BY 1,2").fetchall()
    labels = sorted({x[0] for x in cohorts})
    matrix = np.full((len(labels),6), np.nan)
    for m,n,v in cohorts:
        matrix[labels.index(m),n] = v
    image = ax.imshow(matrix, cmap="Blues", vmin=0, vmax=1, aspect="auto")
    for i,row in enumerate(matrix):
        for j,v in enumerate(row):
            if not np.isnan(v):
                ax.text(j,i,f"{v:.0%}",ha="center",va="center",fontsize=9, color="white" if v > .6 else "#22323E")
    ax.set_xticks(range(6), [f"M{i}" for i in range(6)])
    ax.set_yticks(range(len(labels)),[m.strftime("%b") for m in labels])
    ax.set_title("Repeat buyer cohort activity", loc="left", fontweight="bold")
    ax.set_xlabel("Months since first paid booking")
    fig.colorbar(image, ax=ax, fraction=.04, pad=.025)
    ax = axes[1,1]
    series = con.execute("SELECT month,bookings,data_type FROM monthly_forecast ORDER BY month").fetchall()
    observed = [(x[0],x[1]) for x in series if x[2]=="observed"]
    projected = [observed[-1]] + [(x[0],x[1]) for x in series if x[2]=="projection"]
    def plot(rows, fmt, color, label):
        ax.plot([x[0].strftime("%b") for x in rows],[x[1] for x in rows],fmt,color=color,label=label)
    plot(observed,"o-",blue,"Observed"); plot(projected,"o--",teal,"Directional projection")
    ax.set_title("6-month booking projection", loc="left", fontweight="bold")
    ax.set_ylabel("Paid bookings"); ax.legend(frameon=False); ax.grid(axis="y", alpha=.18)
    fig.suptitle("Marketplace sales & product analytics | Synthetic demonstration", fontsize=18, fontweight="bold", color="#20374B")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, metadata={"Title": "Marketplace sales and product analytics — synthetic demo"})
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output")
    args = parser.parse_args()
    with connect() as con:
        export_csv(con, args.output)
        render_dashboard(con, args.output / "dashboard.png")
        count, total = con.execute("SELECT COUNT(*),SUM(total_amount) FROM paid_bookings").fetchone()
        print(f"Synthetic demo: {count} paid bookings; {total:.2f} GMV.")
        print(f"Five CSV datasets and dashboard saved to {args.output}")


if __name__ == "__main__":
    main()
