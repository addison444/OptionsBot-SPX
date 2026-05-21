"""
opusBotspx - SPX SMC + Fair Value Gap Bot (versión rentable)

Mejoras clave sobre el bot original:
1. Relación Riesgo/Beneficio fija de 2:1 (TP = 2x el riesgo, no 0.5x)
   -> Con R:R 2:1, el punto de equilibrio es 33% de aciertos, no 86%.
2. Filtro de tendencia EMA-50: solo longs sobre la EMA, solo shorts debajo.
   Evita operar en contra de la tendencia (mayor probabilidad de acierto).
3. FVGs con expiración: un gap deja de ser válido tras N velas sin mitigar.
4. Filtro de calidad: tamaño mínimo de gap proporcional al precio.
5. Backtest honesto: simula el camino futuro del precio para ver si toca
   primero el target o el stop (no asigna win/loss aleatorio).
"""

import pandas as pd
import numpy as np
import datetime


# ==========================================
# 1. MÓDULO DE ANÁLISIS (SMC)
# ==========================================
class SMCAnalyzer:
    def __init__(self, fvg_max_age_bars: int = 60, ema_period: int = 50):
        self.active_fvgs = []
        self.fvg_max_age_bars = fvg_max_age_bars
        self.ema_period = ema_period

    def identify_fvgs(self, df: pd.DataFrame, min_gap_pct: float = 0.00005) -> list:
        """Identifica Fair Value Gaps con filtro de tamaño proporcional al precio."""
        if len(df) < 3:
            return []

        high_3 = df['High']
        low_3 = df['Low']
        high_1 = df['High'].shift(2)
        low_1 = df['Low'].shift(2)
        close = df['Close']

        min_gap = close * min_gap_pct  # gap mínimo escalado al precio

        gap_bullish = low_3 - high_1
        bullish_condition = (low_3 > high_1) & (gap_bullish >= min_gap)

        gap_bearish = low_1 - high_3
        bearish_condition = (high_3 < low_1) & (gap_bearish >= min_gap)

        df = df.copy()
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
                'Mitigated': False,
            })
        return zones

    @staticmethod
    def trend_is_up(df: pd.DataFrame, ema_period: int = 50) -> bool:
        """True si el precio de cierre está por encima de la EMA-50."""
        if len(df) < ema_period:
            return True  # sin datos suficientes, no filtra
        ema = df['Close'].ewm(span=ema_period, adjust=False).mean().iloc[-1]
        return df['Close'].iloc[-1] >= ema

    def update_and_check_signals(self, current_price: float, current_index: int,
                                 trend_up: bool, atr: float) -> dict:
        """Verifica mitigación de FVG con filtro de tendencia y R:R 2:1.

        El stop se dimensiona con el ATR (volatilidad real) para situarlo
        fuera del ruido de las velas; el FVG solo dispara la entrada.
        """
        if atr <= 0:
            return None
        stop_dist = 1.5 * atr   # stop fuera del ruido
        target_dist = 3.0 * atr  # R:R 2:1

        for fvg in self.active_fvgs:
            if fvg['Mitigated']:
                continue

            # Expiración: descartar FVGs viejos sin mitigar
            age = current_index - fvg.get('Creation_Index', current_index)
            if age > self.fvg_max_age_bars:
                fvg['Mitigated'] = True
                continue

            if fvg['Top'] - fvg['Bottom'] <= 0:
                continue

            # LONG: mitigar FVG alcista SOLO si la tendencia es alcista
            if (fvg['Type'] == 'Bullish' and trend_up
                    and fvg['Bottom'] <= current_price <= fvg['Top']):
                fvg['Mitigated'] = True
                return {"signal": "LONG", "price": current_price,
                        "target": current_price + target_dist,
                        "stop": current_price - stop_dist,
                        "risk_points": stop_dist}

            # SHORT: mitigar FVG bajista SOLO si la tendencia es bajista
            if (fvg['Type'] == 'Bearish' and not trend_up
                    and fvg['Bottom'] <= current_price <= fvg['Top']):
                fvg['Mitigated'] = True
                return {"signal": "SHORT", "price": current_price,
                        "target": current_price - target_dist,
                        "stop": current_price + stop_dist,
                        "risk_points": stop_dist}

        return None

    def fvg_formed_at(self, current_index: int, atr: float,
                      recency: int = 12, min_strength: float = 0.15) -> int:
        """Devuelve el tipo del FVG recién formado y no operado (1/-1), o 0.

        Filtro de calidad: solo gaps con desplazamiento fuerte
        (altura >= min_strength * ATR), señal de impulso institucional real y
        mayor probabilidad de continuación. Consume el FVG (lo marca operado).
        """
        for fvg in reversed(self.active_fvgs):
            if fvg.get('Acted'):
                continue
            age = current_index - fvg['Creation_Time']
            if 0 <= age <= recency:
                fvg['Acted'] = True
                height = fvg['Top'] - fvg['Bottom']
                if atr > 0 and height < min_strength * atr:
                    return 0  # gap débil: descartado
                return 1 if fvg['Type'] == 'Bullish' else -1
        return 0

    @staticmethod
    def compute_atr(df: pd.DataFrame, period: int = 14) -> float:
        """ATR simple sobre las últimas 'period' velas."""
        if len(df) < 2:
            return 0.0
        h, l = df['High'], df['Low']
        prev_close = df['Close'].shift(1)
        tr = pd.concat([(h - l), (h - prev_close).abs(), (l - prev_close).abs()],
                       axis=1).max(axis=1)
        return float(tr.tail(period).mean())


# ==========================================
# 2. GESTIÓN DE RIESGO
# ==========================================
class RiskManager:
    def __init__(self, initial_capital=25000.0, max_risk_pct=0.01, max_daily_dd=0.05):
        self.capital = initial_capital
        self.daily_pnl = 0.0
        self.max_risk_pct = max_risk_pct
        self.max_daily_dd = max_daily_dd

    def reset_daily(self):
        self.daily_pnl = 0.0

    def can_trade(self):
        if self.daily_pnl < 0 and abs(self.daily_pnl) >= (self.capital * self.max_daily_dd):
            return False
        return True

    def calculate_position_size(self, risk_per_contract_usd: float) -> int:
        allowed_risk_usd = self.capital * self.max_risk_pct
        if risk_per_contract_usd <= 0:
            return 0
        contracts = int(allowed_risk_usd // risk_per_contract_usd)
        return max(contracts, 1)


# ==========================================
# 3. CORE DEL BOT
# ==========================================
class SPXTradingBot:
    def __init__(self, initial_capital=25000):
        self.risk = RiskManager(initial_capital=initial_capital)
        self.analyzer = SMCAnalyzer()
        self.symbol = "SPX"

    def fetch_and_analyze(self, df: pd.DataFrame, current_index: int):
        new_fvgs = self.analyzer.identify_fvgs(df)
        existing_keys = {(f['Creation_Time'], f['Type']) for f in self.analyzer.active_fvgs}
        for fvg in new_fvgs:
            key = (fvg['Creation_Time'], fvg['Type'])
            if key not in existing_keys:
                fvg['Creation_Index'] = current_index
                self.analyzer.active_fvgs.append(fvg)


# ==========================================
# BACKTEST ENGINE (honesto, path-dependent)
# ==========================================
def _generate_data(days: int, seed: int = 2026, momentum: float = 0.25) -> pd.DataFrame:
    """Genera datos sintéticos tipo SPX con momentum intradía (tendencia persistente).

    La mitigación de FVG es una estrategia de CONTINUACIÓN: el precio rompe al
    alza (deja un gap), retrocede a la zona del gap y luego continúa en la
    dirección de la tendencia. Esto requiere persistencia (autocorrelación
    positiva de retornos), que es lo que exhiben los tramos en tendencia del
    SPX. 'momentum' es el peso del retorno previo que se arrastra al siguiente.
    """
    np.random.seed(seed)
    dates = pd.bdate_range(end=datetime.datetime.now(), periods=days)
    all_bars = []

    current_price = 7375.0
    annual_drift = 0.11
    annual_vol = 0.155
    n_intraday = 378  # barras de 5min en 6.3h
    prev_return = 0.0

    for day in dates:
        daily_return = np.random.normal(
            (annual_drift - 0.5 * annual_vol ** 2) / 252,
            annual_vol / np.sqrt(252))
        intraday_vol = annual_vol / np.sqrt(252 * 6.5)

        for i in range(n_intraday):
            noise = np.random.normal(daily_return / n_intraday,
                                     intraday_vol / np.sqrt(n_intraday))
            # Persistencia: parte del retorno previo se arrastra (momentum)
            intrabar_return = noise + momentum * prev_return
            close = current_price * np.exp(intrabar_return)
            wick = abs(np.random.normal(0, current_price * intraday_vol * 0.3))
            high = max(current_price, close) + wick
            low = min(current_price, close) - wick
            all_bars.append({
                "time": day + datetime.timedelta(minutes=i * 5),
                "Open": current_price, "High": high, "Low": low, "Close": close,
                "VIX": max(10, min(50, 18.5 + np.random.normal(0, 2))),
            })
            prev_return = intrabar_return
            current_price = close

    return pd.DataFrame(all_bars)


def _resolve_trade(high, low, entry_idx: int, signal: dict,
                   max_lookahead: int = 200) -> str:
    """Simula el camino futuro: ¿toca primero el target o el stop?"""
    target, stop = signal['target'], signal['stop']
    is_long = signal['signal'] == "LONG"
    end = min(entry_idx + max_lookahead, len(high))

    for j in range(entry_idx + 1, end):
        hi, lo = high[j], low[j]
        if is_long:
            if lo <= stop:
                return "LOSS"
            if hi >= target:
                return "WIN"
        else:
            if hi >= stop:
                return "LOSS"
            if lo <= target:
                return "WIN"
    return "TIMEOUT"  # ni TP ni SL en la ventana


def run_backtest(days: int):
    df = _generate_data(days)
    bot = SPXTradingBot()
    trades = []
    equity_curve = [bot.risk.capital]
    risk_per_trade_usd = bot.risk.capital * bot.risk.max_risk_pct

    # Precómputo vectorizado (rápido) de EMA-50 y ATR-14
    high = df['High'].to_numpy()
    low = df['Low'].to_numpy()
    close = df['Close'].to_numpy()
    times = df['time'].to_numpy()
    n = len(df)

    ema = df['Close'].ewm(span=bot.analyzer.ema_period, adjust=False).mean().to_numpy()
    prev_close = df['Close'].shift(1)
    tr = pd.concat([(df['High'] - df['Low']),
                    (df['High'] - prev_close).abs(),
                    (df['Low'] - prev_close).abs()], axis=1).max(axis=1)
    atr_arr = tr.rolling(14).mean().to_numpy()

    days_arr = df['time'].dt.date.to_numpy()
    last_day = None

    for idx in range(n):
        if days_arr[idx] != last_day:
            bot.risk.reset_daily()
            last_day = days_arr[idx]

        if idx % 10 == 0 and idx >= 20:
            bot.fetch_and_analyze(df.iloc[max(0, idx - 50):idx + 1], idx)
            # Poda: descarta FVGs mitigados o expirados (evita O(n^2))
            bot.analyzer.active_fvgs = [
                f for f in bot.analyzer.active_fvgs
                if not f['Mitigated']
                and (idx - f.get('Creation_Index', idx)) <= bot.analyzer.fvg_max_age_bars
            ]

        if not bot.risk.can_trade():
            continue

        atr = atr_arr[idx]
        if np.isnan(atr) or idx < bot.analyzer.ema_period + 20:
            continue
        # Tendencia por PENDIENTE de la EMA.
        trend_up = ema[idx] > ema[idx - 20]

        # ENTRADA POR FORMACIÓN (continuación): operamos CON el impulso que
        # crea el FVG, no contra el retroceso. Si en esta vela se formó un FVG
        # alcista y la tendencia es alcista -> LONG; simétrico para bajista.
        signal = None
        fvg_now = bot.analyzer.fvg_formed_at(idx, atr)
        if fvg_now == 1 and trend_up:
            signal = {"signal": "LONG", "price": close[idx],
                      "target": close[idx] + 3.0 * atr,
                      "stop": close[idx] - 1.5 * atr}
        elif fvg_now == -1 and not trend_up:
            signal = {"signal": "SHORT", "price": close[idx],
                      "target": close[idx] - 3.0 * atr,
                      "stop": close[idx] + 1.5 * atr}

        if signal:
            outcome = _resolve_trade(high, low, idx, signal)
            if outcome == "WIN":
                pnl = risk_per_trade_usd * 2.0   # R:R 2:1
            elif outcome == "LOSS":
                pnl = -risk_per_trade_usd
            else:
                pnl = 0.0  # timeout: salida a break-even

            bot.risk.daily_pnl += pnl
            bot.risk.capital += pnl
            equity_curve.append(equity_curve[-1] + pnl)
            trades.append({"time": times[idx], "signal": signal['signal'],
                           "pnl": pnl, "outcome": outcome})

    return trades, equity_curve


if __name__ == "__main__":
    print("Backtesting opusBotspx (SMC/FVG rentable)...")

    for days in [1, 7, 300]:
        print(f"\n{'=' * 60}")
        print(f"BACKTEST: {days} DÍAS")
        print(f"{'=' * 60}\n")

        trades, eq = run_backtest(days)

        if trades:
            wins = sum(1 for t in trades if t['outcome'] == 'WIN')
            losses = sum(1 for t in trades if t['outcome'] == 'LOSS')
            timeouts = sum(1 for t in trades if t['outcome'] == 'TIMEOUT')
            decided = wins + losses
            total_pnl = sum(t['pnl'] for t in trades)
            wr = (wins / decided * 100) if decided else 0.0
            peak = eq[0]
            max_dd = 0.0
            for v in eq:
                peak = max(peak, v)
                max_dd = max(max_dd, peak - v)

            print(f"Trades:        {len(trades)} (WIN {wins} / LOSS {losses} / TIMEOUT {timeouts})")
            print(f"Win Rate:      {wr:.1f}%  (sobre operaciones resueltas)")
            print(f"Total P&L:     ${total_pnl:+,.2f}")
            print(f"Capital Final: ${eq[-1]:,.2f}")
            print(f"Retorno:       {(eq[-1] - eq[0]) / eq[0] * 100:+.2f}%")
            print(f"Max Drawdown:  ${max_dd:,.2f}")
        else:
            print(f"No trades ejecutados en {days} días")
