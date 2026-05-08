/**
 * SPX 0DTE Bot — Dashboard Frontend
 * Real-time WebSocket updates + bot controls.
 */

let socket = null;

// ═══ INIT ═══
document.addEventListener('DOMContentLoaded', () => {
    initSocket();
});

function initSocket() {
    socket = io();

    socket.on('connect', () => {
        updateConnectionBadge('online', 'Connected');
    });

    socket.on('disconnect', () => {
        updateConnectionBadge('offline', 'Disconnected');
    });

    socket.on('status_update', (data) => {
        if (data.spx) renderSPX(data.spx);
        if (data.iv) renderIVCrush(data.iv);
    });
}

// ═══ RENDER SPX ═══
function renderSPX(data) {
    // SPX Price
    const priceEl = document.getElementById('spx-price');
    if (data.spx_price > 0) {
        priceEl.textContent = '$' + data.spx_price.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
    }

    // ET Clock
    document.getElementById('et-clock').textContent = data.time || '--:--:--';

    // Mode badge
    const modeBadge = document.getElementById('mode-badge');
    if (modeBadge) {
        modeBadge.textContent = data.mode === 'paper' ? 'PAPER' : 'LIVE';
        modeBadge.className = `mode-badge ${data.mode === 'paper' ? 'paper' : 'live'}`;
    }

    // Bot status badge
    const statusMap = {
        'idle': { class: 'offline', text: 'Idle' },
        'starting': { class: 'scanning', text: 'Starting...' },
        'running': { class: 'online', text: 'Running' },
        'scanning': { class: 'scanning', text: 'Scanning...' },
        'executing': { class: 'scanning', text: 'Executing...' },
        'monitoring_only': { class: 'online', text: 'Monitoring' },
        'closing': { class: 'scanning', text: 'Closing All...' },
        'waiting_market': { class: 'offline', text: 'Market Closed' },
        'day_complete': { class: 'online', text: 'Day Complete' },
        'stopped': { class: 'offline', text: 'Stopped' },
        'stopping': { class: 'scanning', text: 'Stopping...' },
    };
    const s = statusMap[data.status] || { class: 'offline', text: data.status };
    updateConnectionBadge(s.class, s.text);

    // Buttons
    document.getElementById('start-btn').disabled = data.running;
    document.getElementById('stop-btn').disabled = !data.running;

    // Bot state text
    document.getElementById('bot-state').textContent = s.text;

    // Stats
    const bs = data.broker_stats || {};
    const risk = data.risk || {};

    const pnlEl = document.getElementById('daily-pnl');
    const pnl = bs.total_pnl || risk.daily_pnl || 0;
    pnlEl.textContent = `$${pnl.toFixed(2)}`;
    pnlEl.className = `stat-value ${pnl >= 0 ? 'positive' : 'negative'}`;

    document.getElementById('trade-count').textContent = bs.total_trades || risk.trade_count || 0;
    document.getElementById('win-rate').textContent = bs.win_rate != null ? `${bs.win_rate}%` : '—';
    document.getElementById('open-count').textContent = bs.open_positions || data.positions?.open_count || 0;

    const budgetUsed = risk.daily_risk_used || 0;
    const budgetMax = data.config?.daily_budget || 25000;
    document.getElementById('budget-used').textContent = `$${(budgetUsed/1000).toFixed(1)}K / $${(budgetMax/1000).toFixed(0)}K`;

    // Positions
    renderPositions(data.positions);

    // Trade log
    renderTradeLog(data.trade_log);

    // Risk panel
    renderRisk(risk, data.config);
}

// ═══ RENDER IV CRUSH ═══
function renderIVCrush(data) {
    const container = document.getElementById('iv-list');
    const countBadge = document.getElementById('iv-count');
    const startBtn = document.getElementById('iv-start-btn');
    
    if (startBtn) {
        startBtn.disabled = data.running;
        startBtn.textContent = data.running ? 'IV BOT RUNNING' : 'START IV SCANNER';
    }

    if (!data.opportunities || data.opportunities.length === 0) {
        container.innerHTML = '<div class="empty-state">No IV Crush opportunities yet...</div>';
        countBadge.textContent = '0';
        return;
    }

    countBadge.textContent = data.opportunities.length;
    let html = '';

    data.opportunities.forEach(opp => {
        const plan = opp.plan;
        html += `
            <div class="position-card iv-card">
                <div>
                    <div class="pos-type">${plan.context?.symbol} — ${plan.expiration}</div>
                    <div class="pos-strikes">${plan.short_put.strike}/${plan.long_put.strike}P</div>
                    <div class="pos-credit">Credit: $${plan.entry.credit_per_contract.toFixed(2)} | POP: ${plan.probability.pop}%</div>
                </div>
                <div>
                    <div class="pos-pnl positive">Score: ${plan.probability.score}</div>
                    <div class="pos-pct">R/R: ${plan.risk.risk_reward_ratio}</div>
                </div>
            </div>
        `;
    });

    container.innerHTML = html;
}

function renderPositions(positions) {
    const container = document.getElementById('positions-list');
    const countBadge = document.getElementById('positions-count');

    if (!positions || !positions.positions || positions.positions.length === 0) {
        container.innerHTML = '<div class="empty-state">No open positions</div>';
        countBadge.textContent = '0';
        return;
    }

    countBadge.textContent = positions.positions.length;
    let html = '';

    positions.positions.forEach(p => {
        const pnlClass = p.pnl >= 0 ? 'positive' : 'negative';
        html += `
            <div class="position-card">
                <div>
                    <div class="pos-type">${p.type}</div>
                    <div class="pos-strikes">${p.strikes}</div>
                    <div class="pos-credit">Credit: $${p.credit.toFixed(2)} → Current: $${p.current.toFixed(2)}</div>
                </div>
                <div>
                    <div class="pos-pnl ${pnlClass}">$${p.pnl.toFixed(2)}</div>
                    <div class="pos-pct">${p.pnl_pct.toFixed(0)}% captured</div>
                </div>
            </div>
        `;
    });

    container.innerHTML = html;
}

function renderTradeLog(log) {
    const container = document.getElementById('trade-log');
    const countBadge = document.getElementById('log-count');

    if (!log || log.length === 0) {
        container.innerHTML = '<div class="empty-state">Waiting for bot to start...</div>';
        countBadge.textContent = '0';
        return;
    }

    countBadge.textContent = log.length;
    let html = '';

    // Reverse to show newest first
    [...log].reverse().forEach(entry => {
        let typeClass = 'open';
        let typeText = entry.type || 'INFO';
        let pnlHtml = '';

        if (entry.type === 'TAKE_PROFIT') { typeClass = 'profit'; typeText = '🎯 TP'; }
        else if (entry.type === 'STOP_LOSS') { typeClass = 'loss'; typeText = '🛑 SL'; }
        else if (entry.type === 'FORCE_CLOSE') { typeClass = 'close'; typeText = '⏰ CLOSE'; }
        else if (entry.type === 'TRADE_OPENED') { typeClass = 'open'; typeText = '📝 OPEN'; }

        if (entry.pnl != null && entry.pnl !== 0) {
            const pnlClass = entry.pnl >= 0 ? 'positive' : 'negative';
            pnlHtml = `<span class="log-pnl ${pnlClass}">$${entry.pnl.toFixed(2)}</span>`;
        }

        const reason = entry.reason || '';
        const orderInfo = entry.order ? `${entry.order.spread_type || ''} $${entry.order.short_strike || ''}/$${entry.order.long_strike || ''}` : '';

        html += `
            <div class="log-entry">
                <span class="log-time">${entry.timestamp || ''}</span>
                <span class="log-type ${typeClass}">${typeText}</span>
                <span class="log-msg">${orderInfo} ${reason}</span>
                ${pnlHtml}
            </div>
        `;
    });

    container.innerHTML = html;
}

function renderRisk(risk, cfg) {
    if (!risk) return;

    document.getElementById('risk-max-trade').textContent = `$${(cfg?.max_risk_trade || 2000).toLocaleString()}`;
    document.getElementById('risk-budget').textContent = `$${(cfg?.daily_budget || 25000).toLocaleString()}`;
    document.getElementById('risk-tp').textContent = cfg?.take_profit || '75%';
    document.getElementById('risk-close').textContent = cfg?.force_close || '3:50 PM ET';
    document.getElementById('risk-losses').textContent = risk.consecutive_losses || 0;

    const circuitEl = document.getElementById('risk-circuit');
    if (risk.is_halted) {
        circuitEl.textContent = '🛑 HALTED';
        circuitEl.className = 'risk-value red';
    } else if (risk.is_paused) {
        circuitEl.textContent = '⏸️ PAUSED';
        circuitEl.className = 'risk-value amber';
    } else {
        circuitEl.textContent = '✅ OK';
        circuitEl.className = 'risk-value green';
    }
}

// ═══ CONTROLS ═══
async function startBot() {
    const btn = document.getElementById('start-btn');
    btn.disabled = true;
    try {
        await fetch('/api/start', { method: 'POST' });
    } catch (e) {
        alert('Error starting bot');
        btn.disabled = false;
    }
}

async function stopBot() {
    if (!confirm('Stop the bot? All positions will be force-closed.')) return;
    const btn = document.getElementById('stop-btn');
    btn.disabled = true;
    try {
        await fetch('/api/stop', { method: 'POST' });
    } catch (e) {
        alert('Error stopping bot');
    }
}

async function startIVBot() {
    try {
        await fetch('/api/iv/start', { method: 'POST' });
    } catch (e) {
        alert('Error starting IV bot');
    }
}

async function runBacktest(event) {
    const btn = event.target;
    const originalText = btn.textContent;
    btn.disabled = true;
    btn.textContent = 'RUNNING...';
    
    try {
        const response = await fetch('/api/backtest');
        const data = await response.json();
        renderBacktest(data);
    } catch (e) {
        alert('Error running backtest');
    } finally {
        btn.disabled = false;
        btn.textContent = originalText;
    }
}

function renderBacktest(data) {
    if (!data) return;

    // 7 Days
    const d7 = data['7d'];
    const pnl7 = document.getElementById('bt-7d-pnl');
    pnl7.textContent = `$${d7.total_pnl.toLocaleString()}`;
    pnl7.className = `stat-value ${d7.total_pnl >= 0 ? 'positive' : 'negative'}`;
    document.getElementById('bt-7d-win').textContent = `Win: ${d7.win_rate}% | PF: ${d7.profit_factor}`;

    // 30 Days
    const d30 = data['30d'];
    const pnl30 = document.getElementById('bt-30d-pnl');
    pnl30.textContent = `$${d30.total_pnl.toLocaleString()}`;
    pnl30.className = `stat-value ${d30.total_pnl >= 0 ? 'positive' : 'negative'}`;
    document.getElementById('bt-30d-win').textContent = `Win: ${d30.win_rate}% | PF: ${d30.profit_factor}`;

    // 6 Months
    const d6m = data['6m'];
    const pnl6m = document.getElementById('bt-6m-pnl');
    pnl6m.textContent = `$${d6m.total_pnl.toLocaleString()}`;
    pnl6m.className = `stat-value ${d6m.total_pnl >= 0 ? 'positive' : 'negative'}`;
    document.getElementById('bt-6m-win').textContent = `Win: ${d6m.win_rate}% | PF: ${d6m.profit_factor}`;
}

async function forceClose() {
    if (!confirm('⚠️ FORCE CLOSE ALL positions immediately?')) return;
    try {
        await fetch('/api/force-close', { method: 'POST' });
    } catch (e) {
        alert('Error force closing');
    }
}

// ═══ HELPERS ═══
function updateConnectionBadge(cls, text) {
    const el = document.getElementById('bot-status');
    if (el) {
        el.className = `status-badge ${cls}`;
        el.querySelector('.status-text').textContent = text;
    }
}
