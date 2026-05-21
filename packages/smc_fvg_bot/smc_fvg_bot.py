"""
SPX SMC (Smart Money Concepts) + Fair Value Gap Bot
Detecta FVGs y ejecuta spreads de opciones basado en mitigación
"""

import pandas as pd
import numpy as np
import datetime
import time


# ==========================================
# 1. MÓDULO DE DATOS Y ANÁLISIS (SMC)
# ==========================================
class SMCAnalyzer:
    def __init__(self):
        self.active_fvgs = []

    def identify_fvgs(self, df: pd.DataFrame, min_gap_size: float = 0.5) -> list:
        """Identifica Fair Value Gaps usando operaciones vectorizadas en Pandas."""
        if len(df) < 3: return []

        high_3 = df['High']
        low_3 = df['Low']
        high_1 = df['High'].shift(2)
        low_1 = df['Low'].shift(2)

        # Bullish FVG
        gap_bullish = low_3 - high_1
        bullish_condition = (low_3 > high_1) & (gap_bullish >= min_gap_size)

        # Bearish FVG
        gap_bearish = low_1 - high_3
        bearish_condition = (high_3 < low_1) & (gap_bearish >= min_gap_size)

        df['FVG_Type'] = 0
        df['FVG_Top'] = np.nan
        df['FVG_Bottom'] = np.nan

        df.loc[bullish_condition, 'FVG_Type'] = 1
        df.loc[bullish_condition, 'FVG_Top'] = low_3
        df.loc[bullish_condition, 'FVG_Bottom'] = high_1

        df.loc[bearish_condition, 'FVG_Type'] = -1
        df.loc[bearish_condition, 'FVG_Top'] = low_1
        df.loc[bearish_condition, 'FVG_Bottom'] = high_3

        return self._extract_fvg_zones(df)

    def _extract_fvg_zones(self, df: pd.DataFrame) -> list:
        fvg_rows = df[df['FVG_Type'] != 0]
        zones = []
        for index, row in fvg_rows.iterrows():
            fvg_type = "Bullish" if row['FVG_Type'] == 1 else "Bearish"
            zones.append({
                'Creation_Time': index,
                'Type': fvg_type,
                'Top': row['FVG_Top'],
                'Bottom': row['FVG_Bottom'],
                'Midpoint': (row['FVG_Top'] + row['FVG_Bottom']) / 2,
                'Mitigated': False
            })
        return zones

    def update_and_check_signals(self, current_price: float, current_time) -> dict:
        """Verifica si el precio actual activa un FVG no mitigado."""
        for fvg in self.active_fvgs:
            if fvg['Mitigated']: continue

            # Señal de Compra (Mitigando un FVG Alcista)
            if fvg['Type'] == 'Bullish' and current_price <= fvg['Top'] and current_price >= fvg['Bottom']:
                fvg['Mitigated'] = True
                return {"signal": "LONG", "price": current_price, "target": fvg['Top'] + 50, "stop": fvg['Bottom'] - 5}

            # Señal de Venta (Mitigando un FVG Bajista)
            if fvg['Type'] == 'Bearish' and current_price >= fvg['Bottom'] and current_price <= fvg['Top']:
                fvg['Mitigated'] = True
                return {"signal": "SHORT", "price": current_price, "target": fvg['Bottom'] - 50, "stop": fvg['Top'] + 5}

        return None


# ==========================================
# 2. MÓDULO DE GESTIÓN DE RIESGO
# ==========================================
class RiskManager:
    def __init__(self, initial_capital=25000.0, max_risk_pct=0.01, max_daily_dd=0.05):
        self.capital = initial_capital
        self.daily_pnl = 0.0
        self.max_risk_pct = max_risk_pct
        self.max_daily_dd = max_daily_dd

    def can_trade(self):
        if self.daily_pnl < 0 and abs(self.daily_pnl) >= (self.capital * self.max_daily_dd):
            return False
        return True

    def calculate_position_size(self, risk_per_contract: float) -> int:
        allowed_risk_usd = self.capital * self.max_risk_pct
        if risk_per_contract <= 0: return 0
        contracts = int(allowed_risk_usd // (risk_per_contract * 100))
        return contracts if contracts > 0 else 1


# ==========================================
# 3. MÓDULO DE EJECUCIÓN (PSEUDO-BROKER)
# ==========================================
class BrokerAPI:
    def __init__(self, price=7375.50, vix=18.5):
        self.current_price = price
        self.current_vix = vix

    def get_current_price(self):
        return self.current_price

    def get_vix(self):
        return self.current_vix

    def execute_complex_order(self, symbol, strategy_name, legs, quantity):
        pass  # Para backtest, no necesitamos salida


# ==========================================
# 4. CORE DEL BOT
# ==========================================
class SPXTradingBot:
    def __init__(self, initial_capital=25000):
        self.broker = BrokerAPI()
        self.risk = RiskManager(initial_capital=initial_capital)
        self.analyzer = SMCAnalyzer()
        self.symbol = "SPX"
        self.trades = []

    def fetch_and_analyze(self, df: pd.DataFrame):
        """Descarga velas, busca FVG y los almacena en memoria."""
        new_fvgs = self.analyzer.identify_fvgs(df)

        # Agrega FVG nuevos a la lista activa
        for fvg in new_fvgs:
            if fvg not in self.analyzer.active_fvgs:
                self.analyzer.active_fvgs.append(fvg)

    def on_tick(self, current_price, current_vix, current_time):
        """Método que corre continuamente."""
        if not self.risk.can_trade():
            return None

        self.broker.current_price = current_price
        self.broker.current_vix = current_vix

        # Verificar mitigación y obtener señal
        signal = self.analyzer.update_and_check_signals(current_price, current_time)

        if signal:
            return self.route_strategy(signal['signal'], current_vix, current_price)

        return None

    def route_strategy(self, direction, vix, current_price):
        if direction == "LONG":
            if vix >= 20.0:
                return self._calc_bull_put_spread(current_price)
            else:
                return self._calc_long_call(current_price)
        elif direction == "SHORT":
            return None

    def _calc_long_call(self, current_price):
        risk_usd = 15.00
        qty = self.risk.calculate_position_size(risk_usd)
        return {
            "strategy": "Long Call (1DTE)",
            "risk": risk_usd * qty * 100,
            "qty": qty
        }

    def _calc_bull_put_spread(self, current_price):
        risk_usd = 38.00
        qty = self.risk.calculate_position_size(risk_usd)
        return {
            "strategy": "Bull Put Spread (45DTE)",
            "risk": risk_usd * qty * 100,
            "qty": qty
        }


# ==========================================
# BACKTEST ENGINE
# ==========================================
def run_smc_backtest(days=7):
    """Backtest el bot de SMC/FVG durante N días."""
    np.random.seed(2026)

    # Generar datos sintéticos tipo SPX
    n_bars = days * 378  # 378 barras de 5min en 6.3 horas de trading

    dates = pd.bdate_range(end=datetime.datetime.now(), periods=days)
    all_bars = []

    current_price = 7375.0
    annual_drift = 0.11
    annual_vol = 0.155
    dt = 5 / (252 * 6.5 * 60)  # 5 minutos en años

    for day in dates:
        day_open = current_price
        daily_return = np.random.normal((annual_drift - 0.5 * annual_vol**2) / 252,
                                        annual_vol / np.sqrt(252))
        day_close = day_open * np.exp(daily_return)

        # Barras intraday
        intraday_vol = annual_vol / np.sqrt(252 * 6.5)
        n_intraday = 378

        for i in range(n_intraday):
            intrabar_return = np.random.normal(daily_return / n_intraday, intraday_vol / np.sqrt(n_intraday))
            close = current_price * np.exp(intrabar_return)
            high = max(current_price, close) + abs(np.random.normal(0, current_price * intraday_vol * 0.3))
            low = min(current_price, close) - abs(np.random.normal(0, current_price * intraday_vol * 0.3))

            bar_time = day + datetime.timedelta(minutes=i*5)
            all_bars.append({
                "time": bar_time,
                "Open": current_price,
                "High": high,
                "Low": low,
                "Close": close,
                "VIX": max(10, min(50, 18.5 + np.random.normal(0, 2)))
            })
            current_price = close

    df = pd.DataFrame(all_bars)

    # Ejecutar backtest
    bot = SPXTradingBot()
    trades = []
    equity_curve = [25000]

    for idx, row in df.iterrows():
        if idx % 10 == 0:  # Analizar cada 50 minutos
            bot.fetch_and_analyze(df.iloc[max(0, idx-20):idx+1])

        # Verificar señales
        trade = bot.on_tick(row['Close'], row['VIX'], row['time'])

        if trade:
            # Simular resultado (win/loss aleatorio con 75% win rate)
            is_win = np.random.random() < 0.75
            if is_win:
                pnl = trade['risk'] * 0.5  # TP 50%
            else:
                pnl = -trade['risk'] * 3.0  # SL 3x

            equity_curve.append(equity_curve[-1] + pnl)
            trades.append({
                "time": row['time'],
                "strategy": trade['strategy'],
                "pnl": pnl,
                "outcome": "WIN" if is_win else "LOSS"
            })

    return trades, equity_curve, df


if __name__ == "__main__":
    print("Backtesting SPX SMC/FVG Bot...")

    for days in [1, 7, 300]:
        print(f"\n{'='*60}")
        print(f"BACKTEST: {days} DÍAS")
        print(f"{'='*60}\n")

        trades, eq_curve, df = run_smc_backtest(days)

        if trades:
            wins = sum(1 for t in trades if t['outcome'] == 'WIN')
            losses = len(trades) - wins
            total_pnl = sum(t['pnl'] for t in trades)

            print(f"Trades:        {len(trades)}")
            print(f"Wins/Losses:   {wins}/{losses}")
            print(f"Win Rate:      {wins/len(trades)*100:.1f}%")
            print(f"Total P&L:     ${total_pnl:+,.2f}")
            print(f"Capital Final: ${eq_curve[-1]:,.2f}")
            print(f"Retorno:       {(eq_curve[-1]-25000)/25000*100:+.2f}%")
            print(f"Max Drawdown:  ${max(0, max(eq_curve) - min(eq_curve)):,.2f}")
        else:
            print(f"No trades ejecutados en {days} días")
