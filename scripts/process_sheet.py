import os
import pandas as pd

SHEET_ID = "1WiqeCTgi8VathQgTIDaBZHw0LfBuE3MNlB6s1hpc9SQ"
# Optional: add &gid=0 (or your tab's gid) at the end to target a specific tab
CSV_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv"

try:
    raw_df = pd.read_csv(CSV_URL)
except Exception as e:
    print(f"Failed to read sheet. Make sure sharing is set to 'Anyone with the link': {e}")
    raise


# Drop completely empty rows
raw_df = raw_df.dropna(how="all")

split = raw_df.values.tolist()

matchups = [["player1", "player2", "building", "score1", "score2"]]

for row1 in split:
    for row2 in split:
        for building in range(1, 10):
            if row1[0] != row2[0]:
                matchups.append([row1[0], row2[0], building, row1[building], row2[building]])

matchups_df = pd.DataFrame(matchups[1:], columns = matchups[0])

# --- GENERATE MARKDOWN ---
os.makedirs("docs", exist_ok=True)
markdown_table = matchups_df.to_markdown(index=False)

content = f"""# Live Data Report

*Last updated automatically via GitHub Actions.*

{markdown_table}
"""

with open("docs/index.md", "w", encoding="utf-8") as f:
    f.write(content)
