import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import random

rng = np.random.default_rng(42)

# --- Cat profiles ---
cats = {
    "Lily": {
        "weight_kg": 6.3,
        "feeder_per_month": 280,
        "litter_per_month": 52,
        "water_per_month": 140,
        "food_daily_g": (50, 80),       # (min, max) daily total
        "water_daily_ml": (160, 200),   # actual intake, below healthy max
    },
    "Momo": {
        "weight_kg": 4.6,
        "feeder_per_month": 300,
        "litter_per_month": 55,
        "water_per_month": 130,
        "food_daily_g": (50, 85),
        "water_daily_ml": (130, 175),
    },
}

start_date = datetime(2025, 7, 1)
end_date   = datetime(2026, 6, 30)

# Activity hour-of-day weights (cats active at dawn & dusk)
def hour_weights(activity):
    w = np.ones(24)
    if activity in ("feeder", "water"):
        w[5:9]   += 3   # dawn peak
        w[17:21] += 3   # dusk peak
        w[1:4]   -= 0.5
    elif activity == "litter":
        w[6:9]   += 2
        w[18:22] += 2
    w = np.clip(w, 0.1, None)
    return w / w.sum()


def days_in_month(year, month):
    if month == 12:
        return (datetime(year + 1, 1, 1) - datetime(year, month, 1)).days
    return (datetime(year, month + 1, 1) - datetime(year, month, 1)).days


def generate_visits(cat_name, profile, year, month):
    """Generate all visit rows for one cat, one month."""
    rows = []
    dim = days_in_month(year, month)
    ym = (year, month)

    # --- health event modifiers ---
    feeder_mult = litter_mult = water_mult = 1.0
    food_amount_mult = water_amount_mult = 1.0

    if cat_name == "Lily" and ym == (2026, 5):
        feeder_mult      = 0.55   # much less eating
        food_amount_mult = 0.65
        litter_mult      = 1.35   # more litter visits

    if cat_name == "Momo" and ym == (2026, 6):
        water_mult        = 0.45  # significantly less water
        water_amount_mult = 0.55

    # Monthly visit counts with small random variation
    n_feeder = int(rng.normal(profile["feeder_per_month"], 10) * feeder_mult)
    n_litter = int(rng.normal(profile["litter_per_month"],  5) * litter_mult)
    n_water  = int(rng.normal(profile["water_per_month"],   8) * water_mult)

    # Daily food & water totals for the month
    food_min, food_max   = profile["food_daily_g"]
    water_min, water_max = profile["water_daily_ml"]

    daily_food  = rng.uniform(food_min,  food_max,  dim) * food_amount_mult
    daily_water = rng.uniform(water_min, water_max, dim) * water_amount_mult

    def scatter_visits(n, activity):
        """Assign n visits randomly across days in the month, return list of datetimes."""
        hw = hour_weights(activity)
        times = []
        # distribute visits across days with some day-to-day variation
        day_weights = rng.dirichlet(np.ones(dim) * 5)
        counts = rng.multinomial(n, day_weights)
        for day_idx, cnt in enumerate(counts):
            date = datetime(year, month, day_idx + 1)
            for _ in range(cnt):
                hour   = rng.choice(24, p=hw)
                minute = rng.integers(0, 60)
                second = rng.integers(0, 60)
                times.append(date + timedelta(hours=int(hour), minutes=int(minute), seconds=int(second)))
        return sorted(times)

    # --- feeder visits ---
    feeder_times = scatter_visits(n_feeder, "feeder")
    for day_idx in range(dim):
        day_visits = [t for t in feeder_times if t.day == day_idx + 1]
        if not day_visits:
            continue
        total = daily_food[day_idx]
        amounts = rng.dirichlet(np.ones(len(day_visits))) * total
        for t, amt in zip(day_visits, amounts):
            rows.append({
                "name": cat_name,
                "activity": "feeder",
                "time": t.strftime("%Y-%m-%d %H:%M:%S"),
                "visits": 1,
                "amount_g": round(float(amt), 2),
            })

    # --- litter visits ---
    for t in scatter_visits(n_litter, "litter"):
        rows.append({
            "name": cat_name,
            "activity": "litter",
            "time": t.strftime("%Y-%m-%d %H:%M:%S"),
            "visits": 1,
            "amount_g": None,
        })

    # --- water visits ---
    water_times = scatter_visits(n_water, "water")
    for day_idx in range(dim):
        day_visits = [t for t in water_times if t.day == day_idx + 1]
        if not day_visits:
            continue
        total = daily_water[day_idx]
        amounts = rng.dirichlet(np.ones(len(day_visits))) * total
        for t, amt in zip(day_visits, amounts):
            rows.append({
                "name": cat_name,
                "activity": "water",
                "time": t.strftime("%Y-%m-%d %H:%M:%S"),
                "visits": 1,
                "amount_g": round(float(amt), 2),
            })

    return rows


# --- Generate all data ---
all_rows = []
current = start_date
while current <= end_date:
    y, m = current.year, current.month
    for cat_name, profile in cats.items():
        all_rows.extend(generate_visits(cat_name, profile, y, m))
    if m == 12:
        current = datetime(y + 1, 1, 1)
    else:
        current = datetime(y, m + 1, 1)

df = pd.DataFrame(all_rows)
df = df.sort_values("time").reset_index(drop=True)

out_path = "cat_purrformance_data.csv"
df.to_csv(out_path, index=False)

print(f"Generated {len(df):,} rows → {out_path}")
print()
print(df.groupby(["name", "activity"]).agg(
    total_visits=("visits", "sum"),
    avg_amount=("amount_g", "mean"),
).round(2))
