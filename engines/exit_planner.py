"""
IV Crush Options Bot — Fase 4: Plan de Salida / Ejecución
Genera los números exactos para ingresar al broker.
"""

import logging
from utils.options_math import (
    calculate_breakeven,
    calculate_take_profit_price,
    calculate_risk_reward,
)
import config

logger = logging.getLogger("ExitPlanner")


class ExitPlanner:
    """Fase 4: Genera el plan de ejecución con números exactos para el broker."""

    def generate_plan(self, winner_evaluation, screener_data=None, technical_data=None):
        """
        Genera el plan de ejecución completo para el spread ganador.
        
        Args:
            winner_evaluation: Resultado de evaluate_spread() del ganador
            screener_data: Datos de Fase 1 (opcional, para contexto)
            technical_data: Datos de Fase 2 (opcional, para contexto)
        
        Returns:
            dict con todos los números exactos para el broker
        """
        logger.info(f"═══ FASE 4: PLAN DE EJECUCIÓN ═══")

        spread = winner_evaluation["spread_data"]
        short_strike = spread["short_strike"]
        long_strike = spread["long_strike"]
        credit = spread["credit"]
        expiration = spread.get("expiration", "N/A")

        spread_width = abs(short_strike - long_strike)
        rr = calculate_risk_reward(credit, spread_width)
        breakeven = calculate_breakeven(short_strike, credit)
        tp_price = calculate_take_profit_price(credit, config.TAKE_PROFIT_PCT)
        tp_profit = round((credit - tp_price) * config.CONTRACT_MULTIPLIER, 2)

        plan = {
            # ─── IDENTIFICACIÓN DEL TRADE ───
            "trade_type": "Put Credit Spread (Vertical)",
            "strategy": "Earnings IV Crush",
            "expiration": expiration,

            # ─── LEGS ───
            "short_put": {
                "action": "SELL TO OPEN",
                "strike": short_strike,
                "type": "PUT",
            },
            "long_put": {
                "action": "BUY TO OPEN",
                "strike": long_strike,
                "type": "PUT",
            },
            "spread_width": spread_width,

            # ─── NÚMEROS PARA EL BROKER ───
            "entry": {
                "order_type": "LIMIT — Credit Spread",
                "credit_per_contract": credit,
                "credit_total": round(credit * config.CONTRACT_MULTIPLIER, 2),
                "instruction": f"Vender spread por un crédito mínimo de ${credit:.2f}",
            },

            "take_profit": {
                "order_type": "LIMIT — GTC (Good Till Cancelled)",
                "buyback_price": tp_price,
                "buyback_total": round(tp_price * config.CONTRACT_MULTIPLIER, 2),
                "profit_captured_pct": f"{config.TAKE_PROFIT_PCT * 100:.0f}%",
                "net_profit_per_contract": tp_profit,
                "instruction": f"Recomprar spread a ${tp_price:.2f} (GTC). Ganancia neta: ${tp_profit:.2f}/contrato",
            },

            "risk": {
                "max_risk_per_contract": rr["max_risk"],
                "max_profit_per_contract": rr["max_profit"],
                "risk_reward_ratio": f"{rr['risk_reward_ratio']}:1",
                "roi_if_win": f"{rr['roi']:.1f}%",
                "breakeven_price": breakeven,
            },

            # ─── MÉTRICAS DE PROBABILIDAD ───
            "probability": {
                "pop": winner_evaluation["pop"],
                "score": winner_evaluation["score"],
            },
        }

        # ─── CONTEXTO ADICIONAL (si disponible) ───
        if screener_data:
            info = screener_data.get("data", {}).get("info", {})
            plan["context"] = {
                "symbol": info.get("symbol", ""),
                "name": info.get("name", ""),
                "current_price": info.get("price", 0),
                "earnings_date": screener_data.get("data", {}).get("earnings", {}).get("date", "N/A"),
            }

        if technical_data:
            plan["technical"] = {
                "trend": technical_data.get("trend", ""),
                "sma50": technical_data.get("sma50", 0),
                "support": technical_data.get("support_level", 0),
            }

        # ─── RESUMEN EJECUTIVO ───
        plan["summary"] = (
            f"📋 ORDEN: Vender {short_strike}P / Comprar {long_strike}P — Exp: {expiration}\n"
            f"💰 CRÉDITO: ${credit:.2f} (${credit * 100:.2f}/contrato)\n"
            f"🎯 TAKE-PROFIT: Recomprar a ${tp_price:.2f} → Ganancia ${tp_profit:.2f}\n"
            f"🛡️ RIESGO MÁX: ${rr['max_risk']:.2f}/contrato\n"
            f"📊 POP: {winner_evaluation['pop']}% | R/R: {rr['risk_reward_ratio']}:1 | ROI: {rr['roi']:.1f}%\n"
            f"📍 BREAKEVEN: ${breakeven:.2f}"
        )

        logger.info(f"Plan generado exitosamente para {short_strike}/{long_strike} Put Spread")
        logger.info(plan["summary"])

        return plan
