import os
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

SHEET_ID = "1WiqeCTgi8VathQgTIDaBZHw0LfBuE3MNlB6s1hpc9SQ"
GID = "119635171"
CSV_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid={GID}"

try:
    raw_df = pd.read_csv(CSV_URL)
except Exception as e:
    print(f"Failed to read sheet. Make sure sharing is set to 'Anyone with the link': {e}")
    raise

# Drop completely empty rows
raw_df = raw_df.dropna(how="all")

# Remove Google Forms Timestamp column so Player Name becomes column 0
if "Timestamp" in raw_df.columns:
    raw_df = raw_df.drop(columns=["Timestamp"])

# Optional: if a player submits the form multiple times, keep only their latest submission
raw_df = raw_df.drop_duplicates(subset=[raw_df.columns[0]], keep="last")

# Ensure numeric scores for buildings 1-9
for col in raw_df.columns[1:10]:
    raw_df[col] = pd.to_numeric(raw_df[col], errors="coerce").fillna(0)

# Ensure numeric scores for buildings 1-9
for col in raw_df.columns[1:10]:
    raw_df[col] = pd.to_numeric(raw_df[col], errors="coerce").fillna(0)

split = raw_df.values.tolist()

matchups = [["player1", "player2", "building", "score1", "score2"]]

for row1 in split:
    for row2 in split:
        for building in range(1, 10):
            if row1[0] != row2[0]:
                matchups.append([row1[0], row2[0], building, row1[building], row2[building]])

matchups_df = pd.DataFrame(matchups[1:], columns=matchups[0])

# Determine outcome of each individual building battle
matchups_df["b_win"] = (matchups_df["score1"] > matchups_df["score2"]).astype(int)
matchups_df["b_loss"] = (matchups_df["score1"] < matchups_df["score2"]).astype(int)
matchups_df["b_tie"] = (matchups_df["score1"] == matchups_df["score2"]).astype(int)

# ---------------------------------------------------------
# 1. HEAD-TO-HEAD MATCHUP RECORDS (Player 1 vs Player 2)
# ---------------------------------------------------------
h2h = (
    matchups_df.groupby(["player1", "player2"], as_index=False)[["b_win", "b_loss", "b_tie"]]
    .sum()
)

# Determine overall matchup result based on who won more buildings
h2h["match_win"] = (h2h["b_win"] > h2h["b_loss"]).astype(int)
h2h["match_loss"] = (h2h["b_win"] < h2h["b_loss"]).astype(int)
h2h["match_tie"] = (h2h["b_win"] == h2h["b_loss"]).astype(int)
h2h["Record"] = h2h.apply(lambda r: f"{r['b_win']}-{r['b_loss']}-{r['b_tie']}", axis=1)

# Create a readable Head-to-Head Matrix (rows = player1, cols = player2)
h2h_matrix = h2h.pivot(index="player1", columns="player2", values="Record").fillna("-")
h2h_matrix.index.name = "Player \\ Opponent"

# ---------------------------------------------------------
# 2. OVERALL PLAYER STANDINGS
# ---------------------------------------------------------
overall = (
    h2h.groupby("player1", as_index=False)[
        ["match_win", "match_loss", "match_tie", "b_win", "b_loss", "b_tie"]
    ]
    .sum()
)
overall["Win %"] = (
    (overall["match_win"] + 0.5 * overall["match_tie"])
    / (overall["match_win"] + overall["match_loss"] + overall["match_tie"])
    * 100
).round(1)

overall = overall.sort_values(
    by=["match_win", "match_tie", "b_win"], ascending=[False, False, False]
).reset_index(drop=True)

overall_display = overall.rename(
    columns={
        "player1": "Player",
        "match_win": "Match W",
        "match_loss": "Match L",
        "match_tie": "Match T",
        "b_win": "Bldg W",
        "b_loss": "Bldg L",
        "b_tie": "Bldg T",
    }
)

# ---------------------------------------------------------
# 3. BUILDING-BY-BUILDING RECORDS
# ---------------------------------------------------------
bldg_stats = (
    matchups_df.groupby(["player1", "building"], as_index=False)[["b_win", "b_loss", "b_tie"]]
    .sum()
)
bldg_stats["Bldg_Record"] = bldg_stats.apply(
    lambda r: f"{r['b_win']}-{r['b_loss']}-{r['b_tie']}", axis=1
)
bldg_stats["Win_Rate"] = (
    (bldg_stats["b_win"] + 0.5 * bldg_stats["b_tie"])
    / (bldg_stats["b_win"] + bldg_stats["b_loss"] + bldg_stats["b_tie"])
    * 100
).round(1)

bldg_table = bldg_stats.pivot(index="player1", columns="building", values="Bldg_Record")
bldg_table.columns = [f"Bldg {c}" for c in bldg_table.columns]
bldg_table.index.name = "Player"
# Reorder to match overall standings
bldg_table = bldg_table.reindex(overall_display["Player"])

# ---------------------------------------------------------
# 4. GENERATE VISUALS
# ---------------------------------------------------------
os.makedirs("docs", exist_ok=True)
sns.set_theme(style="whitegrid")

# Visual 1: Overall Match Wins Bar Chart
plt.figure(figsize=(10, max(4, len(overall_display) * 0.45)))
ax = sns.barplot(
    data=overall_display,
    x="Match W",
    y="Player",
    palette="viridis",
    hue="Player",
    legend=False,
)
plt.title("Colonel Blotto — Overall Match Wins", fontsize=14, fontweight="bold")
plt.xlabel("Match Wins")
plt.ylabel("")
for container in ax.containers:
    ax.bar_label(container, padding=4, fmt="%d")
plt.tight_layout()
plt.savefig("docs/standings.png", dpi=150)
plt.close()

# Visual 2: Building Win Rate Heatmap
heatmap_data = bldg_stats.pivot(index="player1", columns="building", values="Win_Rate")
heatmap_data.columns = [f"B{c}" for c in heatmap_data.columns]
heatmap_data = heatmap_data.reindex(overall_display["Player"])

plt.figure(figsize=(10, max(4, len(overall_display) * 0.5)))
sns.heatmap(
    heatmap_data,
    annot=True,
    fmt=".0f",
    cmap="RdYlGn",
    vmin=0,
    vmax=100,
    cbar_kws={"label": "Win Rate (%)"},
)
plt.title("Win Rate (%) by Building", fontsize=14, fontweight="bold")
plt.xlabel("Building")
plt.ylabel("")
plt.tight_layout()
plt.savefig("docs/buildings_heatmap.png", dpi=150)
plt.close()

# ---------------------------------------------------------
# 5. WRITE MARKDOWN REPORT
# ---------------------------------------------------------
md_content = f"""# Colonel Blotto Results

*Automatically updated via GitHub Actions.*

## Overall Standings

![Overall Match Wins](standings.png)

{overall_display.to_markdown(index=False)}

---

## Performance by Building (W-L-T)

![Building Win Rate Heatmap](buildings_heatmap.png)

{bldg_table.to_markdown()}

---

## Head-to-Head Matchup Matrix (Buildings W-L-T)

{h2h_matrix.to_markdown()}
"""

with open("docs/index.md", "w", encoding="utf-8") as f:
    f.write(md_content)

print("Successfully generated docs/index.md and charts.")
