"""
IV Crush Options Bot — IV Rank Calculator
Calcula IV Rank usando volatilidad histórica como proxy.
"""

import numpy as np
import pandas as pd
import logging

logger = logging.getLogger("IVCalculator")


def calculate_historical_volatility(prices_df, window=20):
    """
    Calcula la volatilidad histórica (HV) anualizada usando retornos logarítmicos.
    
    Args:
        prices_df: DataFrame con columna 'Close'
        window: Ventana de días para el cálculo rolling
    
    Returns:
        Series con HV rolling anualizada (como porcentaje)
    """
    if prices_df is None or len(prices_df) < window + 1:
        return None

    close = prices_df["Close"]
    log_returns = np.log(close / close.shift(1))
    hv = log_returns.rolling(window=window).std() * np.sqrt(252) * 100
    return hv


def calculate_iv_rank(prices_df, lookback_days=252):
    """
    Calcula el IV Rank usando HV como proxy del IV histórico.
    
    Fórmula: IV Rank = (IV Actual - IV Min 52w) / (IV Max 52w - IV Min 52w) × 100
    
    Args:
        prices_df: DataFrame con precios históricos (mínimo 252+ días)
        lookback_days: Días de lookback (252 = 1 año trading)
    
    Returns:
        dict con iv_rank, current_iv, iv_high, iv_low, hv_series
    """
    if prices_df is None or len(prices_df) < 60:
        logger.warning("Datos insuficientes para calcular IV Rank")
        return {
            "iv_rank": None,
            "current_iv": None,
            "iv_high_52w": None,
            "iv_low_52w": None,
            "hv_series": None,
        }

    # Calcular HV rolling de 20 días
    hv = calculate_historical_volatility(prices_df, window=20)

    if hv is None or hv.dropna().empty:
        return {
            "iv_rank": None,
            "current_iv": None,
            "iv_high_52w": None,
            "iv_low_52w": None,
            "hv_series": None,
        }

    # Tomar los últimos N días para el lookback
    hv_clean = hv.dropna()
    lookback = hv_clean.tail(lookback_days)

    if len(lookback) < 20:
        return {
            "iv_rank": None,
            "current_iv": None,
            "iv_high_52w": None,
            "iv_low_52w": None,
            "hv_series": None,
        }

    current_iv = float(lookback.iloc[-1])
    iv_high = float(lookback.max())
    iv_low = float(lookback.min())

    # Evitar división por cero
    if iv_high == iv_low:
        iv_rank = 50.0
    else:
        iv_rank = ((current_iv - iv_low) / (iv_high - iv_low)) * 100

    iv_rank = max(0, min(100, iv_rank))  # Clamp entre 0 y 100

    logger.info(
        f"IV Rank: {iv_rank:.1f}% | Current IV: {current_iv:.1f}% | "
        f"52w High: {iv_high:.1f}% | 52w Low: {iv_low:.1f}%"
    )

    return {
        "iv_rank": round(iv_rank, 1),
        "current_iv": round(current_iv, 1),
        "iv_high_52w": round(iv_high, 1),
        "iv_low_52w": round(iv_low, 1),
        "hv_series": hv_clean.tail(60).tolist(),  # Últimos 60 días para gráfico
    }


def get_atm_iv_from_chain(options_chain, current_price):
    """
    Extrae la IV implícita del contrato ATM (At-The-Money) más cercano.
    Útil si la cadena de opciones tiene datos de IV directos.
    
    Args:
        options_chain: dict con 'puts' y 'calls' DataFrames
        current_price: Precio actual del subyacente
    
    Returns:
        float: IV del ATM put más cercano, o None
    """
    if options_chain is None:
        return None

    try:
        puts = options_chain.get("puts")
        if puts is None or puts.empty:
            return None

        # Encontrar el strike más cercano al precio actual
        puts = puts.copy()
        puts["distance"] = abs(puts["strike"] - current_price)
        atm = puts.loc[puts["distance"].idxmin()]

        iv = atm.get("impliedVolatility", None)
        if iv is not None and iv > 0:
            return round(float(iv) * 100, 1)  # Convertir a porcentaje
        return None
    except Exception as e:
        logger.error(f"Error extrayendo ATM IV: {e}")
        return None
