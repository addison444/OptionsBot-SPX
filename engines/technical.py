"""
IV Crush Options Bot — Fase 2: Análisis Técnico Contextual
Determina tendencia, SMA 50, y nivel de soporte clave.
"""

import numpy as np
import pandas as pd
import logging
import config

logger = logging.getLogger("TechnicalAnalyst")


class TechnicalAnalyst:
    """Fase 2: Análisis técnico para identificar tendencia y soporte."""

    def analyze(self, prices_df, current_price, symbol=""):
        """
        Ejecuta análisis técnico completo.
        
        Args:
            prices_df: DataFrame de precios históricos (OHLCV)
            current_price: Precio actual del subyacente
            symbol: Ticker (para logging)
        
        Returns:
            dict con sma50, tendencia, soporte, datos para gráfico
        """
        logger.info(f"═══ FASE 2: ANÁLISIS TÉCNICO — {symbol} ═══")

        result = {
            "symbol": symbol,
            "current_price": current_price,
            "sma50": None,
            "above_sma50": None,
            "trend": "Indeterminado",
            "support_level": None,
            "support_type": "",
            "support_details": [],
            "chart_data": None,
        }

        if prices_df is None or len(prices_df) < config.SMA_PERIOD:
            logger.warning(f"Datos insuficientes para análisis técnico ({len(prices_df) if prices_df is not None else 0} barras)")
            return result

        df = prices_df.copy()

        # ─── SMA 50 ───
        df["SMA50"] = df["Close"].rolling(window=config.SMA_PERIOD).mean()
        sma50 = round(float(df["SMA50"].iloc[-1]), 2)
        above_sma50 = current_price > sma50

        result["sma50"] = sma50
        result["above_sma50"] = above_sma50

        # ─── TENDENCIA PRINCIPAL ───
        if len(df) >= 20:
            sma20 = df["Close"].rolling(20).mean().iloc[-1]
            sma50_val = sma50

            price_vs_sma50_pct = ((current_price - sma50_val) / sma50_val) * 100

            if above_sma50 and price_vs_sma50_pct > 2:
                result["trend"] = "Alcista Fuerte"
            elif above_sma50:
                result["trend"] = "Alcista"
            elif price_vs_sma50_pct < -2:
                result["trend"] = "Bajista Fuerte"
            elif not above_sma50:
                result["trend"] = "Bajista"
            else:
                result["trend"] = "Lateral"

        # ─── IDENTIFICACIÓN DE SOPORTES ───
        supports = []

        # Método 1: Mínimos recientes (últimos 20 días)
        recent = df.tail(config.SUPPORT_LOOKBACK_DAYS)
        if len(recent) >= 5:
            recent_low = round(float(recent["Low"].min()), 2)
            supports.append({
                "level": recent_low,
                "type": "Mínimo Reciente",
                "strength": 3,
                "detail": f"Mínimo de {config.SUPPORT_LOOKBACK_DAYS} días: ${recent_low}",
            })

        # Método 2: Pivot Points (Standard)
        if len(df) >= 2:
            prev = df.iloc[-2]
            pp_high = float(prev["High"])
            pp_low = float(prev["Low"])
            pp_close = float(prev["Close"])
            pivot = (pp_high + pp_low + pp_close) / 3
            s1 = round(2 * pivot - pp_high, 2)
            s2 = round(pivot - (pp_high - pp_low), 2)
            
            supports.append({
                "level": s1,
                "type": "Pivot S1",
                "strength": 2,
                "detail": f"Soporte Pivot S1: ${s1}",
            })
            supports.append({
                "level": s2,
                "type": "Pivot S2",
                "strength": 2,
                "detail": f"Soporte Pivot S2: ${s2}",
            })

        # Método 3: Nivel de alto volumen (Volume Profile simplificado)
        if len(df) >= 20 and "Volume" in df.columns:
            vol_df = df.tail(30).copy()
            # Buscar el precio con mayor volumen acumulado
            price_bins = pd.cut(vol_df["Close"], bins=10)
            vol_profile = vol_df.groupby(price_bins, observed=True)["Volume"].sum()
            if not vol_profile.empty:
                max_vol_bin = vol_profile.idxmax()
                vol_support = round(float(max_vol_bin.left), 2)
                if vol_support < current_price:
                    supports.append({
                        "level": vol_support,
                        "type": "Volumen Alto",
                        "strength": 4,
                        "detail": f"Zona de alto volumen: ${vol_support}",
                    })

        # Método 4: SMA 50 como soporte dinámico (si está debajo del precio)
        if above_sma50:
            supports.append({
                "level": sma50,
                "type": "SMA 50",
                "strength": 3,
                "detail": f"SMA 50 como soporte dinámico: ${sma50}",
            })

        # ─── SELECCIONAR EL SOPORTE MÁS FUERTE debajo del precio ───
        valid_supports = [s for s in supports if s["level"] < current_price]
        
        if valid_supports:
            # Ordenar por fuerza (mayor primero), luego por cercanía al precio (más cercano primero)
            valid_supports.sort(key=lambda x: (-x["strength"], -(x["level"])))
            best_support = valid_supports[0]
            result["support_level"] = best_support["level"]
            result["support_type"] = best_support["type"]
        else:
            # Fallback: usar el mínimo reciente
            result["support_level"] = round(float(df.tail(20)["Low"].min()), 2)
            result["support_type"] = "Mínimo Absoluto"

        result["support_details"] = [
            {"level": s["level"], "type": s["type"], "strength": s["strength"]}
            for s in sorted(valid_supports, key=lambda x: -x["level"])
        ] if valid_supports else []

        # ─── DATOS PARA GRÁFICO ───
        chart_df = df.tail(60)
        result["chart_data"] = {
            "dates": [d.strftime("%Y-%m-%d") for d in chart_df.index],
            "close": [round(float(x), 2) for x in chart_df["Close"]],
            "high": [round(float(x), 2) for x in chart_df["High"]],
            "low": [round(float(x), 2) for x in chart_df["Low"]],
            "sma50": [round(float(x), 2) if not np.isnan(x) else None for x in chart_df["SMA50"]],
            "volume": [int(x) for x in chart_df["Volume"]],
        }

        logger.info(
            f"{symbol}: Tendencia={result['trend']} | SMA50=${sma50} | "
            f"{'Por encima ✅' if above_sma50 else 'Por debajo ⚠️'} | "
            f"Soporte=${result['support_level']} ({result['support_type']})"
        )

        return result
