import json
from backtester import BacktestEngine

def compare_deltas():
    bt = BacktestEngine()
    bt.fetch_data(months=7)
    
    # Deltas to test (distance from spot)
    # 0.03 -> Delta 5 (approx)
    # 0.02 -> Delta 10 (approx)
    # 0.015 -> Delta 15 (approx)
    # 0.01 -> Delta 20 (approx)
    deltas = {
        "Delta 5 (Conservative)": 0.03,
        "Delta 10 (Recomendado)": 0.02,
        "Delta 15 (Moderado)": 0.015,
        "Delta 20 (Agresivo)": 0.01
    }
    
    periods = [7, 30, 180]
    comparison_table = []
    
    for label, dist in deltas.items():
        row = {"Estrategia": label}
        for p in periods:
            results = bt.run_backtest(days_limit=p, delta_dist=dist)
            stats = bt.get_period_stats(results, p)
            if stats:
                row[f"{p}d_pnl"] = f"${stats['total_pnl']:,.2f}"
                row[f"{p}d_winrate"] = f"{stats['win_rate']}%"
            else:
                row[f"{p}d_pnl"] = "$0.00"
                row[f"{p}d_winrate"] = "0%"
        comparison_table.append(row)
        
    return comparison_table

if __name__ == "__main__":
    table = compare_deltas()
    print(json.dumps(table, indent=2))
