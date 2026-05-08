"""
IV Crush Options Bot — Data Fetcher
Wrapper sobre yfinance para obtener todos los datos necesarios del mercado.
"""

import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import logging

logger = logging.getLogger("DataFetcher")


class DataFetcher:
    """Obtiene datos de mercado via yfinance con caché en memoria."""

    def __init__(self):
        self._cache = {}
        self._cache_ttl = 300  # 5 minutos

    def _get_ticker(self, symbol):
        """Obtiene objeto Ticker con caché."""
        now = datetime.now().timestamp()
        if symbol in self._cache:
            cached, ts = self._cache[symbol]
            if now - ts < self._cache_ttl:
                return cached
        ticker = yf.Ticker(symbol)
        self._cache[symbol] = (ticker, now)
        return ticker

    def get_stock_info(self, symbol):
        """Retorna info básica: precio, market cap, sector, nombre."""
        try:
            ticker = self._get_ticker(symbol)
            info = ticker.info
            return {
                "symbol": symbol.upper(),
                "name": info.get("shortName", info.get("longName", symbol)),
                "price": info.get("currentPrice", info.get("regularMarketPrice", 0)),
                "market_cap": info.get("marketCap", 0),
                "sector": info.get("sector", "Unknown"),
                "industry": info.get("industry", "Unknown"),
                "currency": info.get("currency", "USD"),
            }
        except Exception as e:
            logger.error(f"Error obteniendo info de {symbol}: {e}")
            return None

    def get_earnings_date(self, symbol):
        """Retorna la próxima fecha de earnings y los días restantes."""
        try:
            ticker = self._get_ticker(symbol)

            # Intentar con calendar primero
            cal = ticker.calendar
            earnings_date = None

            if cal is not None:
                if isinstance(cal, pd.DataFrame):
                    if "Earnings Date" in cal.index:
                        val = cal.loc["Earnings Date"].iloc[0]
                        if isinstance(val, (datetime, pd.Timestamp)):
                            earnings_date = val
                elif isinstance(cal, dict):
                    ed = cal.get("Earnings Date")
                    if ed:
                        if isinstance(ed, list) and len(ed) > 0:
                            earnings_date = ed[0]
                        elif isinstance(ed, (datetime, pd.Timestamp)):
                            earnings_date = ed

            # Fallback: get_earnings_dates
            if earnings_date is None:
                try:
                    dates = ticker.get_earnings_dates(limit=4)
                    if dates is not None and not dates.empty:
                        future_dates = dates[dates.index >= pd.Timestamp.now(tz="US/Eastern")]
                        if not future_dates.empty:
                            earnings_date = future_dates.index[-1]
                except Exception:
                    pass

            if earnings_date is None:
                return {"date": None, "days_until": None, "confirmed": False}

            if isinstance(earnings_date, pd.Timestamp):
                if earnings_date.tzinfo is not None:
                    earnings_date = earnings_date.tz_localize(None)
                earnings_date = earnings_date.to_pydatetime()

            now = datetime.now()
            days_until = (earnings_date.date() - now.date()).days

            return {
                "date": earnings_date.strftime("%Y-%m-%d"),
                "days_until": days_until,
                "confirmed": True,
            }
        except Exception as e:
            logger.error(f"Error obteniendo earnings de {symbol}: {e}")
            return {"date": None, "days_until": None, "confirmed": False}

    def get_historical_prices(self, symbol, days=180):
        """Retorna DataFrame con precios históricos OHLCV."""
        try:
            ticker = self._get_ticker(symbol)
            end = datetime.now()
            start = end - timedelta(days=days)
            df = ticker.history(start=start.strftime("%Y-%m-%d"), end=end.strftime("%Y-%m-%d"))
            if df is None or df.empty:
                return None
            return df
        except Exception as e:
            logger.error(f"Error obteniendo histórico de {symbol}: {e}")
            return None

    def get_options_chain(self, symbol, expiration=None):
        """Retorna cadena de opciones (puts y calls) para una expiración dada."""
        try:
            ticker = self._get_ticker(symbol)
            expirations = ticker.options

            if not expirations:
                return None, []

            if expiration and expiration in expirations:
                target_exp = expiration
            else:
                # Buscar la expiración más cercana después de earnings
                target_exp = expirations[0]

            chain = ticker.option_chain(target_exp)
            return {
                "expiration": target_exp,
                "calls": chain.calls,
                "puts": chain.puts,
            }, list(expirations)
        except Exception as e:
            logger.error(f"Error obteniendo cadena de opciones de {symbol}: {e}")
            return None, []

    def get_options_volume(self, symbol):
        """Calcula volumen promedio de opciones sumando todas las expiraciones cercanas."""
        try:
            ticker = self._get_ticker(symbol)
            expirations = ticker.options

            if not expirations:
                return 0

            total_volume = 0
            exp_count = 0

            # Revisar las primeras 3 expiraciones para estimar volumen diario
            for exp in expirations[:3]:
                try:
                    chain = ticker.option_chain(exp)
                    calls_vol = chain.calls["volume"].sum() if "volume" in chain.calls.columns else 0
                    puts_vol = chain.puts["volume"].sum() if "volume" in chain.puts.columns else 0
                    total_volume += calls_vol + puts_vol
                    exp_count += 1
                except Exception:
                    continue

            # Promedio por expiración como proxy de volumen diario
            avg_volume = total_volume / max(exp_count, 1)
            return int(avg_volume)
        except Exception as e:
            logger.error(f"Error calculando volumen de opciones de {symbol}: {e}")
            return 0

    def get_all_data(self, symbol):
        """Obtiene todos los datos necesarios para el análisis en una sola llamada."""
        logger.info(f"Obteniendo datos completos para {symbol}...")

        info = self.get_stock_info(symbol)
        earnings = self.get_earnings_date(symbol)
        prices = self.get_historical_prices(symbol, days=400)  # Extra para IV calc
        options_volume = self.get_options_volume(symbol)
        chain, expirations = self.get_options_chain(symbol)

        return {
            "info": info,
            "earnings": earnings,
            "prices": prices,
            "options_volume": options_volume,
            "options_chain": chain,
            "expirations": expirations,
        }
