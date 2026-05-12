"""
TradingView Webhook Receiver — Flask Blueprint
Receives POST alerts from TradingView and stores the latest signal.

Expected JSON payload from TradingView alert:
{
    "secret":      "{{strategy.order.alert_message}}",   // or a fixed secret
    "action":      "buy_put_spread" | "buy_call_spread" | "neutral" | "close_all",
    "trend":       "bullish" | "bearish" | "neutral",
    "above_ema50": true | false,
    "price":       {{close}},
    "rsi":         {{plot_0}},       // RSI value
    "macd":        {{plot_1}},       // MACD line value
    "macd_signal": {{plot_2}},       // MACD signal line value
    "vix":         {{plot_3}},       // VIX value (if available)
    "support":     {{plot_4}},       // Key support level
    "resistance":  {{plot_5}}        // Key resistance level
}
"""

import logging
import hmac
import hashlib
from flask import Blueprint, request, jsonify

import config
from tradingview import signal_store

logger = logging.getLogger("TVWebhook")

tv_blueprint = Blueprint("tradingview", __name__, url_prefix="/webhook")

REQUIRED_FIELDS = {"action", "trend", "above_ema50", "price"}
VALID_ACTIONS = {"buy_put_spread", "buy_call_spread", "neutral", "close_all"}


def _verify_secret(payload: dict) -> bool:
    """Validate the webhook secret token sent by TradingView."""
    if not config.TV_WEBHOOK_SECRET:
        return True  # secret not configured — accept all (dev mode)
    received = str(payload.get("secret", ""))
    return hmac.compare_digest(received, config.TV_WEBHOOK_SECRET)


@tv_blueprint.route("/tradingview", methods=["POST"])
def receive_alert():
    """Receive and store a TradingView alert."""
    if not request.is_json:
        logger.warning("[TradingView] Rejected: not JSON")
        return jsonify({"error": "Content-Type must be application/json"}), 415

    payload = request.get_json(silent=True)
    if not payload:
        logger.warning("[TradingView] Rejected: empty or invalid JSON")
        return jsonify({"error": "Invalid JSON"}), 400

    if not _verify_secret(payload):
        logger.warning("[TradingView] Rejected: invalid secret")
        return jsonify({"error": "Unauthorized"}), 401

    missing = REQUIRED_FIELDS - set(payload.keys())
    if missing:
        logger.warning(f"[TradingView] Rejected: missing fields {missing}")
        return jsonify({"error": f"Missing fields: {missing}"}), 422

    action = payload.get("action", "")
    if action not in VALID_ACTIONS:
        logger.warning(f"[TradingView] Unknown action '{action}'")
        return jsonify({"error": f"Unknown action '{action}'"}), 422

    # Normalize types
    try:
        payload["price"] = float(payload["price"])
        payload["above_ema50"] = str(payload["above_ema50"]).lower() in ("true", "1", "yes")
        for key in ("rsi", "macd", "macd_signal", "vix", "support", "resistance"):
            if key in payload:
                payload[key] = float(payload[key])
    except (ValueError, TypeError) as e:
        logger.warning(f"[TradingView] Type conversion error: {e}")
        return jsonify({"error": f"Invalid field type: {e}"}), 422

    signal_store.update(payload)
    logger.info(f"[TradingView] Alert accepted: {action} | price={payload['price']}")
    return jsonify({"status": "ok", "action": action}), 200


@tv_blueprint.route("/tradingview/latest", methods=["GET"])
def latest_signal():
    """Return the most recently received TradingView signal (for the dashboard)."""
    signal = signal_store.get()
    if signal is None:
        return jsonify({"status": "no_signal"}), 200
    return jsonify({"status": "ok", "signal": signal}), 200
