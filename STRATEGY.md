# Strategy: confirmed trend, rare trades

This bot trades ETH, SOL and RAY against BTC on 15-minute candles. It starts
with 1 BTC of paper money, pays 0.3% per filled trade, and is scored by
`final BTC × (1 − worst drawdown)`. Everything in the design follows from one
observation, verified on the practice window: **churn kills**. The kit's
momentum baseline makes 440 trades and scores 0.621, far below simply holding
(1.000); buying and holding a single asset scores only 1.03–1.08. So this bot
trades rarely, only on a confirmed multi-candle trend, and holds through
single-candle noise.

## What it watches

Per asset it keeps the log of each candle's close and a **smoothed price**:
the mean of the last 3 log closes. Averaging three candles is the despike
filter — a one-candle jump that immediately reverses barely moves the
smoothed price, so the bot never reacts to a lone spike. From the smoothed
series it reads two trends:

- **Long trend** — smoothed log-return over the last 24 candles (6 hours).
- **Short trend** — smoothed log-return over the last 8 candles (2 hours).

No volume exists in the feed (always "0"), so volume plays no part. High/low
are information only; only open (for fills) and close (for trends) matter.

## When it buys

Nothing happens before 25 candles of history (6+ hours of warm-up). Then,
per asset, at most two tranches of **20% of total holdings** each:

1. **First tranche** — long trend above +1.5% **and** short trend above +0.4%,
   **and** the move is broad (at least 2 of the 3 assets trending up
   short-term) **or** the asset's own long trend is above +3.0%.
2. **Second tranche** — one tranche already held and the trend is still
   confirmed (long above +1.2%, short above +0.2%).

No new buys in the last 18 steps: a position opened that late has almost no
time to pay for its fee. A buy is only sent when the bot's own ledger mirror
(see below) shows the BTC balance covers it, so it is never rejected for
insufficient funds.

## When it sells

A held position is sold in full (100%) only when a reversal is confirmed on
**both** horizons — long trend below −1.5% **and** short trend below −0.8% —
**or** the smoothed price has fallen more than 4% below its 24-candle peak.
One red candle never triggers an exit. After an exit the asset is barred from
re-entry for 8 candles, to avoid whipsawing back in on the same noise.

## How it knows what it holds

The bot mirrors the ledger in exact integers: BTC balance, quantities per
asset, latest closes, and pending orders. An order decided on a line fills at
the open of that asset's next candle, so a pending order is confirmed filled
when the asset's next line closes exactly 15 minutes later, and dropped as
rejected when the next line arrives later (missing candle) or its quantity
floors to zero. While an order for an asset is in flight, no second order for
that asset is sent. Total holdings are valued at the previous close at
decision time, exactly as the replay does.

## Determinism and limits

Pure Python 3 standard library, no randomness, no clock, no network, no
environment input. The same candles always produce the same decisions, so
the two graded runs are identical. It reads stdin line by line until EOF,
answers each line with exactly one JSON decision, and exits cleanly.

## Practice-window results (local replay, `sim.py`, faithful to the rules)

| Bot | Trades | Final BTC | Worst DD | Score |
|---|---|---|---|---|
| Hold (0 trades, prize-ineligible) | 0 | 1.000000 | 0.00% | 1.000000 |
| Momentum baseline (kit) | 440 | 0.787967 | 21.20% | 0.620892 |
| **This bot** | **8** | **1.062401** | **1.90%** | **1.042250** |

Two runs of the simulator give the identical score, and the design was chosen
for stability, not for the best single number: neighbouring parameter values
(thresholds moved ±20–30%, smoothing 3→4 candles, exit loosened or tightened)
score 1.03–1.04 on the practice window, and on a stress test that mirrors the
practice prices into a downtrend the bot scores 0.9787 — it exits and limits
the loss instead of riding the fall (the loose-exit variant that scored 1.049
on practice fell to 0.83 there, and was rejected). The final window
(11–14 Dec) is future data that cannot be overfit; this bot's edge, if the
trend regime resembles practice, comes from being invested through the
confirmed uptrend with only 8 trades, and its protection comes from the
two-horizon exit.

## What it does not do

It never bets, never uses leverage, never trades on a single candle, and never
reads anything outside its own repository and the stdin lines the replay sends.
