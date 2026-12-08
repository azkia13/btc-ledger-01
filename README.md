# BTC Ledger — confirmed-trend trading bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/azkia13/btc-ledger-01/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/azkia13/btc-ledger-01/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A trading bot for the make.fun **BTC Ledger** bounty
(`u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4`): it trades ETH,
SOL and RAY against BTC on 15-minute candles, starting from 1 BTC, with a 0.3%
fee per trade. Score = final BTC × (1 − worst drawdown).

## Idea

Churn kills: the kit's momentum baseline makes 440 trades and scores 0.621.
This bot trades rarely — only when a multi-candle log-trend is confirmed
(and broad across assets or large on its own), holds through single-candle
noise, and exits only on a reversal confirmed on two horizons or a 4% fall
from the recent peak. See [STRATEGY.md](STRATEGY.md) for the full rules.

## Practice-window result (local replay)

| | Trades | Final BTC | Worst drawdown | Score |
|---|---|---|---|---|
| Hold (prize-ineligible) | 0 | 1.000000 | 0.00% | 1.000000 |
| Momentum baseline | 440 | 0.787967 | 21.20% | 0.620892 |
| **This bot** | **8** | **1.062401** | **1.90%** | **1.042250** |

Two identical simulator runs confirm full determinism. A stress test on
time-mirrored (downtrend) practice prices scores 0.9787 — the exit limits the
loss instead of riding the fall.

## Run

```sh
python3 main.py   # reads JSON candle lines on stdin, one JSON decision per line on stdout
```

Python 3 standard library only, no network, no randomness. Reads stdin until
EOF, then exits cleanly.

## Files

- `main.py` — the bot (entrypoint)
- `STRATEGY.md` — how it decides
- `LICENSE` — MIT
- `.makefun/owner.json` — payout-wallet claim file
