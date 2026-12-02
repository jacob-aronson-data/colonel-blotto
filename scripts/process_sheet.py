import os
import json
from datetime import datetime, timezone
import pandas as pd

SHEET_ID = "1WiqeCTgi8VathQgTIDaBZHw0LfBuE3MNlB6s1hpc9SQ"
# Replace with your Form Responses 1 gid if it is not the leftmost tab (e.g., "&gid=123456789")
GID_PARAM = "&gid=119635171"
CSV_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv{GID_PARAM}"

try:
    raw_df = pd.read_csv(CSV_URL)
except Exception as e:
    print(f"Failed to read sheet. Make sure sharing is set to 'Anyone with the link': {e}")
    raise

# Clean empty rows and Google Forms metadata columns
raw_df = raw_df.dropna(how="all")
raw_df = raw_df.drop(columns=["Timestamp", "Email Address"], errors="ignore")

# Clean player names and keep each player's most recent submission
raw_df.iloc[:, 0] = raw_df.iloc[:, 0].astype(str).str.strip()
raw_df = raw_df[raw_df.iloc[:, 0] != ""]
raw_df = raw_df.drop_duplicates(subset=[raw_df.columns[0]], keep="last").reset_index(drop=True)

# Explicitly use the 10 building columns (ignores trailing notes, totals, or blank columns)
num_buildings = 10
raw_df = raw_df.iloc[:, : num_buildings + 1]

# Ensure numeric troop allocations for all buildings
for col in raw_df.columns[1 : num_buildings + 1]:
    raw_df[col] = pd.to_numeric(raw_df[col], errors="coerce").fillna(0)

# Store each player's 10-building lineup for the gated spoiler visualizations
lineups = {}
for _, row in raw_df.iterrows():
    player = row.iloc[0]
    lineups[player] = [
        int(row.iloc[b]) if float(row.iloc[b]).is_integer() else round(float(row.iloc[b]), 2)
        for b in range(1, num_buildings + 1)
    ]

# Compute field average allocation per building (only shown inside unlocked spoiler zone)
meta_avg = [
    round(float(raw_df.iloc[:, b].mean()), 1) if len(raw_df) > 0 else 0.0
    for b in range(1, num_buildings + 1)
]

# Build every individual Battle (player1 vs player2 at building 1..N)
split = raw_df.values.tolist()
matchups = [["player1", "player2", "building", "score1", "score2"]]

for row1 in split:
    for row2 in split:
        if row1[0] != row2[0]:
            for building in range(1, num_buildings + 1):
                matchups.append([row1[0], row2[0], building, row1[building], row2[building]])

matchups_df = pd.DataFrame(matchups[1:], columns=matchups[0])

# Battle outcomes
matchups_df["b_win"] = (matchups_df["score1"] > matchups_df["score2"]).astype(int)
matchups_df["b_draw"] = (matchups_df["score1"] == matchups_df["score2"]).astype(int)
matchups_df["b_loss"] = (matchups_df["score1"] < matchups_df["score2"]).astype(int)

# 1. WARS (Aggregate battles between each pair of players)
wars = (
    matchups_df.groupby(["player1", "player2"], as_index=False)[["b_win", "b_draw", "b_loss"]]
    .sum()
)
wars["war_win"] = (wars["b_win"] > wars["b_loss"]).astype(int)
wars["war_draw"] = (wars["b_win"] == wars["b_loss"]).astype(int)
wars["war_loss"] = (wars["b_win"] < wars["b_loss"]).astype(int)

# 2. OVERALL STANDINGS (Sorted by War Wins, then War Draws, then Battle Wins)
standings_df = (
    wars.groupby("player1", as_index=False)[
        ["war_win", "war_draw", "war_loss", "b_win", "b_draw", "b_loss"]
    ]
    .sum()
    .sort_values(by=["war_win", "war_draw", "b_win"], ascending=[False, False, False])
    .reset_index(drop=True)
)

standings_list = []
for _, r in standings_df.iterrows():
    tot_wars = int(r["war_win"] + r["war_draw"] + r["war_loss"])
    war_pts = r["war_win"] + 0.5 * r["war_draw"]
    war_win_pct = round((war_pts / tot_wars * 100), 1) if tot_wars > 0 else 0.0
    b_diff = int(r["b_win"] - r["b_loss"])
    standings_list.append({
        "player": r["player1"],
        "war_w": int(r["war_win"]),
        "war_d": int(r["war_draw"]),
        "war_l": int(r["war_loss"]),
        "war_win_pct": war_win_pct,
        "b_w": int(r["b_win"]),
        "b_d": int(r["b_draw"]),
        "b_l": int(r["b_loss"]),
        "b_diff": b_diff,
        "battle_record": f"{int(r['b_win'])}–{int(r['b_draw'])}–{int(r['b_loss'])}",
    })

ordered_players = [s["player"] for s in standings_list]

# 3. BUILDING HEATMAP DATA (Win % at each building 1..N — no troop counts exposed)
bldg_df = (
    matchups_df.groupby(["player1", "building"], as_index=False)[["b_win", "b_draw", "b_loss"]]
    .sum()
)

heatmap_rows = []
for player in ordered_players:
    p_sub = bldg_df[bldg_df["player1"] == player].set_index("building")
    buildings_data = []
    for b in range(1, num_buildings + 1):
        if b in p_sub.index:
            w = int(p_sub.loc[b, "b_win"])
            d = int(p_sub.loc[b, "b_draw"])
            l = int(p_sub.loc[b, "b_loss"])
            tot = w + d + l
            win_pct = round(((w + 0.5 * d) / tot * 100), 1) if tot > 0 else 0.0
        else:
            w = d = l = 0
            win_pct = 0.0
        buildings_data.append({
            "building": b,
            "win_pct": win_pct,
            "record": f"{w}–{d}–{l}",
        })
    heatmap_rows.append({
        "player": player,
        "buildings": buildings_data
    })

# 4. SPOILER-FREE WAR MATRIX & KPI METRICS
war_lookup = {}
for _, r in wars.iterrows():
    p1, p2 = r["player1"], r["player2"]
    if r["war_win"] == 1:
        outcome = "W"
    elif r["war_loss"] == 1:
        outcome = "L"
    else:
        outcome = "D"
    war_lookup.setdefault(p1, {})[p2] = {
        "outcome": outcome,
        "score": f"{int(r['b_win'])}-{int(r['b_draw'])}-{int(r['b_loss'])}"
    }

# Identify most contested building (highest draw rate or closest win distribution)
bldg_summary = matchups_df.groupby("building", as_index=False)[["b_win", "b_draw", "b_loss"]].sum()
if len(bldg_summary) > 0:
    bldg_summary["total"] = bldg_summary["b_win"] + bldg_summary["b_draw"] + bldg_summary["b_loss"]
    bldg_summary["draw_rate"] = (bldg_summary["b_draw"] / bldg_summary["total"] * 100).round(1)
    most_contested_row = bldg_summary.sort_values(by=["draw_rate", "building"], ascending=[False, True]).iloc[0]
    most_contested_label = f"Bldg {int(most_contested_row['building'])} ({most_contested_row['draw_rate']}% draws)"
else:
    most_contested_label = "N/A"

total_unique_wars = int(len(wars) // 2)
leader_label = (
    f"{standings_list[0]['player']} ({standings_list[0]['war_w']}W)"
    if len(standings_list) > 0 else "N/A"
)

payload = {
    "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    "num_buildings": num_buildings,
    "kpis": {
        "player_count": len(ordered_players),
        "total_wars": total_unique_wars,
        "leader": leader_label,
        "most_contested": most_contested_label,
    },
    "players": ordered_players,
    "standings": standings_list,
    "heatmap": heatmap_rows,
    "war_matrix": war_lookup,
    "lineups": lineups,
    "meta_avg": meta_avg,
}

html_template = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Colonel Blotto Game Results</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
  <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap');
    body {{ font-family: 'Inter', sans-serif; background-color: #f1f5f9; color: #0f172a; }}
    .font-mono-num {{ font-family: 'JetBrains Mono', monospace; font-variant-numeric: tabular-nums; }}
    
    /* Angled headers for compact Head-to-Head Matrix */
    .th-angled {{
      height: 112px;
      white-space: nowrap;
      vertical-align: bottom;
      padding: 0 4px 10px 4px;
      min-width: 66px;
    }}
    .th-angled > div {{
      transform: translate(14px, 0px) rotate(-42deg);
      transform-origin: bottom left;
      width: 28px;
    }}
    .th-angled > div > span {{
      display: inline-block;
      max-width: 125px;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }}
  </style>
</head>
<body class="min-h-screen py-6 px-3 sm:px-6 lg:px-8">

  <div class="max-w-[1440px] mx-auto bg-white border border-slate-200/90 rounded-2xl shadow-sm p-5 sm:p-8">
    
    <!-- Header & Methodology Popover -->
    <header class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-6 border-b border-slate-200">
      <div>
        <div class="flex items-center gap-2.5">
          <span class="inline-flex items-center px-2.5 py-0.5 rounded-md text-xs font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200/70">Tournament Live</span>
          <span class="text-xs text-slate-400">Updated <span id="updated-at"></span></span>
        </div>
        <h1 class="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 mt-1.5">Colonel Blotto Game Results</h1>
        <p class="text-sm text-slate-500 mt-0.5">Round-robin war standings, territorial win rates, and head-to-head outcomes</p>
      </div>

      <!-- Methodology Popover -->
      <div class="relative inline-block text-left self-start sm:self-center">
        <button id="info-btn" type="button"
          class="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-lg shadow-2xs hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-500 cursor-pointer">
          <svg class="w-4 h-4 text-indigo-600" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <circle cx="12" cy="12" r="10"></circle>
            <path d="M12 16v-4M12 8h.01"></path>
          </svg>
          Methodology &amp; Rules
        </button>

        <div id="info-popover"
          class="hidden absolute right-0 mt-2 w-80 sm:w-96 bg-white border border-slate-200 rounded-xl shadow-xl p-5 z-40 text-sm text-slate-600 space-y-3">
          <div class="flex items-center justify-between border-b border-slate-100 pb-2">
            <span class="font-semibold text-slate-900">Scoring &amp; Methodology</span>
            <button id="close-info" class="text-slate-400 hover:text-slate-600 text-xs font-medium cursor-pointer">Close</button>
          </div>
          <div>
            <p class="font-medium text-slate-800">1. Battles (Individual Buildings)</p>
            <p class="text-xs leading-relaxed mt-0.5">Each commander faces every opponent across all <span id="rules-bldg-count"></span> buildings. On any building, the larger troop commitment wins the <strong>Battle</strong>; equal troops yield a <strong>Battle Draw</strong>.</p>
          </div>
          <div>
            <p class="font-medium text-slate-800">2. Wars (Head-to-Head Matchups)</p>
            <p class="text-xs leading-relaxed mt-0.5">The 10 battles between two specific commanders form a <strong>War</strong>. Whoever wins more battles wins the War (e.g., 6–1–3). Equal battle wins result in a <strong>War Draw</strong>.</p>
          </div>
          <div>
            <p class="font-medium text-slate-800">3. Ranking &amp; Spoiler Protection</p>
            <p class="text-xs leading-relaxed mt-0.5">Standings sort by <strong>War Wins</strong> (tie-breakers: War Draws, then Total Battle Wins). Click any column header to re-sort. Exact troop allocations stay locked in the bottom section.</p>
          </div>
        </div>
      </div>
    </header>

    <!-- KPI Summary Strip (Spoiler-Free) -->
    <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4 mt-6">
      <div class="bg-slate-50/80 border border-slate-200/80 rounded-xl p-4">
        <p class="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Active Commanders</p>
        <p id="kpi-players" class="text-xl sm:text-2xl font-bold text-slate-900 mt-1">—</p>
      </div>
      <div class="bg-slate-50/80 border border-slate-200/80 rounded-xl p-4">
        <p class="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Total Wars Fought</p>
        <p id="kpi-wars" class="text-xl sm:text-2xl font-bold text-slate-900 mt-1">—</p>
      </div>
      <div class="bg-slate-50/80 border border-slate-200/80 rounded-xl p-4">
        <p class="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Current War Leader</p>
        <p id="kpi-leader" class="text-lg sm:text-xl font-bold text-indigo-700 mt-1 truncate">—</p>
      </div>
      <div class="bg-slate-50/80 border border-slate-200/80 rounded-xl p-4">
        <p class="text-[11px] font-semibold uppercase tracking-wider text-slate-500">Most Contested Front</p>
        <p id="kpi-contested" class="text-lg sm:text-xl font-bold text-slate-900 mt-1 truncate">—</p>
      </div>
    </div>

    <!-- Top Row: Standings Table (Left) + Building Heatmap (Right) -->
    <div class="grid grid-cols-1 xl:grid-cols-12 gap-6 mt-6">
      
      <!-- Left Card: Sortable Overall Standings -->
      <section class="xl:col-span-5 bg-white border border-slate-200 rounded-xl p-5 flex flex-col">
        <div class="flex items-start justify-between gap-2 mb-4">
          <div>
            <h2 class="text-base font-semibold text-slate-900">Overall War Standings</h2>
            <p class="text-xs text-slate-500">Click column headers to sort &bull; Hover a row to spotlight</p>
          </div>
        </div>
        <div class="overflow-x-auto flex-1">
          <table class="w-full text-left border-collapse">
            <thead>
              <tr class="border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500 select-none">
                <th class="py-2.5 pr-2 w-8">#</th>
                <th data-sort="player" class="sort-standings py-2.5 px-2 cursor-pointer hover:text-indigo-600">Player</th>
                <th data-sort="war_w" class="sort-standings py-2.5 px-1.5 text-center cursor-pointer hover:text-indigo-600" title="War Wins">W</th>
                <th data-sort="war_d" class="sort-standings py-2.5 px-1.5 text-center cursor-pointer hover:text-indigo-600" title="War Draws">D</th>
                <th data-sort="war_l" class="sort-standings py-2.5 px-1.5 text-center cursor-pointer hover:text-indigo-600" title="War Losses">L</th>
                <th data-sort="war_win_pct" class="sort-standings py-2.5 px-2 text-right cursor-pointer hover:text-indigo-600" title="War Win Percentage">War %</th>
                <th data-sort="b_w" class="sort-standings py-2.5 pl-2 text-right cursor-pointer hover:text-indigo-600" title="Individual Building Battles (W-D-L)">Battles</th>
              </tr>
            </thead>
            <tbody id="standings-body" class="divide-y divide-slate-100 text-sm"></tbody>
          </table>
        </div>
      </section>

      <!-- Right Card: Sortable Building Win % Heatmap -->
      <section class="xl:col-span-7 bg-white border border-slate-200 rounded-xl p-5 flex flex-col">
        <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 mb-4">
          <div>
            <h2 class="text-base font-semibold text-slate-900">Building Win Rate Heatmap</h2>
            <p class="text-xs text-slate-500">Click any building header to rank specialists &bull; Hover cells for Battle W–D–L</p>
          </div>
          <div class="flex items-center gap-1.5 text-[11px] text-slate-500 shrink-0">
            <span>0%</span>
            <span class="w-4 h-3 rounded-xs bg-rose-200 inline-block"></span>
            <span class="w-4 h-3 rounded-xs bg-amber-100 inline-block"></span>
            <span class="w-4 h-3 rounded-xs bg-emerald-200 inline-block"></span>
            <span class="w-4 h-3 rounded-xs bg-emerald-500 inline-block"></span>
            <span>100%</span>
          </div>
        </div>
        <div class="overflow-x-auto flex-1">
          <table class="w-full text-center border-collapse">
            <thead>
              <tr id="heatmap-header" class="border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500 select-none">
                <th id="heatmap-reset-sort" class="py-2.5 pr-3 text-left cursor-pointer hover:text-indigo-600" title="Reset order to Standings">Player</th>
              </tr>
            </thead>
            <tbody id="heatmap-body" class="divide-y divide-slate-100 text-xs"></tbody>
          </table>
        </div>
      </section>

    </div>

    <!-- Middle Row: Compact, Non-Wrapping Head-to-Head War Results Matrix -->
    <section class="mt-6 bg-white border border-slate-200 rounded-xl p-5 sm:p-6">
      <div class="flex flex-col md:flex-row md:items-center md:justify-between gap-3 mb-2">
        <div>
          <h2 class="text-base font-semibold text-slate-900">Head-to-Head War Results Matrix</h2>
          <p class="text-xs text-slate-500">Read across a row to see that commander's result against each opponent (<span class="font-mono-num">Outcome W-D-L</span>). Hover any cell to cross-highlight row &amp; column.</p>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <label for="highlight-select" class="text-xs font-medium text-slate-500">Focus Commander:</label>
          <select id="highlight-select" class="text-xs font-medium text-slate-800 bg-slate-50 border border-slate-300 rounded-lg px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-indigo-500">
            <option value="">All Commanders</option>
          </select>
          <button id="isolate-toggle" type="button" disabled
            class="text-xs font-medium px-2.5 py-1.5 rounded-lg border border-slate-200 text-slate-400 bg-slate-50 transition disabled:opacity-50 enabled:text-slate-700 enabled:hover:bg-slate-100 enabled:cursor-pointer">
            Isolate Row
          </button>
        </div>
      </div>

      <!-- Compact Scrollable Matrix with Sticky First Column & Angled Headers -->
      <div class="overflow-x-auto pb-2 border border-slate-100 rounded-lg">
        <table class="w-full text-center border-collapse text-xs">
          <thead>
            <tr id="matrix-header" class="border-b border-slate-200 bg-slate-50/70 text-[11px] font-semibold uppercase tracking-wider text-slate-600">
              <th class="sticky left-0 z-20 bg-slate-50 py-3 px-3 text-left align-bottom border-r border-slate-200 min-w-[140px]">
                Player \ Opp
              </th>
            </tr>
          </thead>
          <tbody id="matrix-body" class="divide-y divide-slate-100"></tbody>
        </table>
      </div>
    </section>

    <!-- Bottom Row: Shame-Gated Spoiler Zone (Charts + Head-to-Head War Inspector) -->
    <section class="mt-6 bg-white border border-slate-200 rounded-xl p-5 sm:p-6">
      
      <!-- Honor-System Shame Gate (Shown by Default) -->
      <div id="shame-gate" class="bg-amber-50/80 border-2 border-dashed border-amber-300 rounded-xl p-6 sm:p-8 text-center max-w-2xl mx-auto my-2">
        <div class="inline-flex items-center justify-center w-12 h-12 rounded-full bg-amber-100 text-amber-700 mb-3">
          <svg class="w-6 h-6" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
          </svg>
        </div>
        <h3 class="text-lg font-bold text-slate-900">Hold It Right There, Commander.</h3>
        <p class="text-sm text-slate-700 mt-2 leading-relaxed">
          The <strong>Troop Distribution Charts</strong> and <strong>Head-to-Head War Inspector</strong> below reveal everyone's exact troop allocations across all <span id="gate-bldg-count"></span> buildings.
        </p>
        <p class="text-sm font-medium text-amber-900 mt-2">
          If you haven't submitted your lineup yet, peeking is a coward's move and brings permanent dishonor to your regiment.
        </p>
        <div class="mt-5 flex flex-col sm:flex-row items-center justify-center gap-3">
          <button id="unlock-spoilers-btn" type="button"
            class="px-4 py-2.5 text-xs sm:text-sm font-semibold text-white bg-amber-600 hover:bg-amber-700 rounded-lg shadow-xs transition cursor-pointer">
            I swear I already submitted (or I have zero shame — show me)
          </button>
        </div>
      </div>

      <!-- Unlocked Spoiler Content -->
      <div id="war-inspector-content" class="hidden space-y-8">
        
        <!-- Top Bar inside Spoiler Zone -->
        <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-4 border-b border-slate-200">
          <div class="flex items-center gap-2.5">
            <h2 class="text-lg font-bold text-slate-900">Classified Troop Intel</h2>
            <span class="px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wide rounded-full bg-amber-100 text-amber-800">Spoilers Unlocked</span>
          </div>
          <button id="relock-spoilers-btn" type="button"
            class="self-start sm:self-auto text-xs font-medium text-slate-600 hover:text-slate-900 px-3 py-1.5 rounded-lg border border-slate-300 bg-slate-50 hover:bg-slate-100 transition cursor-pointer">
            Hide Spoilers
          </button>
        </div>

        <!-- Visualization 1 & 2: Troop Distribution Charts -->
        <div class="grid grid-cols-1 xl:grid-cols-2 gap-6">
          
          <!-- Chart A: Parallel Axis / Troop Allocation Curve -->
          <div class="border border-slate-200 rounded-xl p-4 bg-slate-50/40">
            <div class="mb-2">
              <h3 class="text-sm font-semibold text-slate-900">Troop Distribution Profiles vs. Field Average</h3>
              <p class="text-xs text-slate-500">Trace each commander's curve across Buildings 1–10 (click legend to toggle; double-click to isolate)</p>
            </div>
            <div id="parallel-chart" class="w-full h-96"></div>
          </div>

          <!-- Chart B: Stacked Troop Strategy Breakdown -->
          <div class="border border-slate-200 rounded-xl p-4 bg-slate-50/40">
            <div class="mb-2">
              <h3 class="text-sm font-semibold text-slate-900">Troop Share by Building (Stacked Composition)</h3>
              <p class="text-xs text-slate-500">Side-by-side comparison of where each commander concentrated their troops</p>
            </div>
            <div id="stacked-chart" class="w-full h-96"></div>
          </div>

        </div>

        <!-- Visualization 3: Head-to-Head War Inspector -->
        <div class="border border-slate-200 rounded-xl p-5">
          <div class="flex flex-col md:flex-row md:items-center md:justify-between gap-4 pb-5 border-b border-slate-100">
            <div>
              <h3 class="text-base font-semibold text-slate-900">Head-to-Head War Inspector</h3>
              <p class="text-xs text-slate-500 mt-0.5">Select two commanders to inspect exact troop allocations across every building battle</p>
            </div>

            <!-- Player Selectors -->
            <div class="flex flex-wrap items-center gap-2 sm:gap-3">
              <select id="player1-select" class="text-sm font-medium text-slate-800 bg-slate-50 border border-slate-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-indigo-500"></select>
              
              <button id="swap-btn" type="button" title="Swap Players"
                class="p-2 text-slate-500 hover:text-indigo-600 hover:bg-slate-100 rounded-lg border border-slate-200 transition cursor-pointer">
                <svg class="w-4 h-4" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" d="M7 16V4m0 0L3 8m4-4l4 4m6 0v12m0 0l4-4m-4 4l-4-4"></path>
                </svg>
              </button>

              <select id="player2-select" class="text-sm font-medium text-slate-800 bg-slate-50 border border-slate-300 rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-indigo-500"></select>
            </div>
          </div>

          <!-- War Outcome Summary Banner -->
          <div id="war-summary" class="mt-5 p-4 rounded-xl bg-slate-50 border border-slate-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"></div>

          <!-- N-Building Battle Breakdown Table -->
          <div class="overflow-x-auto mt-4">
            <table class="w-full text-sm text-left border-collapse">
              <thead>
                <tr class="border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                  <th class="py-2.5 px-3">Building</th>
                  <th id="th-p1" class="py-2.5 px-3 text-right">Player 1 Troops</th>
                  <th id="th-p2" class="py-2.5 px-3 text-right">Player 2 Troops</th>
                  <th class="py-2.5 px-3 text-center">Margin</th>
                  <th class="py-2.5 px-3 text-right">Battle Winner</th>
                </tr>
              </thead>
              <tbody id="war-battles-body" class="divide-y divide-slate-100"></tbody>
            </table>
          </div>
        </div>

      </div>

    </section>

  </div>

  <script>
    const DATA = {json.dumps(payload)};

    // Populate Header & KPIs
    document.getElementById("updated-at").textContent = DATA.updated_at;
    document.getElementById("rules-bldg-count").textContent = DATA.num_buildings;
    document.getElementById("gate-bldg-count").textContent = DATA.num_buildings;
    document.getElementById("kpi-players").textContent = DATA.kpis.player_count;
    document.getElementById("kpi-wars").textContent = DATA.kpis.total_wars;
    document.getElementById("kpi-leader").textContent = DATA.kpis.leader;
    document.getElementById("kpi-contested").textContent = DATA.kpis.most_contested;

    // Popover toggle
    const infoBtn = document.getElementById("info-btn");
    const infoPopover = document.getElementById("info-popover");
    const closeInfo = document.getElementById("close-info");

    infoBtn.addEventListener("click", (e) => {{
      e.stopPropagation();
      infoPopover.classList.toggle("hidden");
    }});
    closeInfo.addEventListener("click", () => infoPopover.classList.add("hidden"));
    document.addEventListener("click", (e) => {{
      if (!infoPopover.contains(e.target) && e.target !== infoBtn) {{
        infoPopover.classList.add("hidden");
      }}
    }});

    // ---------------------------------------------------------
    // 1. SORTABLE STANDINGS TABLE
    // ---------------------------------------------------------
    let standingsSortKey = "war_w";
    let standingsSortAsc = false;

    function renderStandings() {{
      const standingsBody = document.getElementById("standings-body");
      standingsBody.innerHTML = "";

      const sorted = [...DATA.standings].sort((a, b) => {{
        let valA = a[standingsSortKey];
        let valB = b[standingsSortKey];
        if (typeof valA === "string") {{
          return standingsSortAsc ? valA.localeCompare(valB) : valB.localeCompare(valA);
        }}
        if (valA === valB) {{
          return b.war_w - a.war_w || b.war_d - a.war_d || b.b_w - a.b_w;
        }}
        return standingsSortAsc ? valA - valB : valB - valA;
      }});

      sorted.forEach((row, idx) => {{
        const tr = document.createElement("tr");
        tr.className = "hover:bg-slate-50 transition cursor-pointer";
        tr.dataset.player = row.player;
        tr.innerHTML = `
          <td class="py-2.5 pr-2 font-medium text-slate-400 text-xs">${{idx + 1}}</td>
          <td class="py-2.5 px-2 font-semibold text-slate-900 whitespace-nowrap">${{row.player}}</td>
          <td class="py-2.5 px-1.5 text-center font-bold text-emerald-700">${{row.war_w}}</td>
          <td class="py-2.5 px-1.5 text-center text-slate-600">${{row.war_d}}</td>
          <td class="py-2.5 px-1.5 text-center text-rose-600">${{row.war_l}}</td>
          <td class="py-2.5 px-2 text-right font-mono-num text-xs text-slate-700">${{row.war_win_pct.toFixed(0)}}%</td>
          <td class="py-2.5 pl-2 text-right font-mono-num text-xs text-slate-500 whitespace-nowrap">${{row.battle_record}}</td>
        `;
        tr.addEventListener("click", () => {{
          const sel = document.getElementById("highlight-select");
          sel.value = (sel.value === row.player) ? "" : row.player;
          sel.dispatchEvent(new Event("change"));
        }});
        standingsBody.appendChild(tr);
      }});
      applyFocusFilter();
    }}

    document.querySelectorAll(".sort-standings").forEach((th) => {{
      th.addEventListener("click", () => {{
        const key = th.dataset.sort;
        if (standingsSortKey === key) {{
          standingsSortAsc = !standingsSortAsc;
        }} else {{
          standingsSortKey = key;
          standingsSortAsc = (key === "player");
        }}
        renderStandings();
      }});
    }});

    // ---------------------------------------------------------
    // 2. SORTABLE BUILDING HEATMAP
    // ---------------------------------------------------------
    const heatmapHeader = document.getElementById("heatmap-header");
    let heatmapSortBldg = null; // null = default standings order, or 0..9

    for (let b = 1; b <= DATA.num_buildings; b++) {{
      const th = document.createElement("th");
      th.className = "py-2.5 px-1 cursor-pointer hover:text-indigo-600 transition";
      th.textContent = `B${{b}}`;
      th.title = `Sort by Building ${{b}} Win Rate`;
      th.addEventListener("click", () => {{
        heatmapSortBldg = (heatmapSortBldg === b - 1) ? null : b - 1;
        renderHeatmap();
      }});
      heatmapHeader.appendChild(th);
    }}

    document.getElementById("heatmap-reset-sort").addEventListener("click", () => {{
      heatmapSortBldg = null;
      renderHeatmap();
    }});

    function getHeatmapStyle(pct) {{
      if (pct >= 80) return "bg-emerald-500 text-white font-semibold";
      if (pct >= 60) return "bg-emerald-200 text-emerald-950 font-medium";
      if (pct > 40)  return "bg-amber-100 text-amber-900";
      if (pct >= 20) return "bg-rose-100 text-rose-900";
      return "bg-rose-200 text-rose-950 font-medium";
    }}

    function renderHeatmap() {{
      const heatmapBody = document.getElementById("heatmap-body");
      heatmapBody.innerHTML = "";

      const rows = [...DATA.heatmap];
      if (heatmapSortBldg !== null) {{
        rows.sort((a, b) => b.buildings[heatmapSortBldg].win_pct - a.buildings[heatmapSortBldg].win_pct);
      }}

      rows.forEach((row) => {{
        const tr = document.createElement("tr");
        tr.className = "hover:bg-slate-50/70 transition";
        tr.dataset.player = row.player;
        let cellsHtml = `<td class="py-1.5 pr-3 text-left font-semibold text-slate-800 whitespace-nowrap">${{row.player}}</td>`;
        row.buildings.forEach((b, idx) => {{
          const style = getHeatmapStyle(b.win_pct);
          const activeRing = (heatmapSortBldg === idx) ? "ring-2 ring-indigo-500/60" : "";
          cellsHtml += `
            <td class="p-0.5">
              <div title="${{row.player}} • Bldg ${{b.building}}: ${{b.win_pct}}% Battle Win Rate (${{b.record}})"
                   class="py-1.5 px-1 rounded-md font-mono-num text-[11px] ${{style}} ${{activeRing}} cursor-default transition">
                ${{Math.round(b.win_pct)}}%
              </div>
            </td>
          `;
        }});
        tr.innerHTML = cellsHtml;
        heatmapBody.appendChild(tr);
      }});
      applyFocusFilter();
    }}

    // ---------------------------------------------------------
    // 3. COMPACT HEAD-TO-HEAD MATRIX WITH ANGLED HEADERS & CROSSHAIR
    // ---------------------------------------------------------
    const matrixHeader = document.getElementById("matrix-header");
    const matrixBody = document.getElementById("matrix-body");
    const highlightSelect = document.getElementById("highlight-select");
    const isolateToggle = document.getElementById("isolate-toggle");
    let isolateRowMode = false;

    DATA.players.forEach((p, colIdx) => {{
      const th = document.createElement("th");
      th.className = "th-angled";
      th.dataset.colIdx = colIdx;
      th.innerHTML = `<div><span title="${{p}}">${{p}}</span></div>`;
      matrixHeader.appendChild(th);

      highlightSelect.add(new Option(p, p));
    }});

    DATA.players.forEach((p1, rowIdx) => {{
      const tr = document.createElement("tr");
      tr.className = "transition group";
      tr.dataset.player = p1;
      tr.dataset.rowIdx = rowIdx;

      let rowHtml = `<td class="sticky left-0 z-10 bg-white group-hover:bg-slate-50 py-2 px-3 text-left font-semibold text-slate-800 whitespace-nowrap border-r border-slate-200">${{p1}}</td>`;

      DATA.players.forEach((p2, colIdx) => {{
        if (p1 === p2) {{
          rowHtml += `<td data-col-idx="${{colIdx}}" class="p-1 text-slate-300 font-mono-num select-none">&bull;</td>`;
        }} else {{
          const res = DATA.war_matrix[p1][p2];
          let badgeStyle = "bg-slate-100 text-slate-700 border border-slate-200/80";
          if (res.outcome === "W") badgeStyle = "bg-emerald-50 text-emerald-800 border border-emerald-200/80 font-semibold";
          if (res.outcome === "L") badgeStyle = "bg-rose-50 text-rose-800 border border-rose-200/80";
          rowHtml += `
            <td data-col-idx="${{colIdx}}" class="p-1 whitespace-nowrap">
              <span title="${{p1}} vs ${{p2}}: ${{res.outcome}} (${{res.score}})"
                    class="inline-block px-2 py-0.5 rounded-md font-mono-num text-[11px] whitespace-nowrap ${{badgeStyle}}">
                ${{res.outcome}} ${{res.score}}
              </span>
            </td>
          `;
        }}
      }});

      tr.innerHTML = rowHtml;
      matrixBody.appendChild(tr);
    }});

    // Crosshair hover highlight on Matrix columns & rows
    matrixBody.addEventListener("mouseover", (e) => {{
      const td = e.target.closest("td[data-col-idx]");
      if (!td) return;
      const colIdx = td.dataset.colIdx;
      matrixBody.querySelectorAll(`td[data-col-idx="${{colIdx}}"]`).forEach(cell => cell.classList.add("bg-indigo-50/50"));
      const th = matrixHeader.querySelector(`th[data-col-idx="${{colIdx}}"]`);
      if (th) th.classList.add("text-indigo-700");
    }});
    matrixBody.addEventListener("mouseout", (e) => {{
      const td = e.target.closest("td[data-col-idx]");
      if (!td) return;
      const colIdx = td.dataset.colIdx;
      matrixBody.querySelectorAll(`td[data-col-idx="${{colIdx}}"]`).forEach(cell => cell.classList.remove("bg-indigo-50/50"));
      const th = matrixHeader.querySelector(`th[data-col-idx="${{colIdx}}"]`);
      if (th) th.classList.remove("text-indigo-700");
    }});

    function applyFocusFilter() {{
      const selected = highlightSelect.value;
      isolateToggle.disabled = !selected;
      if (!selected) {{
        isolateRowMode = false;
        isolateToggle.textContent = "Isolate Row";
        isolateToggle.classList.remove("bg-indigo-600", "text-white", "border-indigo-600");
      }}

      document.querySelectorAll("tbody tr[data-player]").forEach((tr) => {{
        const isMatrixRow = tr.parentElement.id === "matrix-body";
        tr.classList.remove("hidden", "opacity-30", "bg-indigo-50/60");

        if (selected) {{
          if (tr.dataset.player === selected) {{
            tr.classList.add("bg-indigo-50/60");
          }} else if (isMatrixRow && isolateRowMode) {{
            tr.classList.add("hidden");
          }} else {{
            tr.classList.add("opacity-30");
          }}
        }}
      }});
    }}

    highlightSelect.addEventListener("change", applyFocusFilter);
    isolateToggle.addEventListener("click", () => {{
      isolateRowMode = !isolateRowMode;
      isolateToggle.textContent = isolateRowMode ? "Show All Rows" : "Isolate Row";
      if (isolateRowMode) {{
        isolateToggle.classList.add("bg-indigo-600", "text-white", "border-indigo-600");
      }} else {{
        isolateToggle.classList.remove("bg-indigo-600", "text-white", "border-indigo-600");
      }}
      applyFocusFilter();
    }});

    // Initial render of top 3 components
    renderStandings();
    renderHeatmap();

    // ---------------------------------------------------------
    // 4. SPOILER-GATED CHARTS & WAR INSPECTOR
    // ---------------------------------------------------------
    let chartsRendered = false;
    function renderSpoilerCharts() {{
      const bldgLabels = Array.from({{ length: DATA.num_buildings }}, (_, i) => `B${{i + 1}}`);
      const palette = [
        "#4f46e5", "#059669", "#d97706", "#e11d48", "#0284c7",
        "#7c3aed", "#db2777", "#65a30d", "#ea580c", "#0d9488",
        "#2563eb", "#9333ea", "#c026d3", "#16a34a", "#ca8a04"
      ];

      // 1. Parallel-Axis / Allocation Profile Chart + Field Average Benchmark
      const lineTraces = DATA.players.map((player, idx) => ({{
        x: bldgLabels,
        y: DATA.lineups[player],
        mode: "lines+markers",
        name: player,
        line: {{ width: 2, color: palette[idx % palette.length] }},
        marker: {{ size: 5 }},
        hovertemplate: `<b>${{player}}</b><br>%{{x}}: <b>%{{y}}</b> troops<extra></extra>`
      }}));

      lineTraces.unshift({{
        x: bldgLabels,
        y: DATA.meta_avg,
        mode: "lines+markers",
        name: "Field Avg",
        line: {{ width: 3, dash: "dash", color: "#0f172a" }},
        marker: {{ size: 6, symbol: "diamond" }},
        hovertemplate: `<b>Field Average</b><br>%{{x}}: <b>%{{y}}</b> troops<extra></extra>`
      }});

      const parallelLayout = {{
        margin: {{ t: 16, r: 16, b: 40, l: 42 }},
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "#ffffff",
        font: {{ family: "Inter, sans-serif", size: 11, color: "#475569" }},
        xaxis: {{ showgrid: true, gridcolor: "#cbd5e1", gridwidth: 1, zeroline: false }},
        yaxis: {{ title: "Troops", gridcolor: "#f1f5f9", zeroline: true, zerolinecolor: "#cbd5e1" }},
        legend: {{ orientation: "h", y: -0.22, x: 0 }},
        hovermode: "closest"
      }};

      Plotly.newPlot("parallel-chart", lineTraces, parallelLayout, {{ responsive: true, displayModeBar: false }});

      // 2. Stacked Strategy Breakdown Bar Chart
      const bldgColors = [
        "#e0e7ff", "#c7d2fe", "#a5b4fc", "#818cf8", "#6366f1",
        "#4f46e5", "#4338ca", "#3730a3", "#312e81", "#1e1b4b"
      ];
      const reversedPlayers = [...DATA.players].reverse();

      const stackedTraces = Array.from({{ length: DATA.num_buildings }}, (_, bIdx) => ({{
        y: reversedPlayers,
        x: reversedPlayers.map(p => DATA.lineups[p][bIdx]),
        name: `Bldg ${{bIdx + 1}}`,
        type: "bar",
        orientation: "h",
        marker: {{ color: bldgColors[bIdx % bldgColors.length], line: {{ color: "#ffffff", width: 0.5 }} }},
        hovertemplate: `<b>%{{y}}</b> • Bldg ${{bIdx + 1}}: <b>%{{x}}</b> troops<extra></extra>`
      }}));

      const stackedLayout = {{
        barmode: "stack",
        margin: {{ t: 16, r: 16, b: 40, l: 110 }},
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "#ffffff",
        font: {{ family: "Inter, sans-serif", size: 11, color: "#475569" }},
        xaxis: {{ title: "Total Troops Committed", gridcolor: "#f1f5f9" }},
        yaxis: {{ automargin: true }},
        legend: {{ orientation: "h", y: -0.22, x: 0, traceorder: "normal" }}
      }};

      Plotly.newPlot("stacked-chart", stackedTraces, stackedLayout, {{ responsive: true, displayModeBar: false }});
      chartsRendered = true;
    }}

    // Shame Gate Toggle
    const shameGate = document.getElementById("shame-gate");
    const warInspectorContent = document.getElementById("war-inspector-content");
    document.getElementById("unlock-spoilers-btn").addEventListener("click", () => {{
      shameGate.classList.add("hidden");
      warInspectorContent.classList.remove("hidden");
      if (!chartsRendered) {{
        renderSpoilerCharts();
      }} else {{
        Plotly.Plots.resize("parallel-chart");
        Plotly.Plots.resize("stacked-chart");
      }}
    }});
    document.getElementById("relock-spoilers-btn").addEventListener("click", () => {{
      warInspectorContent.classList.add("hidden");
      shameGate.classList.remove("hidden");
    }});

    // Populate Interactive War Inspector Dropdowns
    const p1Select = document.getElementById("player1-select");
    const p2Select = document.getElementById("player2-select");

    DATA.players.forEach((p) => {{
      p1Select.add(new Option(p, p));
      p2Select.add(new Option(p, p));
    }});

    if (DATA.players.length >= 2) {{
      p1Select.selectedIndex = 0;
      p2Select.selectedIndex = 1;
    }}

    function renderWar() {{
      const p1 = p1Select.value;
      const p2 = p2Select.value;
      const summaryEl = document.getElementById("war-summary");
      const battlesBody = document.getElementById("war-battles-body");

      document.getElementById("th-p1").textContent = `${{p1}} Troops`;
      document.getElementById("th-p2").textContent = `${{p2}} Troops`;

      if (p1 === p2) {{
        summaryEl.innerHTML = `<span class="text-sm font-medium text-slate-600">Select two different commanders to inspect their War results.</span>`;
        battlesBody.innerHTML = "";
        return;
      }}

      const l1 = DATA.lineups[p1];
      const l2 = DATA.lineups[p2];
      let w1 = 0, w2 = 0, draws = 0;
      let rowsHtml = "";

      for (let i = 0; i < DATA.num_buildings; i++) {{
        const t1 = l1[i];
        const t2 = l2[i];
        const diff = t1 - t2;
        let winnerBadge = "";
        let p1Class = "text-slate-700";
        let p2Class = "text-slate-700";

        if (t1 > t2) {{
          w1++;
          p1Class = "font-bold text-emerald-700";
          winnerBadge = `<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-100 text-emerald-800">${{p1}}</span>`;
        }} else if (t2 > t1) {{
          w2++;
          p2Class = "font-bold text-indigo-700";
          winnerBadge = `<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-indigo-100 text-indigo-800">${{p2}}</span>`;
        }} else {{
          draws++;
          winnerBadge = `<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-600">Draw</span>`;
        }}

        const marginText = diff === 0 ? "0" : (diff > 0 ? `+${{diff}}` : `${{diff}}`);

        rowsHtml += `
          <tr class="hover:bg-slate-50">
            <td class="py-2.5 px-3 font-medium text-slate-800">Building ${{i + 1}}</td>
            <td class="py-2.5 px-3 text-right font-mono-num ${{p1Class}}">${{t1}}</td>
            <td class="py-2.5 px-3 text-right font-mono-num ${{p2Class}}">${{t2}}</td>
            <td class="py-2.5 px-3 text-center font-mono-num text-xs text-slate-500">${{marginText}}</td>
            <td class="py-2.5 px-3 text-right">${{winnerBadge}}</td>
          </tr>
        `;
      }}

      battlesBody.innerHTML = rowsHtml;

      let headline = "";
      if (w1 > w2) {{
        headline = `<span class="font-bold text-emerald-700">${{p1}}</span> wins the War against <span class="font-semibold text-slate-800">${{p2}}</span>`;
      }} else if (w2 > w1) {{
        headline = `<span class="font-bold text-indigo-700">${{p2}}</span> wins the War against <span class="font-semibold text-slate-800">${{p1}}</span>`;
      }} else {{
        headline = `<span class="font-semibold text-slate-800">${{p1}}</span> and <span class="font-semibold text-slate-800">${{p2}}</span> tied the War`;
      }}

      summaryEl.innerHTML = `
        <div class="text-sm text-slate-700">${{headline}}</div>
        <div class="flex items-center gap-4 text-xs font-semibold">
          <span class="px-2.5 py-1 rounded-md bg-white border border-slate-200 text-slate-800 font-mono-num">Battle Score: ${{w1}}–${{draws}}–${{w2}}</span>
          <span class="text-slate-500 font-mono-num">Total Troops: ${{l1.reduce((a,b)=>a+b,0)}} vs ${{l2.reduce((a,b)=>a+b,0)}}</span>
        </div>
      `;
    }}

    p1Select.addEventListener("change", renderWar);
    p2Select.addEventListener("change", renderWar);
    document.getElementById("swap-btn").addEventListener("click", () => {{
      const tmp = p1Select.value;
      p1Select.value = p2Select.value;
      p2Select.value = tmp;
      renderWar();
    }});

    renderWar();
  </script>
</body>
</html>
"""

os.makedirs("docs", exist_ok=True)
with open("docs/index.html", "w", encoding="utf-8") as f:
    f.write(html_template)

print(f"Successfully generated docs/index.html across {num_buildings} buildings.")
