# BTC Ledger bot — "confirmed-trend, rare-trade" (written from scratch).
#
# Idea: the practice window and the scoring rule both punish churn. Every
# trade costs 0.3% and every whipsaw adds drawdown, while score =
# final BTC x (1 - worst drawdown). So this bot trades rarely: it buys only
# when a multi-candle log-trend is confirmed (and, for a first entry, when
# the move is broad across assets or large on its own), holds through
# single-candle noise, and sells only when a reversal is confirmed on two
# horizons or the price has fallen clearly off its recent peak.
#
# The final window is future data, so nothing here is fitted to a single
# price path: thresholds are round numbers, the same for all three assets,
# and the bot is judged on stability across parameter variants, not on the
# best practice score of one variant.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON line in per candle, exactly
# one JSON line out, read stdin until EOF, then exit. Stdlib only, fully
# deterministic (no randomness, no time, no network).
#
# The bot mirrors the ledger in integers so it knows its own balance,
# positions and pending orders: an order decided on a line fills at the
# open of that asset's next candle, so a pending order is confirmed filled
# when the asset's next line closes exactly one step (15 min) later, and
# is dropped as rejected when the next line arrives later than that.

import json
import math
import sys

STEP_MS = 15 * 60_000
HOLD = {"action": "hold"}
PBTC = 10**12
FEE_NUM, FEE_DEN = 9970, 10000
ASSETS = ("ETH", "SOL", "RAY")

# ---- strategy parameters (round numbers, same for every asset) ----
WARMUP = 25          # candles of history before any decision
LONG_N = 24          # long trend horizon, in candles (6 h)
SHORT_N = 8          # short trend horizon, in candles (2 h)
SMOOTH_N = 3         # candles averaged (log space) to despike one candle
BUY_LONG_1 = 0.015   # long log-trend needed for a first tranche
BUY_SHORT_1 = 0.004  # short log-trend needed for a first tranche
BUY_LONG_STRONG = 0.030  # solo long trend that needs no cross-confirmation
BUY_LONG_2 = 0.012   # long log-trend needed for a second tranche
BUY_SHORT_2 = 0.002  # short log-trend needed for a second tranche
EXIT_LONG = -0.015   # confirmed reversal: long trend below this ...
EXIT_SHORT = -0.008  # ... and short trend below this -> sell everything
STOP_DD = 0.04       # ... or 4% below the 24-candle smoothed peak -> sell
COOLDOWN = 8         # candles after an exit before re-entering an asset
MAX_BUY_STEP = 270   # no new buys in the last 18 steps (little time to pay off)
BUY_PCT = 20
SELL_PCT = 100


class AssetView:
    """Per-asset price history, trend state and ledger mirror."""

    def __init__(self):
        self.log_close = []      # log of each close, in arrival order
        self.smooth = []         # smoothed log price (mean of last SMOOTH_N)
        self.pos = 0             # quantity held, in 1e-12 units
        self.pending = None      # (side, t_decided, spend_or_qty)
        self.tranches = 0        # filled buys currently held (0, 1 or 2)
        self.cool_until = -1     # step index until which re-entry is barred
        self.n = 0               # candles seen for this asset

    def trend(self, back):
        """Smoothed log-return over the last `back` candles, or None."""
        if len(self.smooth) <= back:
            return None
        return self.smooth[-1] - self.smooth[-1 - back]

    def peak_dd(self):
        """Fall of the smoothed price from its LONG_N-candle peak, or None."""
        if len(self.smooth) < LONG_N + 1:
            return None
        peak = max(self.smooth[-LONG_N - 1:])
        return peak - self.smooth[-1]


class Bot:
    def __init__(self):
        self.balance = PBTC               # pBTC
        self.views = {a: AssetView() for a in ASSETS}
        self.latest_close = {a: None for a in ASSETS}
        self.step = 0                     # steps seen (per-asset candle count)

    def holdings(self):
        e = self.balance
        for a in ASSETS:
            v = self.views[a]
            if v.pos and self.latest_close[a] is not None:
                e += (v.pos * self.latest_close[a]) // PBTC
        return e

    def pending_buy_spend(self):
        return sum(v.pending[2] for v in self.views.values()
                   if v.pending is not None and v.pending[0] == "buy")

    def apply_pending(self, asset, t, open_):
        """Fill (or drop) this asset's pending order at this candle's open,
        mirroring the replay: it filled iff this is the very next step."""
        v = self.views[asset]
        if v.pending is None:
            return
        side, t_dec, amount = v.pending
        v.pending = None
        if t != t_dec + STEP_MS:
            return  # no candle at the next step: rejected, nothing changed
        if side == "buy":
            qty = ((amount * FEE_NUM // FEE_DEN) * PBTC) // open_
            if qty == 0:
                return  # zero-quantity fill: rejected, no BTC taken
            self.balance -= amount
            v.pos += qty
            v.tranches += 1
        else:
            gross = (amount * open_) // PBTC
            self.balance += gross * FEE_NUM // FEE_DEN
            v.pos -= amount
            v.tranches = 0

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t, open_, close = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
        if asset not in self.views or type(t) is not int:
            return HOLD
        if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
                and isinstance(close, str) and close.isascii() and close.isdigit()):
            return HOLD
        if len(open_) > 20 or len(close) > 20:
            return HOLD
        o, k = int(open_), int(close)
        if o <= 0 or k <= 0:
            return HOLD
        v = self.views[asset]
        self.apply_pending(asset, t, o)
        v.n += 1
        self.step = max(self.step, v.n)
        # Record this candle, then decide on the trend that ends with it.
        v.log_close.append(math.log(k))
        window = v.log_close[-SMOOTH_N:]
        v.smooth.append(sum(window) / len(window))
        decision = self._decide(asset, v)
        # latest_close updates after the decision, as in the replay: the
        # holdings at decision time are valued at the previous close.
        self.latest_close[asset] = k
        return decision

    def _decide(self, asset, v):
        if v.pending is not None:
            return HOLD  # one order per asset in flight at a time
        if len(v.smooth) <= LONG_N:
            return HOLD
        trend_l = v.trend(LONG_N)
        trend_s = v.trend(SHORT_N)
        if trend_l is None or trend_s is None:
            return HOLD
        # Cross-asset confirmation: how many assets are trending up short-term.
        up = 0
        for a in ASSETS:
            ts = self.views[a].trend(SHORT_N)
            if ts is not None and ts > 0:
                up += 1
        if v.tranches > 0:
            # Exit: reversal confirmed on both horizons, or a clear fall
            # from the recent peak. Sell the whole position.
            dd = v.peak_dd()
            if (trend_l < EXIT_LONG and trend_s < EXIT_SHORT) or \
                    (dd is not None and dd > STOP_DD):
                e = self.holdings()
                want = e * SELL_PCT // 100
                qty = want * PBTC // self.latest_close[asset] \
                    if self.latest_close[asset] else 0
                if qty >= v.pos:
                    qty = v.pos
                if v.pos > 0 and qty > 0:
                    v.pending = ("sell", self._last_t, qty)
                    v.cool_until = self.step + COOLDOWN
                    return {"action": "sell", "pct": SELL_PCT}
                return HOLD
            # Otherwise, with one tranche held and the trend strengthening,
            # add the second tranche (same 20% size).
            if v.tranches == 1 and self.step <= MAX_BUY_STEP and \
                    trend_l > BUY_LONG_2 and trend_s > BUY_SHORT_2:
                return self._try_buy(asset, v)
            return HOLD
        # Entry: only on a confirmed trend, and not in the last steps.
        if self.step > MAX_BUY_STEP or self.step <= v.cool_until:
            return HOLD
        if v.tranches == 0:
            confirmed = trend_l > BUY_LONG_1 and trend_s > BUY_SHORT_1
            broad = up >= 2 or trend_l > BUY_LONG_STRONG
            if confirmed and broad:
                return self._try_buy(asset, v)
        return HOLD

    def _try_buy(self, asset, v):
        e = self.holdings()
        spend = e * BUY_PCT // 100
        if spend <= self.balance - self.pending_buy_spend():
            v.pending = ("buy", self._last_t, spend)
            return {"action": "buy", "pct": BUY_PCT}
        return HOLD


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        # The decision needs this line's close time for pending tracking.
        try:
            t = json.loads(line).get("t")
        except (ValueError, RecursionError):
            t = None
        bot._last_t = t if type(t) is int else -1
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
