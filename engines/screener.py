"""
IV Crush Options Bot — Fase 1: Screener de Validación
Verifica si un ticker cumple las reglas estrictas de entrada para IV Crush.
"""

import logging
import config
from utils.data_fetcher import DataFetcher
from utils.iv_calculator import calculate_iv_rank, get_atm_iv_from_chain

logger = logging.getLogger("Screener")


class Screener:
    """Fase 1: Validación de criterios de entrada."""

    def __init__(self, data_fetcher=None):
        self.fetcher = data_fetcher or DataFetcher()

    def validate(self, symbol):
        """
        Ejecuta las 4 validaciones del screener.
        
        Returns:
            dict con resultados por criterio, pass/fail global, y datos recopilados
        """
        logger.info(f"═══ FASE 1: SCREENER — {symbol} ═══")

        data = self.fetcher.get_all_data(symbol)
        results = {
            "symbol": symbol.upper(),
            "passed": False,
            "criteria": [],
            "warnings": [],
            "data": {},
        }

        if data["info"] is None:
            results["warnings"].append(f"❌ No se encontraron datos para {symbol}")
            return results

        info = data["info"]
        earnings = data["earnings"]

        # ─── CRITERIO 1: Earnings en 1-3 días ───
        earnings_check = {
            "name": "Earnings Proximity",
            "description": f"Earnings en los próximos {config.EARNINGS_WINDOW_DAYS} días",
            "passed": False,
            "value": None,
            "detail": "",
        }

        if earnings["date"] and earnings["days_until"] is not None:
            days = earnings["days_until"]
            earnings_check["value"] = f"{days} días ({earnings['date']})"
            if 0 <= days <= config.EARNINGS_WINDOW_DAYS:
                earnings_check["passed"] = True
                earnings_check["detail"] = f"✅ Earnings en {days} día(s): {earnings['date']}"
            elif days < 0:
                earnings_check["detail"] = f"⚠️ Earnings ya pasaron hace {abs(days)} día(s)"
                results["warnings"].append(
                    f"Los earnings de {symbol} ya ocurrieron el {earnings['date']}. "
                    "El IV Crush ya pudo haber sucedido."
                )
            else:
                earnings_check["detail"] = f"⚠️ Earnings en {days} días — fuera de ventana de {config.EARNINGS_WINDOW_DAYS} días"
                results["warnings"].append(
                    f"Earnings de {symbol} están a {days} días. "
                    f"La ventana óptima es ≤{config.EARNINGS_WINDOW_DAYS} días."
                )
        else:
            earnings_check["value"] = "No encontrada"
            earnings_check["detail"] = "⚠️ Fecha de earnings no disponible"
            results["warnings"].append(
                "No se encontró fecha de earnings confirmada. "
                "Verifica manualmente en earningswhispers.com"
            )

        results["criteria"].append(earnings_check)

        # ─── CRITERIO 2: IV Rank > 50 ───
        iv_data = calculate_iv_rank(data["prices"])
        atm_iv = get_atm_iv_from_chain(data["options_chain"], info["price"])

        iv_check = {
            "name": "IV Rank",
            "description": f"IV Rank > {config.IV_RANK_MIN}%",
            "passed": False,
            "value": None,
            "detail": "",
        }

        if iv_data["iv_rank"] is not None:
            iv_rank = iv_data["iv_rank"]
            iv_check["value"] = f"{iv_rank}%"
            if iv_rank >= config.IV_RANK_MIN:
                iv_check["passed"] = True
                iv_check["detail"] = f"✅ IV Rank = {iv_rank}% (≥ {config.IV_RANK_MIN}%)"
            else:
                iv_check["detail"] = f"⚠️ IV Rank = {iv_rank}% (< {config.IV_RANK_MIN}%)"
                results["warnings"].append(
                    f"IV Rank de {symbol} ({iv_rank}%) está debajo del umbral. "
                    "El premium puede ser insuficiente para un IV Crush profitable."
                )
        else:
            iv_check["value"] = "N/A"
            iv_check["detail"] = "⚠️ No se pudo calcular IV Rank (datos insuficientes)"
            results["warnings"].append("IV Rank no calculable. Se necesitan >60 días de datos históricos.")

        results["criteria"].append(iv_check)

        # ─── CRITERIO 3: Volumen de opciones > 10,000 ───
        vol_check = {
            "name": "Options Volume",
            "description": f"Volumen > {config.OPTIONS_VOLUME_MIN:,} contratos/día",
            "passed": False,
            "value": None,
            "detail": "",
        }

        opt_vol = data["options_volume"]
        vol_check["value"] = f"{opt_vol:,}"
        if opt_vol >= config.OPTIONS_VOLUME_MIN:
            vol_check["passed"] = True
            vol_check["detail"] = f"✅ Volumen = {opt_vol:,} contratos (≥ {config.OPTIONS_VOLUME_MIN:,})"
        else:
            vol_check["detail"] = f"⚠️ Volumen = {opt_vol:,} contratos (< {config.OPTIONS_VOLUME_MIN:,})"
            results["warnings"].append(
                f"Volumen de opciones bajo ({opt_vol:,}). "
                "Spreads podrían tener bid/ask amplio y difícil ejecución."
            )

        results["criteria"].append(vol_check)

        # ─── CRITERIO 4: Market Cap > $2B, excluir Biotech ───
        cap_check = {
            "name": "Market Cap & Sector",
            "description": f"Market Cap > ${config.MARKET_CAP_MIN/1e9:.0f}B, sin Biotech",
            "passed": False,
            "value": None,
            "detail": "",
        }

        market_cap = info["market_cap"]
        sector = info.get("sector", "")
        industry = info.get("industry", "")

        cap_str = f"${market_cap/1e9:.1f}B" if market_cap >= 1e9 else f"${market_cap/1e6:.0f}M"
        cap_check["value"] = f"{cap_str} | {industry}"

        is_excluded = any(
            exc.lower() in industry.lower() or exc.lower() in sector.lower()
            for exc in config.EXCLUDED_SECTORS
        )

        if market_cap >= config.MARKET_CAP_MIN and not is_excluded:
            cap_check["passed"] = True
            cap_check["detail"] = f"✅ Market Cap = {cap_str} | Sector: {industry}"
        elif is_excluded:
            cap_check["detail"] = f"❌ Sector excluido: {industry}"
            results["warnings"].append(
                f"{symbol} pertenece a {industry} — sector excluido por alta volatilidad "
                "binaria en earnings (riesgo de gap extremo)."
            )
        else:
            cap_check["detail"] = f"⚠️ Market Cap = {cap_str} (< ${config.MARKET_CAP_MIN/1e9:.0f}B)"
            results["warnings"].append(
                f"Market Cap de {symbol} ({cap_str}) es bajo. "
                "Micro-caps tienen mayor riesgo de gaps extremos post-earnings."
            )

        results["criteria"].append(cap_check)

        # ─── RESULTADO GLOBAL ───
        passed_count = sum(1 for c in results["criteria"] if c["passed"])
        results["passed"] = passed_count == 4
        results["passed_count"] = passed_count
        results["total_criteria"] = 4

        # Datos adicionales para las siguientes fases
        results["data"] = {
            "info": info,
            "earnings": earnings,
            "iv_data": iv_data,
            "atm_iv": atm_iv,
            "options_volume": opt_vol,
            "expirations": data["expirations"],
            "prices": data["prices"],
            "options_chain": data["options_chain"],
        }

        status = "APROBADO ✅" if results["passed"] else f"ALERTA ⚠️ ({passed_count}/4)"
        logger.info(f"Screener {symbol}: {status}")

        return results
