"""
IV Crush Options Bot — Auto Optimizer
Genera automáticamente los mejores Put Credit Spreads desde la cadena de opciones.
Reemplaza la necesidad de OptionStrat.
"""

import logging
import pandas as pd
import numpy as np
from utils.options_math import evaluate_spread, calculate_pop, calculate_risk_reward
import config

logger = logging.getLogger("AutoOptimizer")


class AutoOptimizer:
    """
    Escanea la cadena de opciones y encuentra los 3 mejores Put Credit Spreads
    que cumplan con las reglas del protocolo IV Crush.
    """

    # Spread widths to scan (distance between strikes)
    SPREAD_WIDTHS = [1, 2, 2.5, 5, 10]

    def optimize(self, options_chain, current_price, support_level, expirations=None, target_expiration=None):
        """
        Busca los mejores Put Credit Spreads automáticamente.
        
        Args:
            options_chain: dict con 'puts' DataFrame y 'expiration'
            current_price: Precio actual del subyacente
            support_level: Soporte técnico de Fase 2
            expirations: Lista de expiraciones disponibles
            target_expiration: Expiración específica (opcional)
        
        Returns:
            dict con top_3 spreads, todas las candidatas, y metadata
        """
        logger.info(f"═══ AUTO-OPTIMIZER: Buscando spreads óptimos ═══")
        logger.info(f"Precio actual: ${current_price} | Soporte: ${support_level}")

        if options_chain is None:
            return {"error": "No hay cadena de opciones disponible", "spreads": []}

        puts = options_chain.get("puts")
        expiration = target_expiration or options_chain.get("expiration", "N/A")

        if puts is None or puts.empty:
            return {"error": "No hay puts disponibles en la cadena", "spreads": []}

        # Filtrar puts con datos válidos
        puts_clean = self._clean_puts(puts, current_price)

        if puts_clean.empty:
            return {"error": "No hay puts válidos después de filtrar", "spreads": []}

        # Generar todas las combinaciones de spreads posibles
        candidates = self._generate_candidates(puts_clean, support_level, expiration)

        if not candidates:
            return {
                "error": "No se encontraron spreads que cumplan criterios mínimos",
                "spreads": [],
                "scanned": len(puts_clean),
            }

        # Evaluar cada candidato contra las reglas
        evaluated = []
        for cand in candidates:
            eval_result = evaluate_spread(cand, support_level)
            eval_result["spread_data"] = cand
            eval_result["name"] = f"${cand['short_strike']}/{cand['long_strike']}P"
            evaluated.append(eval_result)

        # Ordenar: primero los que pasan todo, luego por score, luego por POP
        evaluated.sort(key=lambda x: (
            -int(x["all_passed"]),
            -x["score"],
            -x["pop"],
            x["risk_reward"]["risk_reward_ratio"]
        ))

        # Top 3
        top_3 = evaluated[:3]

        logger.info(f"Escaneados: {len(puts_clean)} puts | Candidatos: {len(candidates)} | Top 3 seleccionados")
        for i, t in enumerate(top_3):
            status = "✅" if t["all_passed"] else "⚠️"
            logger.info(
                f"  #{i+1} {t['name']} | Score: {t['score']} | "
                f"POP: {t['pop']}% | R/R: {t['risk_reward']['risk_reward_ratio']}:1 {status}"
            )

        return {
            "spreads": [self._format_spread(s) for s in top_3],
            "total_candidates": len(candidates),
            "total_passing": sum(1 for e in evaluated if e["all_passed"]),
            "puts_scanned": len(puts_clean),
            "expiration": expiration,
            "support_used": support_level,
            "current_price": current_price,
        }

    def _clean_puts(self, puts_df, current_price):
        """Filtra y limpia el DataFrame de puts."""
        df = puts_df.copy()

        # Columnas necesarias
        required = ["strike", "bid", "ask", "volume", "impliedVolatility"]
        for col in required:
            if col not in df.columns:
                if col in ("bid", "ask"):
                    df[col] = 0
                elif col == "volume":
                    df[col] = 0
                elif col == "impliedVolatility":
                    df[col] = 0

        # Filtrar puts OTM (strike debajo del precio actual)
        df = df[df["strike"] < current_price].copy()

        # Filtrar puts con bid > 0 (liquidez)
        df = df[df["bid"] > 0].copy()

        # Ordenar por strike descendente
        df = df.sort_values("strike", ascending=False).reset_index(drop=True)

        return df

    def _generate_candidates(self, puts_df, support_level, expiration):
        """Genera combinaciones de Put Credit Spreads válidas."""
        candidates = []
        strikes = puts_df["strike"].values

        for i, short_row in puts_df.iterrows():
            short_strike = short_row["strike"]
            short_bid = short_row["bid"]
            short_ask = short_row["ask"]
            short_iv = short_row.get("impliedVolatility", 0)

            # Short put debe estar debajo o cerca del soporte
            # Permitir hasta 3% encima del soporte para no perder candidatos buenos
            if short_strike > support_level * 1.03:
                continue

            # Buscar long puts debajo del short
            for j, long_row in puts_df.iterrows():
                long_strike = long_row["strike"]
                long_ask = long_row["ask"]

                if long_strike >= short_strike:
                    continue

                spread_width = short_strike - long_strike

                # Solo spreads con anchos razonables
                if spread_width < 0.5 or spread_width > 20:
                    continue

                # Calcular crédito estimado (mid price)
                credit = round(short_bid - long_ask, 2)
                if credit <= 0.05:  # Crédito mínimo viable
                    continue

                # Calcular delta estimado desde IV (Black-Scholes simplificado)
                # Usando la relación: Delta ≈ -N(d1) para puts
                # Aproximación: delta ≈ -(1 - strike/current_price) ajustado por IV
                delta = self._estimate_delta(short_strike, support_level, short_iv)

                pop = calculate_pop(delta)
                rr = calculate_risk_reward(credit, spread_width)

                # Pre-filtro rápido
                if pop < 60:  # Muy debajo del mínimo
                    continue
                if rr["risk_reward_ratio"] > 6:  # Demasiado riesgo
                    continue

                candidates.append({
                    "short_strike": float(short_strike),
                    "long_strike": float(long_strike),
                    "credit": float(credit),
                    "delta": float(delta),
                    "pop": float(pop),
                    "expiration": expiration,
                    "short_iv": round(float(short_iv) * 100, 1) if short_iv < 1 else round(float(short_iv), 1),
                    "spread_width": float(spread_width),
                    "name": f"${short_strike}/{long_strike}P",
                })

        return candidates

    def _estimate_delta(self, strike, current_price, iv):
        """
        Estima el delta del put usando una aproximación simplificada.
        Para puts OTM: |delta| ≈ proporción de cuán OTM está, ajustada por IV.
        """
        if current_price <= 0:
            return -0.50

        moneyness = strike / current_price  # < 1 para OTM puts

        # Aproximación basada en distancia al ATM
        # Cuanto más OTM, menor el delta
        if iv > 0:
            iv_adj = max(iv, 0.10)  # Mínimo 10% IV
        else:
            iv_adj = 0.30  # Default 30%

        # Modelo simplificado: delta escala con moneyness y IV
        otm_distance = 1 - moneyness
        delta_magnitude = max(0.01, 0.50 * np.exp(-3 * otm_distance / iv_adj))

        return -round(delta_magnitude, 3)

    def _format_spread(self, evaluated):
        """Formatea un spread evaluado para el frontend."""
        sd = evaluated["spread_data"]
        return {
            "name": evaluated["name"],
            "short_strike": sd["short_strike"],
            "long_strike": sd["long_strike"],
            "credit": sd["credit"],
            "delta": sd["delta"],
            "pop": evaluated["pop"],
            "expiration": sd["expiration"],
            "spread_width": sd.get("spread_width", abs(sd["short_strike"] - sd["long_strike"])),
            "short_iv": sd.get("short_iv", 0),
            "score": evaluated["score"],
            "all_passed": evaluated["all_passed"],
            "risk_reward": evaluated["risk_reward"],
            "breakeven": evaluated["breakeven"],
            "rules": evaluated["rules"],
            "warnings": evaluated["warnings"],
        }
