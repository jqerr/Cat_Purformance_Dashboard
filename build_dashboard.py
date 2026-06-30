import pandas as pd
import json
import os
import anthropic
from datetime import timedelta

df = pd.read_csv('cat_purrformance_data.csv')
df['time'] = pd.to_datetime(df['time'])
df['date'] = df['time'].dt.date

cats = ['Lily', 'Momo']
all_dates = sorted(df['date'].unique())
last_date = all_dates[-1]

daily = {}
for cat in cats:
    cdf = df[df['name'] == cat]
    daily[cat] = {}
    for d in all_dates:
        ddf = cdf[cdf['date'] == d]
        fdr = ddf[ddf['activity'] == 'feeder']
        ltr = ddf[ddf['activity'] == 'litter']
        wtr = ddf[ddf['activity'] == 'water']
        daily[cat][str(d)] = {
            'fv': int(len(fdr)),
            'fg': round(float(fdr['amount_g'].sum()), 1),
            'lv': int(len(ltr)),
            'wv': int(len(wtr)),
            'wm': round(float(wtr['amount_g'].sum()), 1),
        }

act_map = {'feeder': 'Feeder Visit', 'litter': 'Litter Box Visit', 'water': 'Water Intake'}
rdf = df[df['date'] >= all_dates[-30]].sort_values('time', ascending=False)
records = []
for _, row in rdf.iterrows():
    records.append({
        'n': row['name'],
        'a': act_map.get(row['activity'], row['activity']),
        't': row['time'].strftime('%Y/%m/%d %H:%M:%S'),
    })

# Heatmap: visits per (cat, activity, day-of-week 0=Mon, hour 0-23)
df['dow']  = df['time'].dt.dayofweek   # 0=Mon … 6=Sun
df['hour'] = df['time'].dt.hour
heatmap = {}
for cat in cats:
    heatmap[cat] = {}
    for act in ['feeder', 'litter', 'water']:
        counts = [[0]*24 for _ in range(7)]
        sub = df[(df['name'] == cat) & (df['activity'] == act)]
        for (dow, hour), grp in sub.groupby(['dow', 'hour']):
            counts[int(dow)][int(hour)] = int(len(grp))
        heatmap[cat][act] = counts

def build_summary(cat, profile, daily_data, recent_dates):
    rows = []
    for d in recent_dates:
        r = daily_data.get(str(d), {})
        rows.append(
            f"{d}: food={r.get('fg',0):.1f}g, water={r.get('wm',0):.1f}ml, "
            f"feeder={r.get('fv',0)}, litter={r.get('lv',0)}"
        )
    data_block = "\n".join(rows)
    prompt = f"""You are Nurse Whiskers 🐾 — a fun, caring vet assistant who gives cat health updates in a warm and playful tone.

Cat: {cat}, age {profile['age']}, {profile['weight']}
Goals: food ≥{profile['food_goal']}g/day, water ≥{profile['water_goal']}ml/day

Past 8 days of data:
{data_block}

Reply using EXACTLY this format — 4 lines, no intro, no extra text, total under 55 words:

🍽️ Food: [one line on food trend vs goal]
💧 Water: [one line on water trend vs goal]
🚽 Litter: [one line on litter pattern]
⚠️ Watch: [one short flag if anything unusual, else "All good!"]

Example of a perfect response:
🍽️ Food: Averaging 65g/day — right on target, great job!
💧 Water: A little low at 155ml avg, nudge that water bowl closer.
🚽 Litter: Steady 1–2 visits/day, nothing unusual.
⚠️ Watch: Water dipped below goal 4 of 8 days — worth monitoring."""

    client = anthropic.Anthropic(api_key=os.environ.get('ANTHROPIC_API_KEY'))
    message = client.messages.create(
        model='claude-haiku-4-5-20251001',
        max_tokens=180,
        messages=[{'role': 'user', 'content': prompt}]
    )
    return message.content[0].text.strip()

cat_profiles = {
    'Lily': {'age': '11 years', 'weight': '6.3kg', 'food_goal': 60, 'water_goal': 200},
    'Momo': {'age': '2 years',  'weight': '4.6kg', 'food_goal': 60, 'water_goal': 200},
}

recent_dates = all_dates[-8:]
print("Generating LLM health summaries...")
llm_summaries = {}
for cat in cats:
    print(f"  → {cat}...", end=' ', flush=True)
    try:
        llm_summaries[cat] = build_summary(cat, cat_profiles[cat], daily[cat], recent_dates)
        print("done")
    except Exception as e:
        llm_summaries[cat] = ""
        print(f"error: {e}")

D = json.dumps(daily)
R = json.dumps(records)
DATES = json.dumps([str(d) for d in all_dates])
LAST = str(last_date)
LAST_FMT = last_date.strftime('%-m/%-d/%Y')
HM = json.dumps(heatmap)
SUMMARIES = json.dumps(llm_summaries)

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Lily & Momo Purr-formance Review</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-plugin-annotation@3.0.1/dist/chartjs-plugin-annotation.min.js"></script>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:system-ui,sans-serif;background:#f0ede8;color:#222}}
.header{{background:#2c2416;color:#fff;padding:14px 24px;display:flex;justify-content:space-between;align-items:center}}
.header h1{{font-size:20px;font-weight:600;letter-spacing:.3px}}
.header .ts{{font-size:12px;color:#b0a898}}
.nav{{background:#3d3428;display:flex;gap:4px;padding:8px 24px}}
.nav button{{background:none;border:none;color:#c8bfb0;padding:7px 18px;border-radius:6px;cursor:pointer;font-size:13px;transition:all .2s}}
.nav button.active{{background:#e8834a;color:#fff;font-weight:600}}
.nav button:hover:not(.active){{background:#4d4438;color:#fff}}
.page{{display:none;padding:20px 24px}}
.page.active{{display:block}}
.slicer-bar{{display:flex;align-items:center;justify-content:flex-end;gap:6px;margin-bottom:12px}}
.slicer-bar label{{font-size:12px;color:#777;margin-right:4px;font-weight:600}}
.slicer-btn{{background:#fff;border:0.5px solid #ccc;border-radius:6px;padding:5px 14px;font-size:12px;cursor:pointer;transition:all .15s;color:#555}}
.slicer-btn.active{{background:#3d3428;color:#fff;border-color:#3d3428;font-weight:600}}
.slicer-btn:hover:not(.active){{background:#f0ede8}}
.thresh-bar{{display:flex;align-items:center;gap:10px;background:#fff;border:0.5px solid #ddd;border-radius:10px;padding:10px 16px;margin-bottom:14px;flex-wrap:wrap}}
.thresh-bar label{{font-size:12px;color:#777;font-weight:600}}
.thresh-bar select{{background:#f0ede8;border:0.5px solid #ccc;border-radius:6px;padding:4px 8px;font-size:12px;cursor:pointer;color:#333}}
.thresh-field{{display:flex;align-items:center;gap:5px;font-size:12px;color:#555}}
.thresh-field input{{width:64px;border:0.5px solid #ccc;border-radius:6px;padding:4px 7px;font-size:12px;text-align:right}}
.thresh-field span{{color:#888}}
.two-col{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.cat-card{{background:#fff;border-radius:12px;overflow:hidden;border:0.5px solid #ddd;min-width:0;display:flex;flex-direction:column}}
.cat-body{{flex:1}}
.cat-card-header{{background:#3d3428;color:#fff;text-align:center;padding:10px;font-size:18px;font-weight:600}}
.cat-card-header.lily{{border-top:3px solid #e8834a}}
.cat-card-header.momo{{border-top:3px solid #4a90d9}}
.kpi-compact{{display:grid;grid-template-columns:1fr 1fr 1fr;border-bottom:0.5px solid #eee}}
.kpi-box{{padding:10px 8px;text-align:center;border-right:0.5px solid #eee}}
.kpi-box:last-child{{border-right:none}}
.kpi-lbl{{font-size:11px;color:#888;font-weight:500;margin-bottom:3px}}
.kpi-v{{font-size:22px;font-weight:700;color:#333;line-height:1}}
.kpi-unit{{font-size:10px;color:#aaa;margin-top:2px}}
.cat-body{{display:flex;gap:14px;padding:16px;border-bottom:0.5px solid #eee;min-height:180px;align-items:stretch}}
.cat-photo{{width:150px;height:160px;background:#f8f6f3;border-radius:10px;flex-shrink:0;display:flex;align-items:center;justify-content:center;font-size:80px;overflow:hidden}}
.cat-photo img{{width:100%;height:100%;object-fit:cover;border-radius:10px}}
.health-box{{flex:1;background:#f8f6f3;border-radius:8px;padding:14px}}
.health-box h4{{font-size:13px;font-weight:600;text-align:center;margin-bottom:10px;color:#3d3428;border-bottom:0.5px solid #ddd;padding-bottom:8px}}
.health-item{{font-size:12px;line-height:1.65;margin-bottom:8px;color:#444;padding-left:4px}}
.alert-ok{{color:#27ae60}}
.alert-warn{{color:#e67e22}}
.alert-bad{{color:#c0392b}}
.donuts-row{{display:flex;gap:8px;padding:12px;background:#fdfcfb}}
.donut-wrap{{flex:1;min-width:0;text-align:center;overflow:hidden}}
.donut-label{{font-size:11px;font-weight:600;color:#555;margin-bottom:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.donut-sub{{font-size:11px;color:#888;margin-top:4px}}
.p2-filters{{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:16px;background:#fff;padding:12px 16px;border-radius:10px;border:0.5px solid #ddd}}
.p2-filters label{{font-size:12px;color:#888;font-weight:600}}
.multisel{{position:relative;display:inline-block}}
.multisel-btn{{background:#f0ede8;border:0.5px solid #ccc;border-radius:6px;padding:5px 12px;font-size:12px;cursor:pointer;display:flex;align-items:center;gap:6px;min-width:120px;justify-content:space-between;color:#333}}
.multisel-btn:hover{{background:#e8e4de}}
.multisel-panel{{display:none;position:absolute;top:calc(100% + 4px);left:0;z-index:200;background:#fff;border:0.5px solid #ccc;border-radius:8px;padding:6px;box-shadow:0 4px 14px rgba(0,0,0,0.12);min-width:140px}}
.multisel.open .multisel-panel{{display:block}}
.multisel-item{{display:flex;align-items:center;gap:7px;padding:5px 8px;font-size:12px;cursor:pointer;border-radius:5px;color:#333}}
.multisel-item:hover{{background:#f0ede8}}
.multisel-item input{{cursor:pointer;accent-color:#3d3428}}
.multisel-item.disabled{{opacity:.4;cursor:not-allowed}}
.multisel-item.disabled input{{pointer-events:none}}
select.date-sel{{background:#f0ede8;border:0.5px solid #ccc;border-radius:6px;padding:5px 10px;font-size:12px;cursor:pointer}}
.range-wrap{{display:flex;flex-direction:column;gap:3px;min-width:180px}}
.range-wrap .range-lbl{{font-size:11px;color:#888;display:flex;justify-content:space-between}}
.dual-range{{position:relative;height:18px;width:100%}}
.dual-range input[type=range]{{position:absolute;width:100%;height:0;background:none;pointer-events:none;-webkit-appearance:none;appearance:none;top:50%}}
.dual-range input[type=range]::-webkit-slider-thumb{{pointer-events:all;width:14px;height:14px;border-radius:50%;background:#a855c8;border:none;cursor:pointer;-webkit-appearance:none;appearance:none;margin-top:0}}
.dual-range input[type=range]::-moz-range-thumb{{pointer-events:all;width:14px;height:14px;border-radius:50%;background:#a855c8;border:none;cursor:pointer}}
.dual-range-bg{{position:absolute;height:4px;background:#e0d8e8;border-radius:2px;top:50%;transform:translateY(-50%);width:100%}}
.dual-range-fill{{position:absolute;height:4px;background:#a855c8;border-radius:2px;top:50%;transform:translateY(-50%)}}
.p2-layout{{display:grid;grid-template-columns:1fr 300px;gap:16px}}
.charts-col{{display:flex;flex-direction:column;gap:14px}}
.chart-card{{background:#fff;border-radius:10px;border:0.5px solid #ddd;padding:14px}}
.chart-card h3{{font-size:13px;font-weight:600;color:#3d3428;margin-bottom:6px}}
.chart-card .legend{{display:flex;gap:14px;margin-bottom:8px;font-size:12px;color:#666}}
.chart-card .legend span{{display:flex;align-items:center;gap:4px}}
.chart-card .legend b{{width:10px;height:10px;border-radius:2px;display:inline-block}}
.table-card{{background:#fff;border-radius:10px;border:0.5px solid #ddd;overflow:hidden}}
.table-card h3{{font-size:13px;font-weight:600;color:#3d3428;padding:12px 14px;border-bottom:0.5px solid #eee}}
.rec-table{{width:100%;font-size:11px;border-collapse:collapse}}
.rec-table th{{background:#f8f6f3;padding:7px 10px;text-align:left;font-weight:600;color:#555;border-bottom:0.5px solid #eee}}
.rec-table td{{padding:6px 10px;border-bottom:0.5px solid #f0ede8;color:#444}}
.rec-table tr:last-child td{{border-bottom:none}}
.rec-table tr:hover td{{background:#f8f6f3}}
.badge{{font-size:10px;padding:2px 7px;border-radius:10px;font-weight:600}}
.badge-lily{{background:#fde9d9;color:#c0501a}}
.badge-momo{{background:#ddeeff;color:#1a5fa0}}
.act-feeder{{color:#8b6914}}
.act-litter{{color:#6b4c8b}}
.act-water{{color:#1a6b8b}}
.table-scroll{{overflow-y:auto;max-height:660px}}
.p3-grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.p3-full{{grid-column:1/-1}}
.comparison-card{{background:#fff;border-radius:10px;border:0.5px solid #ddd;padding:16px}}
.comparison-card h3{{font-size:14px;font-weight:600;color:#3d3428;margin-bottom:12px}}
.fun-stats{{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:4px}}
.fun-stat{{background:#f8f6f3;border-radius:8px;padding:10px 14px}}
.fun-stat .metric{{font-size:11px;color:#888;margin-bottom:4px}}
.fun-stat .vals{{display:flex;justify-content:space-between;align-items:center}}
.hm-wrap{{display:flex;justify-content:center}}
.hm-block{{min-width:0}}
.hm-block h4{{font-size:13px;font-weight:600;margin-bottom:8px;text-align:center}}
.hm-table{{display:grid;gap:2px}}
.hm-cell{{border-radius:2px;transition:opacity .15s}}
.hm-cell:hover{{opacity:0.7;cursor:default}}
.hm-axis-labels{{display:flex;gap:2px;margin-bottom:2px;padding-left:28px}}
.hm-axis-label{{font-size:9px;color:#999;text-align:center;flex:1}}
.hm-row{{display:flex;gap:2px;align-items:center}}
.hm-row-label{{font-size:10px;color:#888;width:26px;text-align:right;margin-right:2px;flex-shrink:0}}
.hm-legend{{display:flex;align-items:center;gap:6px;justify-content:flex-end;margin-top:8px;font-size:10px;color:#999}}
.hm-legend-bar{{display:flex;gap:1px}}
.fun-stat .v{{font-size:16px;font-weight:600}}
.fun-stat .v.lily{{color:#e8834a}}
.fun-stat .v.momo{{color:#4a90d9}}
.winner-badge{{font-size:10px;padding:2px 8px;border-radius:10px;background:#e8f5e9;color:#2e7d32;font-weight:600}}
</style>
</head>
<body>
<div class="header">
  <h1>Lily and Momo Purr-formance Review</h1>
  <span class="ts">Last Update At: {LAST_FMT} 11:59:59 PM</span>
</div>
<div class="nav">
  <button class="active" onclick="showPage(1)">Overview</button>
  <button onclick="showPage(2)">Trends</button>
  <button onclick="showPage(3)">Who's the Top Cat?</button>
</div>

<div id="page1" class="page active">
  <div class="thresh-bar">
    <label>Goal Settings:</label>
    <select id="thresh-cat-sel" onchange="onThreshCatChange()">
      <option value="Lily">Lily</option>
      <option value="Momo">Momo</option>
    </select>
    <div class="thresh-field">Food goal: <input type="number" id="thresh-food" min="10" max="200" value="60" onchange="applyThresholds()"> <span>g/day</span></div>
    <div class="thresh-field">Water goal: <input type="number" id="thresh-water" min="50" max="500" value="200" onchange="applyThresholds()"> <span>ml/day</span></div>
  </div>
  <div class="slicer-bar">
    <label>Period:</label>
    <button class="slicer-btn active" onclick="setSlicer('today',this)">Today</button>
    <button class="slicer-btn" onclick="setSlicer('yesterday',this)">Yesterday</button>
    <button class="slicer-btn" onclick="setSlicer('lastweek',this)">Last Week (avg/day)</button>
    <div style="margin-left:auto;display:flex;align-items:center;gap:6px">
      <label>Cat:</label>
      <div class="multisel" id="p1-cats">
        <button class="multisel-btn" type="button" onclick="toggleMultiSel('p1-cats')">
          <span id="p1-cats-label">All</span><span>▾</span>
        </button>
        <div class="multisel-panel" id="p1-cats-panel"></div>
      </div>
    </div>
  </div>
  <div class="two-col" id="p1-cat-grid">
    <div class="cat-card" data-cat="Lily">
      <div class="cat-card-header lily">Lily</div>
      <div class="kpi-compact">
        <div class="kpi-box">
          <div class="kpi-lbl">Feeder Visit</div>
          <div class="kpi-v" id="l-fv">-</div>
          <div class="kpi-unit" id="l-fv-u"></div>
        </div>
        <div class="kpi-box">
          <div class="kpi-lbl">Litter Box Visit</div>
          <div class="kpi-v" id="l-lv">-</div>
          <div class="kpi-unit" id="l-lv-u"></div>
        </div>
        <div class="kpi-box">
          <div class="kpi-lbl">Water Intake</div>
          <div class="kpi-v" id="l-wv">-</div>
          <div class="kpi-unit" id="l-wv-u"></div>
        </div>
      </div>
      <div class="cat-body">
        <div class="cat-photo" id="lily-photo"><img src="Lily.jpg" alt="Lily"></div>
        <div class="health-box">
          <h4>Health Insights and Alert</h4>
          <div id="lily-llm-summary" style="font-size:12px;color:#444;line-height:1.8;background:#f8f6f3;border-radius:8px;padding:10px 12px;border-left:3px solid #e8834a"></div>
        </div>
      </div>
      <div class="donuts-row">
        <div class="donut-wrap">
          <div class="donut-label">Food Goal (60g/day)</div>
          <div style="position:relative;height:130px"><canvas id="lily-food-donut" role="img" aria-label="Lily food intake vs 60g daily goal"></canvas></div>
          <div class="donut-sub" id="lily-food-sub"></div>
        </div>
        <div class="donut-wrap">
          <div class="donut-label">Water Goal (200ml/day)</div>
          <div style="position:relative;height:130px"><canvas id="lily-water-donut" role="img" aria-label="Lily water intake vs 200ml daily goal"></canvas></div>
          <div class="donut-sub" id="lily-water-sub"></div>
        </div>
      </div>
    </div>
    <div class="cat-card" data-cat="Momo">
      <div class="cat-card-header momo">Momo</div>
      <div class="kpi-compact">
        <div class="kpi-box">
          <div class="kpi-lbl">Feeder Visit</div>
          <div class="kpi-v" id="m-fv">-</div>
          <div class="kpi-unit" id="m-fv-u"></div>
        </div>
        <div class="kpi-box">
          <div class="kpi-lbl">Litter Box Visit</div>
          <div class="kpi-v" id="m-lv">-</div>
          <div class="kpi-unit" id="m-lv-u"></div>
        </div>
        <div class="kpi-box">
          <div class="kpi-lbl">Water Intake</div>
          <div class="kpi-v" id="m-wv">-</div>
          <div class="kpi-unit" id="m-wv-u"></div>
        </div>
      </div>
      <div class="cat-body">
        <div class="cat-photo" id="momo-photo"><img src="Momo.jpg" alt="Momo"></div>
        <div class="health-box">
          <h4>Health Insights and Alert</h4>
          <div id="momo-llm-summary" style="font-size:12px;color:#444;line-height:1.8;background:#f8f6f3;border-radius:8px;padding:10px 12px;border-left:3px solid #4a90d9"></div>
        </div>
      </div>
      <div class="donuts-row">
        <div class="donut-wrap">
          <div class="donut-label">Food Goal (60g/day)</div>
          <div style="position:relative;height:130px"><canvas id="momo-food-donut" role="img" aria-label="Momo food intake vs 60g daily goal"></canvas></div>
          <div class="donut-sub" id="momo-food-sub"></div>
        </div>
        <div class="donut-wrap">
          <div class="donut-label">Water Goal (200ml/day)</div>
          <div style="position:relative;height:130px"><canvas id="momo-water-donut" role="img" aria-label="Momo water intake vs 200ml daily goal"></canvas></div>
          <div class="donut-sub" id="momo-water-sub"></div>
        </div>
      </div>
    </div>
  </div>
</div>

<div id="page2" class="page">
  <div class="p2-filters">
    <label>Date Range:</label>
    <select class="date-sel" id="date-range" onchange="onDropdownChange()">
      <option value="7">Last 7 days</option>
      <option value="30" selected>Last 30 days</option>
      <option value="90">Last 3 months</option>
      <option value="365">All (1 year)</option>
    </select>
    <div class="range-wrap">
      <div class="dual-range">
        <div class="dual-range-bg"></div>
        <div class="dual-range-fill" id="range-fill"></div>
        <input type="range" id="range-start" min="0" value="0" oninput="onRangeInput('start')">
        <input type="range" id="range-end"   min="0" value="0" oninput="onRangeInput('end')">
      </div>
      <div class="range-lbl"><span id="range-lbl-start"></span><span id="range-lbl-end"></span></div>
    </div>
    <div style="display:flex;align-items:center;gap:6px;margin-left:16px">
      <label>Cats:</label>
      <div class="multisel" id="p2-cats">
        <button class="multisel-btn" type="button" onclick="toggleMultiSel('p2-cats')">
          <span id="p2-cats-label">Lily, Momo</span><span>▾</span>
        </button>
        <div class="multisel-panel" id="p2-cats-panel"></div>
      </div>
    </div>
  </div>
  <div class="p2-layout">
    <div class="charts-col">
      <div class="chart-card">
        <h3>Food Consumption (g/day)</h3>
        <div class="legend" id="feeder-legend"></div>
        <div style="position:relative;height:160px"><canvas id="feeder-chart" role="img" aria-label="Daily food consumption in grams for Lily and Momo with 50g threshold line"></canvas></div>
      </div>
      <div class="chart-card">
        <h3>Water Intake (ml/day)</h3>
        <div class="legend" id="water-legend"></div>
        <div style="position:relative;height:160px"><canvas id="water-chart" role="img" aria-label="Daily water intake in ml for Lily and Momo with 200ml threshold line"></canvas></div>
      </div>
      <div class="chart-card">
        <h3>Litter Box Visits (count)</h3>
        <div class="legend" id="litter-legend"></div>
        <div style="position:relative;height:160px"><canvas id="litter-chart" role="img" aria-label="Daily litter box visit counts with peak value highlighted as potential health signal"></canvas></div>
      </div>
    </div>
    <div class="table-card">
      <h3 id="rec-hdr">Recent Records</h3>
      <div class="table-scroll">
        <table class="rec-table">
          <thead><tr><th>Name</th><th>Activity</th><th>Time</th></tr></thead>
          <tbody id="rec-tbody"></tbody>
        </table>
      </div>
    </div>
  </div>
</div>

<div id="page3" class="page">
  <div class="p3-grid">
    <div class="comparison-card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
        <h3 style="margin:0">Overall Profile (normalized 0–100)</h3>
        <div class="multisel" id="p3-radar-cats">
          <button class="multisel-btn" type="button" onclick="toggleMultiSel('p3-radar-cats')">
            <span id="p3-radar-cats-label">Lily, Momo</span><span>▾</span>
          </button>
          <div class="multisel-panel" id="p3-radar-cats-panel"></div>
        </div>
      </div>
      <div style="position:relative;height:265px"><canvas id="radar-chart" role="img" aria-label="Radar chart comparing cats across multiple health metrics"></canvas></div>
    </div>
    <div class="comparison-card">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:10px">
        <h3 style="margin:0;padding-top:2px">Cat Rankings</h3>
        <div style="display:flex;flex-direction:column;gap:5px;align-items:flex-end">
          <div style="display:flex;align-items:center;gap:6px">
            <span style="font-size:11px;color:#888;font-weight:600;width:44px;text-align:right">Rank by</span>
            <select id="rank-metric" onchange="renderRankingChart()" style="background:#f0ede8;border:0.5px solid #ccc;border-radius:6px;padding:4px 8px;font-size:12px;cursor:pointer">
              <option value="0">Avg daily food (g)</option>
              <option value="1">Avg daily water (ml)</option>
              <option value="2">Litter visits / day</option>
              <option value="3">Feeder visits / day</option>
            </select>
          </div>
          <div style="display:flex;align-items:center;gap:6px">
            <span style="font-size:11px;color:#888;font-weight:600;width:44px;text-align:right">Show</span>
            <select id="rank-show" onchange="renderRankingChart()" style="background:#f0ede8;border:0.5px solid #ccc;border-radius:6px;padding:4px 8px;font-size:12px;cursor:pointer">
              <option value="top-3">Top 3</option>
              <option value="top-5">Top 5</option>
              <option value="top-10" selected>Top 10</option>
              <option value="bottom-3">Bottom 3</option>
              <option value="bottom-5">Bottom 5</option>
              <option value="bottom-10">Bottom 10</option>
              <option value="all">All</option>
            </select>
          </div>
        </div>
      </div>
      <div style="font-size:11px;color:#aaa;margin-bottom:8px">Based on date range from Monitor page</div>
      <div style="position:relative;height:200px"><canvas id="ranking-chart" role="img" aria-label="Horizontal bar chart ranking cats by selected metric"></canvas></div>
    </div>
    <div class="comparison-card">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:14px">
        <h3 style="margin:0">Activity Heatmap</h3>
        <div style="display:flex;align-items:center;gap:12px">
          <div style="display:flex;align-items:center;gap:6px">
            <span style="font-size:11px;color:#888;font-weight:600">Cat</span>
            <select id="hm-cat" onchange="renderHeatmaps()" style="background:#f0ede8;border:0.5px solid #ccc;border-radius:6px;padding:4px 8px;font-size:12px;cursor:pointer"></select>
          </div>
          <div style="display:flex;align-items:center;gap:6px">
            <span style="font-size:11px;color:#888;font-weight:600">Activity</span>
            <select id="hm-activity" onchange="renderHeatmaps()" style="background:#f0ede8;border:0.5px solid #ccc;border-radius:6px;padding:4px 8px;font-size:12px;cursor:pointer">
              <option value="feeder">Feeder</option>
              <option value="litter">Litter</option>
              <option value="water">Water</option>
            </select>
          </div>
        </div>
      </div>
      <div id="hm-wrap" style="display:flex;justify-content:center"></div>
    </div>
    <div class="comparison-card">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:14px">
        <h3 style="margin:0">Goal Hit Rate</h3>
        <div style="display:flex;align-items:center;gap:6px">
          <span style="font-size:11px;color:#888;font-weight:600">Cat</span>
          <select id="ghr-cat" onchange="renderGoalHitRate()" style="background:#f0ede8;border:0.5px solid #ccc;border-radius:6px;padding:4px 8px;font-size:12px;cursor:pointer"></select>
        </div>
      </div>
      <div style="font-size:11px;color:#aaa;margin-bottom:12px">Date range from Monitor page · thresholds from Overview</div>
      <div id="goal-hit-wrap"></div>
    </div>
  </div>
</div>

<script>
const DATA = {D};
const RECENT = {R};
const ALL_DATES = {DATES};
const LAST_DATE = '{LAST}';
const HEATMAP = {HM};
const LLM_SUMMARIES = {SUMMARIES};

const ALL_CATS = Object.keys(DATA);
const CAT_PALETTE = ['#e8834a','#4a90d9','#27ae60','#9b59b6','#e74c3c','#f39c12'];
const CAT_FILLS   = ['rgba(232,131,74,0.7)','rgba(74,144,217,0.7)','rgba(39,174,96,0.7)','rgba(155,89,182,0.7)','rgba(231,76,60,0.7)','rgba(243,156,18,0.7)'];
function catColor(cat)  {{ return CAT_PALETTE[ALL_CATS.indexOf(cat) % CAT_PALETTE.length]; }}
function catFill(cat)   {{ return CAT_FILLS[ALL_CATS.indexOf(cat) % CAT_FILLS.length]; }}

const LILY_COLOR = catColor('Lily');
const MOMO_COLOR = catColor('Momo');
const LILY_BG    = catFill('Lily');
const MOMO_BG    = catFill('Momo');

let charts = {{}};
let currentSlicer  = 'today';
let currentDateRange = ALL_DATES.slice(-30);

const RANK_METRICS = [
  {{label:'Avg daily food (g)',   key:'fg', fmt: v => v.toFixed(1)+'g'}},
  {{label:'Avg daily water (ml)', key:'wm', fmt: v => v.toFixed(0)+'ml'}},
  {{label:'Litter visits/day',    key:'lv', fmt: v => v.toFixed(1)}},
  {{label:'Feeder visits/day',    key:'fv', fmt: v => v.toFixed(1)}},
];

const thresholds = {{
  Lily: {{ food: 60, water: 200 }},
  Momo: {{ food: 60, water: 200 }},
}};

function onThreshCatChange() {{
  const cat = document.getElementById('thresh-cat-sel').value;
  document.getElementById('thresh-food').value  = thresholds[cat].food;
  document.getElementById('thresh-water').value = thresholds[cat].water;
}}
function applyThresholds() {{
  const cat = document.getElementById('thresh-cat-sel').value;
  thresholds[cat].food  = parseFloat(document.getElementById('thresh-food').value)  || 60;
  thresholds[cat].water = parseFloat(document.getElementById('thresh-water').value) || 200;
  updateKPIs();
}}

function onThreshCatChange2() {{
  const cat = document.getElementById('thresh-cat-sel2').value;
  document.getElementById('thresh-food2').value  = thresholds[cat].food;
  document.getElementById('thresh-water2').value = thresholds[cat].water;
}}
function applyThresholds2() {{
  const cat = document.getElementById('thresh-cat-sel2').value;
  thresholds[cat].food  = parseFloat(document.getElementById('thresh-food2').value)  || 60;
  thresholds[cat].water = parseFloat(document.getElementById('thresh-water2').value) || 200;
  renderPage2();
}}



function dv(cat, date, key) {{
  return DATA[cat]?.[date]?.[key] ?? 0;
}}

function getRange(days) {{
  return ALL_DATES.slice(-parseInt(days));
}}

function weekAvg(cat, endIdx, metric) {{
  const slice = ALL_DATES.slice(Math.max(0, endIdx - 7), endIdx);
  if (!slice.length) return 0;
  return slice.reduce((s, dt) => s + dv(cat, dt, metric), 0) / slice.length;
}}

function stdDev(vals) {{
  const mean = vals.reduce((a, b) => a + b, 0) / vals.length;
  return Math.sqrt(vals.reduce((s, v) => s + (v - mean) ** 2, 0) / vals.length);
}}

function setSlicer(mode, btn) {{
  currentSlicer = mode;
  document.querySelectorAll('.slicer-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  updateKPIs();
}}

function getSlicerVal(cat, metric) {{
  const lastIdx = ALL_DATES.length - 1;
  if (currentSlicer === 'today')     return dv(cat, ALL_DATES[lastIdx], metric);
  if (currentSlicer === 'yesterday') return dv(cat, ALL_DATES[lastIdx - 1], metric);
  return weekAvg(cat, lastIdx, metric);
}}

function updateKPIs() {{
  const isWeek = currentSlicer === 'lastweek';
  for (const [pfx, cat] of [['l','Lily'],['m','Momo']]) {{
    const fv = getSlicerVal(cat, 'fv');
    const lv = getSlicerVal(cat, 'lv');
    const wv = getSlicerVal(cat, 'wv');
    document.getElementById(`${{pfx}}-fv`).textContent = isWeek ? fv.toFixed(1) : fv;
    document.getElementById(`${{pfx}}-lv`).textContent = isWeek ? lv.toFixed(1) : lv;
    document.getElementById(`${{pfx}}-wv`).textContent = isWeek ? wv.toFixed(1) : wv;
    document.getElementById(`${{pfx}}-fv-u`).textContent = isWeek ? 'visits/day avg' : 'visits';
    document.getElementById(`${{pfx}}-lv-u`).textContent = isWeek ? 'visits/day avg' : 'visits';
    document.getElementById(`${{pfx}}-wv-u`).textContent = isWeek ? 'visits/day avg' : 'visits';

    const fg = getSlicerVal(cat, 'fg');
    const wm = getSlicerVal(cat, 'wm');
    const fGoal = thresholds[cat].food;
    const wGoal = thresholds[cat].water;
    const fPct = (fg / fGoal) * 100;
    const wPct = (wm / wGoal) * 100;
    const pfxLow = cat.toLowerCase();
    makeDonut(`${{pfxLow}}-food-donut`, fPct, cat === 'Lily' ? LILY_COLOR : MOMO_COLOR);
    makeDonut(`${{pfxLow}}-water-donut`, wPct, cat === 'Lily' ? LILY_COLOR : MOMO_COLOR);
    const periodLabel = currentSlicer === 'today' ? 'today' : currentSlicer === 'yesterday' ? 'yesterday' : '7-day avg';
    document.getElementById(`${{pfxLow}}-food-sub`).textContent = `${{fg.toFixed(1)}}g / ${{fGoal}}g goal (${{periodLabel}})`;
    document.getElementById(`${{pfxLow}}-water-sub`).textContent = `${{wm.toFixed(0)}}ml / ${{wGoal}}ml goal (${{periodLabel}})`;
    document.getElementById(`${{pfxLow}}-food-donut`).closest('.donut-wrap').querySelector('.donut-label').textContent = `Food Goal (${{fGoal}}g/day)`;
    document.getElementById(`${{pfxLow}}-water-donut`).closest('.donut-wrap').querySelector('.donut-label').textContent = `Water Goal (${{wGoal}}ml/day)`;
  }}
}}

function makeAlert(html, cls) {{
  return `<div class="health-item ${{cls}}">${{html}}</div>`;
}}

function buildAlerts(cat) {{
  const lastIdx = ALL_DATES.length - 1;
  const last7 = ALL_DATES.slice(-7);
  const prev7 = ALL_DATES.slice(-14, -7);

  const fvLast7 = last7.map(dt => dv(cat, dt, 'fv'));
  const lvLast7 = last7.map(dt => dv(cat, dt, 'lv'));

  const fvSd = stdDev(fvLast7).toFixed(1);
  const lvSd = stdDev(lvLast7).toFixed(1);
  const fvSdOk = parseFloat(fvSd) <= 2.5;
  const lvSdHigh = parseFloat(lvSd) >= 1.0;

  const fvCurr = fvLast7.reduce((a,b)=>a+b,0)/7;
  const fvPrev = prev7.reduce((s,dt)=>s+dv(cat,dt,'fv'),0)/7;
  const fvWow = fvPrev > 0 ? ((fvCurr-fvPrev)/fvPrev*100).toFixed(1) : 0;

  const lvCurr = lvLast7.reduce((a,b)=>a+b,0)/7;
  const lvPrev = prev7.reduce((s,dt)=>s+dv(cat,dt,'lv'),0)/7;
  const lvWow = lvPrev > 0 ? ((lvCurr-lvPrev)/lvPrev*100).toFixed(1) : 0;

  const fvArrow = fvWow >= 0 ? '&#8599;' : '&#8600;';
  const lvArrow = lvWow >= 0 ? '&#8599;' : '&#8600;';

  let alerts = '';
  alerts += makeAlert(
    `Past 7 days: Feeder <span class="${{fvSdOk?'alert-ok':'alert-warn'}}">${{fvSdOk?'&#10003;':'&#9888;'}} consistent (SD=${{fvSd}})</span> &nbsp;|&nbsp; Litter variation <span class="${{lvSdHigh?'alert-warn':'alert-ok'}}">${{lvSdHigh?'&#9888;':'&#10003;'}} SD=${{lvSd}}</span>`,
    ''
  );
  alerts += makeAlert(
    `WoW Feeder ${{fvArrow}} ${{Math.abs(fvWow)}}% &nbsp;|&nbsp; Litter ${{lvArrow}} ${{Math.abs(lvWow)}}%`,
    ''
  );

  const isLitterHigh = lvCurr > 2.5;
  const tag = cat === 'Lily' ? 'Senior' : 'Young adult';
  alerts += isLitterHigh
    ? makeAlert(`${{tag}} Health Alert: &#128064; Litter up (${{lvCurr.toFixed(1)}}/day) — monitor for kidney/UTI`, 'alert-warn')
    : makeAlert(`${{tag}} Health Alert: <span class="alert-ok">&#10003; No alert</span>`, '');

  const todayWm = dv(cat, ALL_DATES[lastIdx], 'wm');
  alerts += todayWm < 100
    ? makeAlert(`Hydration Alert: &#128167; Only ${{todayWm.toFixed(0)}}ml today — below 200ml goal`, 'alert-bad')
    : makeAlert(`Hydration Alert: <span class="alert-ok">&#10003; ${{todayWm.toFixed(0)}}ml today</span>`, '');

  return alerts;
}}

const centerTextPlugin = {{
  id: 'centerText',
  afterDraw(chart) {{
    if (chart.config.type !== 'doughnut') return;
    const {{ctx, chartArea}} = chart;
    if (!chartArea) return;
    const cx = (chartArea.left + chartArea.right) / 2;
    const cy = (chartArea.top + chartArea.bottom) / 2;
    const pct = chart.data.datasets[0]._realPct ?? chart.data.datasets[0].data[0];
    const color = (pct >= 90 && pct <= 110) ? '#27ae60'
                : (pct >= 60 && pct <= 130)  ? '#e67e22'
                : '#c0392b';
    ctx.save();
    ctx.font = 'bold 18px system-ui';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = color;
    ctx.fillText(Math.round(pct) + '%', cx, cy - 6);
    ctx.font = '10px system-ui';
    ctx.fillStyle = '#888';
    ctx.fillText('of goal', cx, cy + 10);
    ctx.restore();
  }}
}};
Chart.register(centerTextPlugin);

function makeDonut(id, pct, color) {{
  const capped = Math.min(pct, 100);
  if (charts[id]) charts[id].destroy();
  charts[id] = new Chart(document.getElementById(id), {{
    type: 'doughnut',
    data: {{ datasets: [{{ data: [capped, 100-capped], _realPct: pct, backgroundColor: [color, '#e8e8e8'], borderWidth: 0 }}] }},
    options: {{ responsive:true, maintainAspectRatio:false, cutout:'68%',
      plugins: {{ legend:{{display:false}}, tooltip:{{enabled:false}} }} }}
  }});
}}

function onP1CatsChange() {{ filterP1Cat(); }}

function filterP1Cat() {{
  const selected = getMultiSel('p1-cats');
  const active = selected.length ? selected : ALL_CATS;
  const grid = document.getElementById('p1-cat-grid');
  const cards = grid.querySelectorAll('.cat-card');
  let visible = 0;
  cards.forEach(card => {{
    const show = active.includes(card.dataset.cat);
    card.style.display = show ? '' : 'none';
    if (show) visible++;
  }});
  const cols = visible <= 1 ? '1fr' : visible === 3 ? '1fr 1fr 1fr' : '1fr 1fr';
  grid.style.gridTemplateColumns = cols;
}}

let p1Inited = false;
function renderPage1() {{
  if (!p1Inited) {{ buildMultiSel('p1-cats', ALL_CATS, 3, 'onP1CatsChange'); p1Inited = true; }}
  ALL_CATS.forEach(cat => {{
    const key = cat.toLowerCase();
    const el = document.getElementById(`${{key}}-llm-summary`);
    if (!el) return;
    const text = LLM_SUMMARIES[cat] || '';
    el.innerHTML = '';
    el.style.display = text ? '' : 'none';
    text.split('\\n').filter(l => l.trim()).forEach(l => {{
      const d = document.createElement('div');
      d.style.marginBottom = '4px';
      d.textContent = l;
      el.appendChild(d);
    }});
  }});
  updateKPIs();
  filterP1Cat();
}}

let sliderInited = false;

function fmtMonth(dateStr) {{
  const [y,m] = dateStr.split('-');
  return ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][parseInt(m)-1] + ' ' + y;
}}

function initRangeSlider() {{
  const max = ALL_DATES.length - 1;
  const rs = document.getElementById('range-start');
  const re = document.getElementById('range-end');
  rs.max = max; re.max = max;
  rs.value = max - 29;
  re.value = max;
  updateRangeFill();
  sliderInited = true;
}}

function updateRangeFill() {{
  const max = ALL_DATES.length - 1;
  const s = parseInt(document.getElementById('range-start').value);
  const e = parseInt(document.getElementById('range-end').value);
  const pctS = s / max * 100;
  const pctE = e / max * 100;
  document.getElementById('range-fill').style.left  = pctS + '%';
  document.getElementById('range-fill').style.width = (pctE - pctS) + '%';
  document.getElementById('range-lbl-start').textContent = fmtMonth(ALL_DATES[s]);
  document.getElementById('range-lbl-end').textContent   = fmtMonth(ALL_DATES[e]);
}}

function onRangeInput(which) {{
  let s = parseInt(document.getElementById('range-start').value);
  let e = parseInt(document.getElementById('range-end').value);
  if (s > e) {{
    if (which === 'start') {{ s = e; document.getElementById('range-start').value = s; }}
    else                   {{ e = s; document.getElementById('range-end').value   = e; }}
  }}
  updateRangeFill();
  renderPage2Charts(ALL_DATES.slice(s, e + 1));
}}

function onDropdownChange() {{
  const days = parseInt(document.getElementById('date-range').value);
  const max  = ALL_DATES.length - 1;
  const s    = Math.max(0, max - days + 1);
  document.getElementById('range-start').value = s;
  document.getElementById('range-end').value   = max;
  updateRangeFill();
  renderPage2Charts(ALL_DATES.slice(s, max + 1));
}}

function toggleMultiSel(id) {{
  document.getElementById(id).classList.toggle('open');
}}
document.addEventListener('click', e => {{
  document.querySelectorAll('.multisel.open').forEach(el => {{
    if (!el.contains(e.target)) el.classList.remove('open');
  }});
}});
function buildMultiSel(id, selected, maxN, cbName) {{
  const panel = document.getElementById(id+'-panel');
  panel.innerHTML = ALL_CATS.map(cat => {{
    const chk = selected.includes(cat) ? 'checked' : '';
    return `<label class="multisel-item"><input type="checkbox" value="${{cat}}" ${{chk}} onchange="onMultiSelChange('${{id}}')"> ${{cat}}</label>`;
  }}).join('');
  panel.dataset.max = maxN;
  panel.dataset.cb  = cbName;
  refreshMultiSel(id);
}}
function onMultiSelChange(id) {{
  refreshMultiSel(id);
  const cb = document.getElementById(id+'-panel').dataset.cb;
  if (cb) window[cb]();
}}
function refreshMultiSel(id) {{
  const panel  = document.getElementById(id+'-panel');
  const maxN   = parseInt(panel.dataset.max || 2);
  const checks = [...panel.querySelectorAll('input')];
  const n      = checks.filter(c=>c.checked).length;
  checks.forEach(c => {{
    const lbl = c.closest('.multisel-item');
    if (!c.checked && n >= maxN) {{ lbl.classList.add('disabled');    c.disabled = true; }}
    else                          {{ lbl.classList.remove('disabled'); c.disabled = false; }}
  }});
  const names = checks.filter(c=>c.checked).map(c=>c.value);
  document.getElementById(id+'-label').textContent = names.length ? names.join(', ') : 'Select cats';
}}
function getMultiSel(id) {{
  return [...document.querySelectorAll(`#${{id}}-panel input:checked`)].map(c=>c.value);
}}
function onP2CatsChange()    {{ renderPage2(); }}
function onRadarCatsChange() {{ renderRadarChart(); }}

function destroyChart(id) {{
  if (charts[id]) {{ charts[id].destroy(); delete charts[id]; }}
}}

function makeLegend(id, items) {{
  document.getElementById(id).innerHTML = items.map(([color, label]) =>
    `<span><b style="background:${{color}}"></b>${{label}}</span>`
  ).join('');
}}

function aggregateForRange(dates, days) {{
  if (dates.length < 90) {{
    return {{ labels: dates.map(d => d.slice(5)), buckets: dates.map(d => [d]), isWeekly: false }};
  }}
  const buckets = [], labels = [];
  for (let i = 0; i < dates.length; i += 7) {{
    const chunk = dates.slice(i, Math.min(i+7, dates.length));
    buckets.push(chunk);
    labels.push(chunk[0].slice(5));
  }}
  return {{ labels, buckets, isWeekly: true }};
}}

function renderPage2() {{
  if (!sliderInited) initRangeSlider();
  const s = parseInt(document.getElementById('range-start').value);
  const e = parseInt(document.getElementById('range-end').value);
  renderPage2Charts(ALL_DATES.slice(s, e + 1));
}}

function renderPage2Charts(dates) {{
  currentDateRange = dates;
  const {{labels, buckets, isWeekly}} = aggregateForRange(dates, dates.length);
  window._chartBuckets = buckets;
  const activeCatList = getMultiSel('p2-cats');
  const legendItems = [];

  const bucketSum = (cat, bkt, key) => bkt.reduce((s,dt)=>s+dv(cat,dt,key),0);

  const ds_fg = [], ds_wm = [], ds_lv = [];
  for (const cat of activeCatList) {{
    const col = cat==='Lily' ? LILY_COLOR : MOMO_COLOR;
    const bg  = cat==='Lily' ? LILY_BG    : MOMO_BG;
    legendItems.push([col, cat]);
    ds_fg.push({{ label:cat, data: buckets.map(b => Math.round(bucketSum(cat,b,'fg')/b.length)), backgroundColor:bg, borderColor:col, borderWidth:1 }});
    ds_wm.push({{ label:cat, data: buckets.map(b => Math.round(bucketSum(cat,b,'wm')/b.length)), backgroundColor:bg, borderColor:col, borderWidth:1 }});
    ds_lv.push({{ label:cat, data: buckets.map(b => parseFloat((bucketSum(cat,b,'lv')/b.length).toFixed(1))),
                  borderColor:col, backgroundColor:'transparent', tension:0.35, pointRadius:2, borderWidth:2 }});
  }}

  makeLegend('feeder-legend', legendItems);
  makeLegend('water-legend', legendItems);
  makeLegend('litter-legend', legendItems);

  function threshAnnotations(metric) {{
    const anns = {{}};
    for (const cat of activeCatList) {{
      const col = cat==='Lily' ? LILY_COLOR : MOMO_COLOR;
      const val = metric==='food' ? thresholds[cat].food : thresholds[cat].water;
      anns[`th_${{cat}}`] = {{
        type:'line', yMin:val, yMax:val,
        borderColor:col, borderWidth:1.5, borderDash:[5,4],
        label:{{ display:false }}
      }};
    }}
    return anns;
  }}

  const makeClickHandler = (activity) => (evt, elements, chart) => {{
    if (!elements.length) {{ renderRecords(null, null, null); return; }}
    const el = elements[0];
    const bucketDates = (window._chartBuckets && window._chartBuckets[el.index]) || [];
    const cat = chart.data.datasets[el.datasetIndex].label || null;
    renderRecords(bucketDates, cat, activity);
  }};

  const barOpts = (metric) => ({{
    responsive:true, maintainAspectRatio:false,
    onClick: makeClickHandler(metric === 'food' ? 'Feeder Visit' : 'Water Intake'),
    plugins: {{
      legend: {{display:false}},
      annotation: {{ annotations: threshAnnotations(metric) }}
    }},
    scales: {{
      x: {{ ticks:{{font:{{size:10}}, maxRotation:45, autoSkip: dates.length<=30}} }},
      y: {{ ticks:{{font:{{size:10}}}}, beginAtZero:true }}
    }}
  }});

  destroyChart('feeder-chart');
  charts['feeder-chart'] = new Chart(document.getElementById('feeder-chart'), {{
    type:'bar', data:{{labels, datasets:ds_fg}}, options:barOpts('food')
  }});

  destroyChart('water-chart');
  charts['water-chart'] = new Chart(document.getElementById('water-chart'), {{
    type:'bar', data:{{labels, datasets:ds_wm}}, options:barOpts('water')
  }});

  const allLvVals = ds_lv.flatMap(ds => ds.data).filter(v => isFinite(v));
  const maxLv = allLvVals.length ? Math.max(...allLvVals) : 0;
  const maxLvIdx = allLvVals.length ? allLvVals.indexOf(maxLv) % labels.length : 0;
  const peakLabel = labels[maxLvIdx] ?? '';
  const peakAnn = (allLvVals.length && peakLabel) ? {{
    peak: {{
      type:'point', xValue:peakLabel, yValue:maxLv,
      backgroundColor:'rgba(192,57,43,0.2)', radius:10,
      borderColor:'#c0392b', borderWidth:2,
      label:{{ display:true, content:`Peak: ${{maxLv.toFixed(1)}} (${{peakLabel}})`, position:'top',
               font:{{size:10}}, color:'#c0392b', backgroundColor:'rgba(255,255,255,0.85)', padding:3 }}
    }}
  }} : {{}};

  destroyChart('litter-chart');
  charts['litter-chart'] = new Chart(document.getElementById('litter-chart'), {{
    type:'line', data:{{labels, datasets:ds_lv}},
    options:{{
      responsive:true, maintainAspectRatio:false,
      onClick: makeClickHandler('Litter Box Visit'),
      plugins:{{
        legend:{{display:false}},
        annotation:{{ annotations: peakAnn }}
      }},
      scales:{{
        x:{{ticks:{{font:{{size:10}}, maxRotation:45, autoSkip:dates.length<=30}}}},
        y:{{ticks:{{font:{{size:10}}}}, beginAtZero:true, max:7}}
      }}
    }}
  }});

  renderRecords(null, null);
}}

function renderRecords(bucketDates, filterCat, filterActivity) {{
  const p2cats = getMultiSel('p2-cats');
  const hdr = document.getElementById('rec-hdr');
  const resetBtn = `<button onclick="renderRecords(null,null,null)" style="margin-left:10px;font-size:11px;padding:2px 8px;border:0.5px solid #ccc;border-radius:5px;background:#f0ede8;cursor:pointer;color:#555">Reset</button>`;

  let rows;
  if (bucketDates && bucketDates.length) {{
    const dateSet = new Set(bucketDates.map(d => d.replace(/-/g, '/')));
    rows = RECENT.filter(r => {{
      if (filterCat && r.n !== filterCat) return false;
      if (filterActivity && !r.a.includes(filterActivity.split(' ')[0])) return false;
      return dateSet.has(r.t.slice(0, 10));
    }});
    const rangeLabel = bucketDates.length === 1
      ? bucketDates[0]
      : `${{bucketDates[0]}} – ${{bucketDates[bucketDates.length-1]}}`;
    const catLabel = filterCat ? `${{filterCat}} · ` : '';
    const actLabel = filterActivity ? ` · ${{filterActivity}}` : '';
    if (rows.length) {{
      hdr.innerHTML = `Records for <strong>${{catLabel}}${{rangeLabel}}${{actLabel}}</strong>${{resetBtn}}`;
    }} else {{
      hdr.innerHTML = `⚠️ No records for <strong>${{catLabel}}${{rangeLabel}}${{actLabel}}</strong> — detailed records are only kept for the last 30 days.${{resetBtn}}`;
    }}
  }} else {{
    rows = RECENT.filter(r => p2cats.includes(r.n));
    hdr.innerHTML = `Recent Records <span style="font-size:10px;color:#aaa;font-weight:400;margin-left:6px">· click a chart point to filter by date</span>`;
  }}

  document.getElementById('rec-tbody').innerHTML = rows.slice(0,200).map(r => {{
    const nc = r.n==='Lily' ? 'badge-lily' : 'badge-momo';
    const ac = r.a.includes('Feeder') ? 'act-feeder' : r.a.includes('Litter') ? 'act-litter' : 'act-water';
    return `<tr><td><span class="badge ${{nc}}">${{r.n}}</span></td><td class="${{ac}}">${{r.a}}</td><td style="font-size:10px;color:#888">${{r.t}}</td></tr>`;
  }}).join('');
}}

function renderRadarChart() {{
  const cats = getMultiSel('p3-radar-cats');
  if (!cats.length) return;
  const avg = (cat, key) => ALL_DATES.reduce((s,d)=>s+dv(cat,d,key),0)/ALL_DATES.length;
  const keys = ['fv','fg','wm','lv'];
  const vals = {{}};
  cats.forEach(cat => {{ vals[cat] = keys.map(k => avg(cat, k)); }});
  const maxes = keys.map((_,i) => Math.max(...cats.map(cat => vals[cat][i])) || 1);
  const datasets = cats.map(cat => {{
    const col = catColor(cat);
    const r = parseInt(col.slice(1,3),16), g = parseInt(col.slice(3,5),16), b = parseInt(col.slice(5,7),16);
    return {{
      label: cat,
      data: vals[cat].map((v,i) => Math.round(v/maxes[i]*100)),
      borderColor: col, borderWidth: 2,
      backgroundColor: `rgba(${{r}},${{g}},${{b}},0.12)`,
      pointBackgroundColor: col,
    }};
  }});
  destroyChart('radar-chart');
  charts['radar-chart'] = new Chart(document.getElementById('radar-chart'), {{
    type:'radar',
    data:{{ labels:['Feeder Visits','Food (g)','Water (ml)','Litter Visits'], datasets }},
    options:{{ responsive:true, maintainAspectRatio:false,
      plugins:{{legend:{{display:true,position:'bottom',labels:{{font:{{size:11}},boxWidth:10}}}}}},
      scales:{{r:{{min:0,max:100,ticks:{{stepSize:25,font:{{size:10}}}},pointLabels:{{font:{{size:11}}}}}}}}
    }}
  }});
}}

function renderRankingChart() {{
  const metricIdx = parseInt(document.getElementById('rank-metric').value);
  const metric    = RANK_METRICS[metricIdx];
  const dates     = currentDateRange.length ? currentDateRange : ALL_DATES.slice(-30);
  const showVal   = document.getElementById('rank-show').value; // e.g. "top-5", "bottom-3", "all"

  const allSorted = ALL_CATS.map(cat => ({{
    cat, val: dates.reduce((s,d)=>s+dv(cat,d,metric.key),0) / dates.length
  }})).sort((a,b) => b.val - a.val); // descending

  let displayed;
  if (showVal === 'all') {{
    displayed = allSorted;
  }} else {{
    const [dir, nStr] = showVal.split('-');
    const n = Math.min(parseInt(nStr), allSorted.length);
    if (dir === 'top') {{
      displayed = allSorted.slice(0, n);
    }} else {{
      // bottom N: take lowest N, then re-sort descending for consistent bar layout
      displayed = allSorted.slice(-n).sort((a,b) => b.val - a.val);
    }}
  }}

  const isTop = !showVal.startsWith('bottom');
  const labels  = displayed.map((cv, i) => (isTop && i === 0) ? cv.cat + '  🏆' : cv.cat);
  const values  = displayed.map(cv => parseFloat(cv.val.toFixed(2)));
  const bgColors = displayed.map(cv => catFill(cv.cat));
  const bdColors = displayed.map(cv => catColor(cv.cat));

  destroyChart('ranking-chart');
  charts['ranking-chart'] = new Chart(document.getElementById('ranking-chart'), {{
    type:'bar',
    data:{{ labels, datasets:[{{ data:values, backgroundColor:bgColors, borderColor:bdColors, borderWidth:1, borderRadius:4 }}] }},
    options:{{
      indexAxis:'y',
      responsive:true, maintainAspectRatio:false,
      plugins:{{ legend:{{display:false}}, tooltip:{{
        callbacks:{{ label: ctx => ' ' + metric.fmt(ctx.raw) }}
      }}  }},
      scales:{{
        x:{{ ticks:{{font:{{size:11}}}}, beginAtZero:true }},
        y:{{ ticks:{{font:{{size:12, weight:'500'}}}} }}
      }}
    }}
  }});
}}

function initHeatmapCatSel() {{
  const sel = document.getElementById('hm-cat');
  if (sel.options.length > 0) return;
  ALL_CATS.forEach(cat => {{
    const opt = document.createElement('option');
    opt.value = cat; opt.textContent = cat;
    sel.appendChild(opt);
  }});
}}

function renderHeatmaps() {{
  initHeatmapCatSel();
  const cat = document.getElementById('hm-cat').value || ALL_CATS[0];
  const act = document.getElementById('hm-activity').value;

  const DAYS  = ['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
  const HOURS = Array.from({{length:24}}, (_,i) => i);
  const hourLabel = h => h === 0 ? '12a' : h < 12 ? h+'a' : h === 12 ? '12p' : (h-12)+'p';

  const ACT_COLORS = {{
    feeder: [255, 160, 80],
    litter: [155, 100, 200],
    water:  [60,  150, 210],
  }};
  const [r, g, b] = ACT_COLORS[act];

  const grid   = HEATMAP[cat][act]; // [7][24]
  const maxVal = Math.max(...grid.flat(), 1);

  const hourLabels = HOURS.map(h =>
    `<div class="hm-axis-label">${{h % 3 === 0 ? hourLabel(h) : ''}}</div>`
  ).join('');

  const rowsHtml = DAYS.map((day, d) => {{
    const cells = HOURS.map(h => {{
      const v = grid[d][h];
      const alpha = v === 0 ? 0.05 : 0.12 + 0.88 * (v / maxVal);
      const bg = `rgba(${{r}},${{g}},${{b}},${{alpha.toFixed(2)}})`;
      return `<div class="hm-cell" style="flex:1;height:26px;background:${{bg}}" title="${{day}} ${{hourLabel(h)}}: ${{v}} visits"></div>`;
    }}).join('');
    return `<div class="hm-row"><span class="hm-row-label">${{day}}</span>${{cells}}</div>`;
  }}).join('');

  const steps = 6;
  const legendBars = Array.from({{length:steps}}, (_,i) => {{
    const a = (0.05 + 0.88*(i/(steps-1))).toFixed(2);
    return `<div style="width:22px;height:10px;background:rgba(${{r}},${{g}},${{b}},${{a}});border-radius:1px"></div>`;
  }}).join('');

  document.getElementById('hm-wrap').innerHTML = `
    <div class="hm-block" style="width:100%">
      <div class="hm-axis-labels">${{hourLabels}}</div>
      ${{rowsHtml}}
      <div class="hm-legend">
        <span>Low</span>
        <div class="hm-legend-bar">${{legendBars}}</div>
        <span>High</span>
      </div>
    </div>`;
}}

function initGhrCatSel() {{
  const sel = document.getElementById('ghr-cat');
  if (sel.options.length > 0) return;
  ALL_CATS.forEach(cat => {{
    const opt = document.createElement('option');
    opt.value = cat; opt.textContent = cat;
    sel.appendChild(opt);
  }});
}}

function renderGoalHitRate() {{
  initGhrCatSel();
  const cat   = document.getElementById('ghr-cat').value || ALL_CATS[0];
  const col   = catColor(cat);
  const dates = currentDateRange.length ? currentDateRange : ALL_DATES.slice(-30);
  const total = dates.length;
  const metrics = [
    {{ label:'Food goal',  key:'fg', thKey:'food',  unit:'g/day'  }},
    {{ label:'Water goal', key:'wm', thKey:'water', unit:'ml/day' }},
  ];

  const bars = metrics.map(m => {{
    const thresh = thresholds[cat][m.thKey];
    const hits   = dates.filter(d => dv(cat,d,m.key) >= thresh).length;
    const pct    = total > 0 ? Math.round(hits/total*100) : 0;
    const barCol = pct >= 80 ? '#2e7d32' : pct >= 50 ? '#f57c00' : '#c62828';
    return `
      <div style="margin-bottom:20px">
        <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:6px">
          <span style="font-size:13px;color:#555;font-weight:600">${{m.label}}
            <span style="color:#aaa;font-size:11px;font-weight:400">&nbsp;≥${{thresh}} ${{m.unit}}</span>
          </span>
          <span style="font-size:28px;font-weight:700;color:${{barCol}}">${{pct}}%</span>
        </div>
        <div style="background:#eee;border-radius:8px;height:14px;overflow:hidden">
          <div style="height:100%;width:${{pct}}%;background:${{barCol}};border-radius:8px;transition:width .4s"></div>
        </div>
        <div style="font-size:11px;color:#aaa;margin-top:4px">${{hits}} of ${{total}} days met the goal</div>
      </div>`;
  }}).join('');

  document.getElementById('goal-hit-wrap').innerHTML = `
    <div style="background:#f8f6f3;border-radius:10px;padding:18px 20px">
      <div style="font-size:15px;font-weight:700;color:${{col}};margin-bottom:16px">${{cat}}</div>
      ${{bars}}
    </div>`;
}}

function renderPage3() {{
  renderRadarChart();
  renderRankingChart();
  renderHeatmaps();
  renderGoalHitRate();
}}

function showPage(n) {{
  document.querySelectorAll('.page').forEach((p,i) => p.classList.toggle('active', i+1===n));
  document.querySelectorAll('.nav button').forEach((b,i) => b.classList.toggle('active', i+1===n));
  if (n===2) {{
    if (!sliderInited) {{
      buildMultiSel('p2-cats', ALL_CATS, 2, 'onP2CatsChange');
      initRangeSlider();
    }}
    renderPage2();
  }}
  if (n===3) {{
    buildMultiSel('p3-radar-cats', ALL_CATS, 2, 'onRadarCatsChange');
    renderPage3();
  }}
}}

renderPage1();
</script>
</body>
</html>"""

with open('dashboard.html', 'w', encoding='utf-8') as f:
    f.write(html)

print("dashboard.html generated successfully")
