import os
import pandas as pd

# --- OPTION A: Public Google Sheet ---
SHEET_ID = os.environ.get("SHEET_ID")
CSV_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv"
df = pd.read_csv(CSV_URL)

# --- OPTION B: Private Google Sheet (Uncomment if using Service Account) ---
# import json, gspread
# creds_dict = json.loads(os.environ["GCP_SA_KEY"])
# gc = gspread.service_account_from_dict(creds_dict)
# sheet = gc.open_by_key(SHEET_ID).sheet1
# df = pd.DataFrame(sheet.get_all_records())

# --- YOUR CUSTOM PROCESSING LOGIC HERE ---
# Example: Filter rows or sort values
df = df.dropna(how="all")

# --- GENERATE MARKDOWN ---
os.makedirs("docs", exist_ok=True)
markdown_table = df.to_markdown(index=False)

content = f"""# Live Data Report

*Last updated automatically via GitHub Actions.*

{markdown_table}
"""

with open("docs/index.md", "w", encoding="utf-8") as f:
    f.write(content)
