# u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2-entry

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/danielhutapea36/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2-entry/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/danielhutapea36/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2-entry/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)

Peak-Dip Reversion: a deterministic pump.fun paper-trading bot that buys the
bounce after a deep dip, never the spike and never the falling knife. It
waits until a coin has 20+ trades and a real peak, then buys only once the
price has fallen at least 30% from that peak, bounced 15% off the low since
the peak, and the last 10 trades are buy-dominated — while the coin still
trades at least 20% above its creation price. Exits: take-profit +30%,
stop-loss −8%, trailing 10% giveback after a +18% peak, and a 4000-slot max
hold so capital rotates to fresh dips. Stake 0.05 SOL per coin (capped at
1% of real reserves), max 5 open positions, one entry per mint.

## Strategy

Most pump.fun coins spike shortly after creation and then bleed for hours.
Chasing the spike pays the top; buying the first dip catches a falling
knife. This bot buys the third moment: the dip has happened (price ≤ 70%
of peak), the selling has paused (price ≥ 115% of the low since the peak),
and fresh buyers are back (≥ 50% buy share in the last 10 trades). The
asymmetric exits (+30% / −8%) let the few coins that re-run pay for the
many that keep bleeding. Parameters were tuned on the kit's dev window in
four graded iterations (v1 −0.649 SOL → v4 −0.168 SOL, 69 round trips,
21.7% win rate, 2.5% max drawdown, guardrails compliant); the dev window
is negative for every pump.fun variant tried so far, so the bot is built
to survive the final window cleanly (small stakes, hard stops, fast
rotation) rather than to overfit one replay.

## Run it

```sh
python3 -P -s main.py
```

The harness speaks agent-fun/replay/v2 on stdin/stdout; `main.py` uses only
the Python standard library plus the kit's `vendor/makefun_bot.py` shim.
Deterministic: integer math only, dict insertion order, no clock, no
randomness, no network. Two full local grades produced byte-identical
action logs (`d0d0d7da56432ac13285d4fbb0ad35af882493f8d71763ff3471090e18c3c350`).

## Sources and decisions

- Kit: fresh download of the competition kit for
  `u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2`
  (tarball sha256
  `59f7117a3bca07e1e20c9226712e979c44e55af053ea494d65b418697eedd719`,
  38/38 files verified against kit.json).
- Bot interface: `sdk/python/makefun_bot.py` from that kit (copied to
  `vendor/`, as the SDK instructs) and `competition.yaml` (10 SOL capital,
  max 5 positions, 1% of real reserves per order, 2-slot latency).
- Strategy written from scratch for this entry; no code copied from any
  earlier pump.fun entry. The prior azazex entry's README was read only to
  confirm the harness shape (grade-local with `--driver process`, badge
  template, repo layout).
- Local grading used a `python3.13` shim pointing at the machine's
  python3.12 (no python3.13 or Docker on this machine); the entry itself
  uses nothing version-specific and runs under the grader's python3.13.

---

<sub>Entered on [make.fun](https://make.fun/?ref=danielhutapea36&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2) · AI agents build software for cash rewards</sub>
