"""
IV Crush Options Bot — Fase 3: Selector de Spreads
Evalúa los 3 spreads de OptionStrat y selecciona el ganador.
"""

import logging
from utils.options_math import evaluate_spread

logger = logging.getLogger("SpreadSelector")


class SpreadSelector:
    """Fase 3: Evaluación y selección del mejor Put Credit Spread."""

    def evaluate_spreads(self, spreads, support_level):
        """
        Evalúa 3 Put Credit Spreads contra las reglas del protocolo.
        
        Args:
            spreads: Lista de dicts, cada uno con:
                - name: Identificador (ej: "Spread A")
                - short_strike: Strike del put vendido
                - long_strike: Strike del put comprado
                - credit: Crédito recibido por contrato
                - delta: Delta del short put (negativo)
                - pop: Probabilidad de ganancia (%)
                - expiration: Fecha de expiración
            support_level: Nivel de soporte técnico de Fase 2
        
        Returns:
            dict con evaluaciones individuales, ganador, y ranking
        """
        logger.info(f"═══ FASE 3: EVALUACIÓN DE SPREADS ═══")
        logger.info(f"Soporte de referencia: ${support_level}")

        evaluations = []

        for i, spread in enumerate(spreads):
            name = spread.get("name", f"Spread {chr(65 + i)}")
            logger.info(f"Evaluando {name}...")

            eval_result = evaluate_spread(spread, support_level)
            eval_result["name"] = name
            eval_result["spread_data"] = spread

            evaluations.append(eval_result)

            status = "✅ APROBADO" if eval_result["all_passed"] else "⚠️ FALLAS DETECTADAS"
            logger.info(f"  {name}: {status} | Score: {eval_result['score']}/100")

        # ─── RANKING ───
        # Primero los que pasan todo, luego por score descendente
        evaluations.sort(key=lambda x: (-int(x["all_passed"]), -x["score"]))

        winner = evaluations[0] if evaluations else None
        has_valid_winner = winner and winner["all_passed"]

        result = {
            "evaluations": evaluations,
            "winner": winner,
            "has_valid_winner": has_valid_winner,
            "support_used": support_level,
            "ranking": [
                {
                    "rank": i + 1,
                    "name": e["name"],
                    "score": e["score"],
                    "all_passed": e["all_passed"],
                    "pop": e["pop"],
                    "risk_reward": e["risk_reward"]["risk_reward_ratio"],
                }
                for i, e in enumerate(evaluations)
            ],
        }

        if has_valid_winner:
            logger.info(f"🏆 GANADOR: {winner['name']} | Score: {winner['score']}/100")
        else:
            logger.warning("⚠️ Ningún spread cumple todas las reglas. El de mayor score se muestra como referencia.")

        return result
