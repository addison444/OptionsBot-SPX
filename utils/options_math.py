"""
IV Crush Options Bot — Options Math
Cálculos fundamentales para Put Credit Spreads.
"""

import logging

logger = logging.getLogger("OptionsMath")


def calculate_pop(short_put_delta):
    """
    Calcula la Probabilidad de Ganancia (POP) de un Put Credit Spread.
    POP ≈ 1 - |Delta del Short Put|
    
    Args:
        short_put_delta: Delta del put vendido (negativo, ej: -0.20)
    
    Returns:
        float: POP como porcentaje (ej: 80.0)
    """
    delta = abs(short_put_delta)
    pop = (1 - delta) * 100
    return round(pop, 1)


def calculate_risk_reward(credit, spread_width, multiplier=100):
    """
    Calcula el ratio Riesgo/Beneficio de un vertical spread.
    
    Args:
        credit: Crédito recibido por contrato (ej: 0.50)
        spread_width: Diferencia entre strikes (ej: 5.0)
        multiplier: Multiplicador de contrato (100 para equity options)
    
    Returns:
        dict con max_risk, max_profit, risk_reward_ratio, roi
    """
    max_profit = credit * multiplier
    max_risk = (spread_width - credit) * multiplier
    
    if max_profit == 0:
        ratio = float("inf")
        roi = 0
    else:
        ratio = max_risk / max_profit
        roi = (max_profit / max_risk) * 100 if max_risk > 0 else 0

    return {
        "max_profit": round(max_profit, 2),
        "max_risk": round(max_risk, 2),
        "risk_reward_ratio": round(ratio, 2),
        "roi": round(roi, 1),
    }


def calculate_breakeven(short_put_strike, credit):
    """
    Calcula el punto de equilibrio de un Put Credit Spread.
    Breakeven = Short Put Strike - Crédito recibido
    
    Args:
        short_put_strike: Strike del put vendido
        credit: Crédito recibido
    
    Returns:
        float: Precio de breakeven
    """
    return round(short_put_strike - credit, 2)


def calculate_take_profit_price(credit, take_profit_pct=0.80):
    """
    Calcula el precio de recompra para cerrar al X% del crédito.
    
    Args:
        credit: Crédito inicial recibido (ej: 1.00)
        take_profit_pct: Porcentaje del crédito a capturar (0.80 = 80%)
    
    Returns:
        float: Precio de recompra del spread (ej: 0.20 para cerrar al 80%)
    """
    buyback_price = credit * (1 - take_profit_pct)
    return round(buyback_price, 2)


def evaluate_spread(spread_data, support_level):
    """
    Evalúa un spread individual contra las 3 reglas del protocolo.
    
    Args:
        spread_data: dict con short_strike, long_strike, credit, delta, pop
        support_level: Nivel de soporte técnico de Fase 2
    
    Returns:
        dict con score, passed_rules, warnings
    """
    short_strike = spread_data["short_strike"]
    long_strike = spread_data["long_strike"]
    credit = spread_data["credit"]
    pop = spread_data.get("pop", 0)
    delta = spread_data.get("delta", 0)

    spread_width = abs(short_strike - long_strike)
    rr = calculate_risk_reward(credit, spread_width)

    # Si no viene POP, calcularlo del delta
    if pop == 0 and delta != 0:
        pop = calculate_pop(delta)

    rules = []
    warnings = []
    score = 0

    # Regla 1: Short Put debajo del soporte
    if short_strike < support_level:
        rules.append({"rule": "Short Put < Soporte", "passed": True, "detail": f"${short_strike} < ${support_level}"})
        score += 35
    else:
        rules.append({"rule": "Short Put < Soporte", "passed": False, "detail": f"${short_strike} ≥ ${support_level}"})
        warnings.append(f"⚠️ Short Put (${short_strike}) está en/sobre el soporte (${support_level})")

    # Regla 2: POP > 75%
    if pop >= 75:
        rules.append({"rule": "POP > 75%", "passed": True, "detail": f"{pop}%"})
        score += 35
    else:
        rules.append({"rule": "POP > 75%", "passed": False, "detail": f"{pop}%"})
        warnings.append(f"⚠️ POP ({pop}%) debajo del mínimo requerido (75%)")

    # Regla 3: R/R ≤ 4:1
    if rr["risk_reward_ratio"] <= 4.0:
        rules.append({"rule": "R/R ≤ 4:1", "passed": True, "detail": f"{rr['risk_reward_ratio']}:1"})
        score += 30
    else:
        rules.append({"rule": "R/R ≤ 4:1", "passed": False, "detail": f"{rr['risk_reward_ratio']}:1"})
        warnings.append(f"⚠️ Ratio R/R ({rr['risk_reward_ratio']}:1) excede el máximo de 4:1")

    # Bonus por margen extra debajo del soporte
    if short_strike < support_level:
        margin_pct = ((support_level - short_strike) / support_level) * 100
        if margin_pct > 2:
            score += 5  # Bonus por margen de seguridad extra

    all_passed = all(r["passed"] for r in rules)

    return {
        "score": min(score, 100),
        "all_passed": all_passed,
        "rules": rules,
        "warnings": warnings,
        "risk_reward": rr,
        "pop": pop,
        "breakeven": calculate_breakeven(short_strike, credit),
    }
