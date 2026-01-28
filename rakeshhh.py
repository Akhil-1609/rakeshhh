import pandas as pd
import yfinance as yf
import matplotlib.pyplot as plt
import os
from datetime import datetime
from pathlib import Path
from fpdf import FPDF, XPos, YPos

# ==========================================================
# CONFIGURATION
# ==========================================================
# File Paths
PATHS = {
    "csv": Path("data/Live_Portfolio_Dashboard.csv"),
    "excel": Path("Detailed_Portfolio_Report.xlsx"),
    "pdf": Path("Portfolio_Report.pdf"),
    "chart": Path("portfolio_chart.png")
}

def clean_currency(val):
    """Parses string currency/numbers to float."""
    if isinstance(val, (int, float)): return float(val)
    if isinstance(val, str):
        clean = val.replace(',', '').replace('₹', '').strip()
        return float(clean) if clean else 0.0
    return 0.0

def format_inr(num):
    """Formats float to Indian Rupee string format."""
    try:
        is_negative = num < 0
        num = abs(num)
        s = f"{num:.2f}"
        res, decimals = s.split(".")
        if len(res) <= 3:
            out = res
        else:
            last_three = res[-3:]
            remaining = res[:-3]
            out = ""
            while len(remaining) > 2:
                out = "," + remaining[-2:] + out
                remaining = remaining[:-2]
            out = remaining + out + "," + last_three
        return f"₹{'-' if is_negative else ''}{out}.{decimals}"
    except:
        return "₹0.00"

# ==========================================================
# 1. DATA PROCESSING (BATCH FETCH)
# ==========================================================
def get_market_indices():
    """Fetches major market indices efficiently."""
    indices_map = {
        "^NSEI": "NIFTY 50", "^BSESN": "SENSEX", "^NSEBANK": "NIFTY BANK",
        "SILVERBEES.NS": "SILVERBEES", "GOLDBEES.NS": "GOLDBEES",
        "^INDIAVIX": "INDIA VIX"
    }
    
    data = []
    print("🔄 Fetching Market Indices...")
    
    tickers = list(indices_map.keys())
    try:
        # Batch download for speed
        df_market = yf.download(tickers, period="5d", progress=False)['Close']
        
        for sym, name in indices_map.items():
            if sym in df_market.columns:
                series = df_market[sym].dropna()
                if len(series) >= 2:
                    curr = series.iloc[-1]
                    prev = series.iloc[-2]
                    chg = curr - prev
                    pct = (chg / prev) * 100
                    data.append({
                        'Index': name, 'Price': curr, 'Change': chg, '%Chg': pct,
                        'Display': f"{name:<15} {curr:>10.2f} {chg:>8.2f} ({pct:>6.2f}%)"
                    })
    except Exception as e:
        print(f"⚠️ Market data fetch error: {e}")
        
    return data

def process_portfolio(csv_path):
    """Reads CSV, fetches live prices in BATCH, and calculates P&L."""
    if not csv_path.exists():
        print(f"❌ Error: {csv_path} not found.")
        return None

    print("📂 Reading Portfolio CSV...")
    df = pd.read_csv(csv_path, encoding='latin1')
    
    # Normalize headers and clean data
    df.columns = df.columns.str.replace(u'\xa0', u' ', regex=True).str.strip()
    for col in ['Qty.', 'Buy avg.']:
        if col in df.columns:
            df[col] = df[col].apply(clean_currency)

    # Prepare symbols for Batch Download
    df['Symbol_NS'] = df['Symbol'].astype(str).str.strip() + ".NS"
    unique_tickers = df['Symbol_NS'].unique().tolist()

    print(f"🚀 Batch fetching data for {len(unique_tickers)} stocks...")
    market_data = yf.download(unique_tickers, period="5d", progress=False)
    close_df = market_data['Close']
    
    results = []

    for _, row in df.iterrows():
        sym_ns = row['Symbol_NS']
        qty = row['Qty.']
        buy_avg = row['Buy avg.']
        
        try:
            if sym_ns in close_df.columns:
                series = close_df[sym_ns].dropna()
                if len(series) < 2: continue 
                
                ltp = series.iloc[-1]
                prev_close = series.iloc[-2]
                day_chg = ltp - prev_close
                cur_val = qty * ltp
                inv_val = qty * buy_avg
                
                results.append({
                    'Stock': row['Symbol'],
                    'Qty': qty,
                    'Buy_Avg': buy_avg,
                    'LTP': ltp,
                    'Day_RS': day_chg * qty,
                    'Day%': (day_chg / prev_close) * 100,
                    'Overall_RS': cur_val - inv_val,
                    'Overall%': ((cur_val - inv_val) / inv_val) * 100 if inv_val != 0 else 0,
                    'Invested': inv_val,
                    'Current': cur_val
                })
        except: pass

    return pd.DataFrame(results)

# ==========================================================
# 2. REPORT GENERATION (NO PASSWORD)
# ==========================================================
def generate_chart(df, filename):
    """Generates a horizontal bar chart of portfolio value."""
    plt.figure(figsize=(10, len(df) * 0.4 + 2))
    df_sorted = df.sort_values('Current', ascending=True)
    colors = ['#2ca02c' if x >= 0 else '#d62728' for x in df_sorted['Overall_RS']]
    
    bars = plt.barh(df_sorted['Stock'], df_sorted['Current'], color=colors, alpha=0.8)
    
    for bar in bars:
        width = bar.get_width()
        plt.text(width * 1.02, bar.get_y() + bar.get_height()/2, 
                 format_inr(width), va='center', fontsize=8)
    
    ts = datetime.now().strftime('%Y-%m-%d %H:%M')
    plt.title(f"Portfolio Holdings Value - {ts}")
    plt.tight_layout()
    plt.savefig(filename)
    plt.close()

def create_pdf_report(df, market_data, totals, paths):
    """Generates a plain, unencrypted PDF report."""
    ts = datetime.now().strftime('%d-%b-%Y %I:%M %p')
    
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Courier", "B", 12)
    pdf.cell(190, 10, f"PORTFOLIO ANALYTICS | {ts}", new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='C')
    pdf.set_font("Courier", size=8)
    pdf.ln(2)

    # Market Overview
    pdf.set_fill_color(240, 240, 240)
    pdf.cell(190, 6, "MARKET INDICES", 1, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='C', fill=True)
    pdf.ln(1)
    for m in market_data:
        pdf.cell(190, 4, m['Display'].replace("₹", "Rs."), new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='C')
    
    pdf.ln(4)
    
    # Summary
    pdf.set_font("Courier", "B", 9)
    pdf.cell(95, 6, f"INVESTED: {format_inr(totals['inv']).replace('₹','Rs.')}", border=1)
    pdf.cell(95, 6, f"CURRENT:  {format_inr(totals['cur']).replace('₹','Rs.')}", border=1, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    
    # Color Logic for P/L
    pdf.set_text_color(0, 100, 0) if totals['day_rs'] >= 0 else pdf.set_text_color(190, 0, 0)
    pdf.cell(95, 6, f"DAY CHG:  {format_inr(totals['day_rs']).replace('₹','Rs.')}", border=1)
    
    pdf.set_text_color(0, 100, 0) if totals['ov_rs'] >= 0 else pdf.set_text_color(190, 0, 0)
    pdf.cell(95, 6, f"OVR P/L:  {format_inr(totals['ov_rs']).replace('₹','Rs.')}", border=1, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    
    pdf.set_text_color(0,0,0)
    pdf.ln(5)

    # Helper for tables
    def print_section(title, df_sub, col_pct, col_rs):
        pdf.set_font("Courier", "B", 8)
        pdf.cell(190, 5, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align='L')
        pdf.set_font("Courier", size=7)
        for _, r in df_sub.iterrows():
            line = f"{r['Stock']:<12} {r[col_pct]:>6.1f}% | {format_inr(r[col_rs]).replace('₹','Rs.')}"
            pdf.cell(190, 4, line, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(2)

    top_gainers = df.sort_values('Day%', ascending=False).head(5)
    top_losers = df.sort_values('Day%', ascending=True).head(5)
    
    print_section("[+] TOP 5 DAY GAINERS", top_gainers, 'Day%', 'Day_RS')
    print_section("[-] TOP 5 DAY LOSERS", top_losers, 'Day%', 'Day_RS')

    # Chart
    if paths['chart'].exists():
        pdf.add_page()
        pdf.image(str(paths['chart']), x=10, y=10, w=190)

    # Save Directly (No Encryption)
    pdf.output(str(paths['pdf']))
    print(f"✅ PDF Saved: {paths['pdf'].absolute()}")

def create_excel_report(df, market_data, totals, paths):
    """Generates a plain Excel report."""
    with pd.ExcelWriter(paths['excel'], engine='xlsxwriter') as writer:
        df.to_excel(writer, sheet_name='Dashboard', index=False, startrow=10)
        workbook = writer.book
        worksheet = writer.sheets['Dashboard']
        
        bold = workbook.add_format({'bold': True})
        worksheet.write('A1', 'PORTFOLIO SUMMARY', bold)
        worksheet.write('A2', f"Invested: {totals['inv']}")
        worksheet.write('A3', f"Current: {totals['cur']}")
        worksheet.write('A4', f"Day P/L: {totals['day_rs']}")
        worksheet.write('A5', f"Total P/L: {totals['ov_rs']}")
        
        if market_data:
            pd.DataFrame(market_data).to_excel(writer, sheet_name='Market_Data', index=False)
            
    print(f"✅ Excel Saved: {paths['excel'].absolute()}")

# ==========================================================
# 3. MAIN EXECUTION
# ==========================================================
def main():
    start_time = datetime.now()
    
    # 1. Fetch & Process
    market_indices = get_market_indices()
    fdf = process_portfolio(PATHS['csv'])
    
    if fdf is None or fdf.empty:
        print("❌ No data processed.")
        return

    totals = {
        'inv': fdf['Invested'].sum(),
        'cur': fdf['Current'].sum(),
        'day_rs': fdf['Day_RS'].sum(),
        'ov_rs': fdf['Overall_RS'].sum()
    }
    
    print(f"💰 Current Portfolio Value: {format_inr(totals['cur'])}")

    # 2. Generate Files
    generate_chart(fdf, PATHS['chart'])
    create_pdf_report(fdf, market_indices, totals, PATHS)
    create_excel_report(fdf, market_indices, totals, PATHS)
    
    # Cleanup chart image
    if PATHS['chart'].exists(): os.remove(PATHS['chart'])
    
    print(f"🏁 Finished in {datetime.now() - start_time}")

if __name__ == "__main__":
    main()