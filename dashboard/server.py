"""
SPX 0DTE Bot — Live Dashboard Server
Flask + SocketIO for real-time monitoring and control.
"""

import logging
import threading
import time
from flask import Flask, render_template, jsonify
from flask_socketio import SocketIO

import config
from bot import bot
from iv_bot import iv_bot
from backtester import BacktestEngine
from tradingview.webhook import tv_blueprint

logger = logging.getLogger("Dashboard")

app = Flask(__name__,
    template_folder="../templates",
    static_folder="../static",
)
app.config["SECRET_KEY"] = config.SECRET_KEY
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

app.register_blueprint(tv_blueprint)


# ═══ ROUTES ═══

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/status")
def api_status():
    return jsonify(bot.get_dashboard_data())


@app.route("/api/start", methods=["POST"])
def api_start():
    bot.start()
    return jsonify({"success": True, "status": bot.status})


@app.route("/api/stop", methods=["POST"])
def api_stop():
    bot.stop()
    return jsonify({"success": True, "status": bot.status})


@app.route("/api/force-close", methods=["POST"])
def api_force_close():
    actions = bot.monitor.force_close_all()
    return jsonify({"success": True, "actions": len(actions)})


# ═══ IV CRUSH ENDPOINTS ═══

@app.route("/api/iv/status")
def api_iv_status():
    return jsonify(iv_bot.get_summary())


@app.route("/api/iv/start", methods=["POST"])
def api_iv_start():
    iv_bot.start()
    return jsonify({"success": True})


@app.route("/api/iv/stop", methods=["POST"])
def api_iv_stop():
    iv_bot.stop()
    return jsonify({"success": True})


# ═══ TRADINGVIEW SIGNAL ═══

@app.route("/api/tv/signal")
def api_tv_signal():
    from tradingview import signal_store
    signal = signal_store.get()
    return jsonify({"signal": signal} if signal else {"signal": None})


# ═══ BACKTEST ENDPOINTS ═══

@app.route("/api/backtest")
def api_backtest():
    bt = BacktestEngine()
    report = bt.generate_full_report()
    return jsonify(report)


# ═══ WEBSOCKET ═══

@socketio.on("connect")
def handle_connect():
    logger.info("Dashboard client connected")
    socketio.emit("status_update", bot.get_dashboard_data())


# Background emitter — push updates every 5 seconds
def _push_updates():
    while True:
        try:
            data = {
                "spx": bot.get_dashboard_data(),
                "iv": iv_bot.get_summary()
            }
            socketio.emit("status_update", data)
        except Exception as e:
            pass
        time.sleep(5)


def start_dashboard():
    """Start the dashboard server."""
    updater = threading.Thread(target=_push_updates, daemon=True)
    updater.start()

    logger.info(f"Dashboard: http://localhost:{config.DASHBOARD_PORT}")
    socketio.run(app, host=config.DASHBOARD_HOST, port=config.DASHBOARD_PORT, debug=False)


if __name__ == "__main__":
    start_dashboard()
