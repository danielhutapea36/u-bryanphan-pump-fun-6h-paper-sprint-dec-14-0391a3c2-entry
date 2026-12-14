"""Peak-Dip Reversion: a deterministic pump.fun paper-trading bot.

Idea (written fresh for this entry): most pump.fun coins spike hard shortly
after creation and then bleed. Instead of chasing the spike, this bot waits
until a coin has a real trading history, then buys the first meaningful dip
off its own peak — but only while the coin is still above its launch price
and still has buy-side interest, so it is a dip in a live coin, not a corpse.

Entry (once per mint, whole position, max 5 open):
  - at least 25 trades and 500+ slots old, so a peak exists to dip from;
  - current price at most 70% of the mint's peak price (a >=30% dip);
  - ...but bounced at least 15% off the lowest price seen since that peak
    (selling has paused; we buy the bounce, not the falling knife);
  - current price still >= 120% of its creation price (a live coin);
  - the last 10 trades are buy-dominated (>= 55% buy SOL): fresh demand;
  - real SOL reserves >= 0.10 SOL (liquidity floor);
  - stake 0.05 SOL, capped by the harness 1%-of-real-reserve size cap,
    and skipped when the cap is below 0.01 SOL (the round-trip minimum).

Exit (whole position):
  - take-profit +30% vs entry price (winners must pay for the losers);
  - stop-loss -8% vs entry price (losers are cut faster than winners run);
  - trailing: once the position peaks +18%, sell if it gives back 10%;
  - max hold 4000 slots, so capital rotates to fresh dips.

Determinism: pure function of the replay (integer math only, dict insertion
order, no clock, no randomness, no network, no floats). All prices are
scaled integers (virtual quote / virtual token * 10**12).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SCALE = 10 ** 12
LAMPORTS_PER_SOL = makefun_bot.LAMPORTS_PER_SOL

# --- strategy parameters (all in lamports / scaled ints / slots) ---
MIN_TRADES = 20
MIN_AGE_SLOTS = 500
MAX_AGE_SLOTS = 90000
DIP_NUM = 70            # buy when price <= 70% of peak
BOUNCE_NUM = 115        # ... and >= 115% of the low since that peak
ALIVE_NUM = 120         # ... and price >= 120% of creation price
RECENT_TRADES = 10      # buy-share window: the last 10 trades
MIN_RECENT_BUY_PCT = 50  # buys >= 50% of SOL volume in that window
MIN_REAL_SOL = LAMPORTS_PER_SOL // 10       # 0.10 SOL real reserves
STAKE_LAMPORTS = LAMPORTS_PER_SOL // 20     # 0.05 SOL
MIN_BUY_LAMPORTS = LAMPORTS_PER_SOL // 100  # 0.01 SOL round-trip floor
MAX_HOLD_SLOTS = 4000
TP_NUM = 130            # take-profit +30%
SL_NUM = 92             # stop-loss -8%
TRAIL_ARM_NUM = 118     # trailing arms at +18% peak
TRAIL_GIVEBACK_NUM = 90  # ... sells at 10% below that peak
SLIPPAGE_BPS = 1000     # 10% slippage tolerance, both sides


def scaled_price(vq, vt):
    """Price as a scaled int: lamports per token * SCALE. 0 when undefined."""
    if vt <= 0:
        return 0
    return vq * SCALE // vt


class MintStats:
    """Per-mint replay history, kept in first-seen (insertion) order."""

    __slots__ = ("created_slot", "create_price", "peak_price", "low_since_peak",
                 "trades", "recent", "decided", "complete")

    def __init__(self, created_slot, create_price):
        self.created_slot = created_slot
        self.create_price = create_price
        self.peak_price = create_price
        self.low_since_peak = create_price
        self.trades = 0
        # Last RECENT_TRADES trades as (is_buy, sol_amount) pairs, in order.
        self.recent = []
        self.decided = False
        self.complete = False

    def note_trade(self, price, is_buy, sol_amount):
        if price > self.peak_price:
            self.peak_price = price
            self.low_since_peak = price
        elif price < self.low_since_peak:
            self.low_since_peak = price
        if self.create_price == 0:
            self.create_price = price
            self.peak_price = price
            self.low_since_peak = price
        self.trades += 1
        self.recent.append((is_buy, sol_amount))
        if len(self.recent) > RECENT_TRADES:
            del self.recent[0]

    def recent_buy_share_pct(self):
        """Buy share (0..100) of SOL volume over the last RECENT_TRADES trades."""
        buy = 0
        total = 0
        for is_buy, amount in self.recent:
            total += amount
            if is_buy:
                buy += amount
        if total <= 0:
            return 0
        return buy * 100 // total


class Position:
    """A held position with its entry reference and trailing peak."""

    __slots__ = ("entry_price", "peak_price", "buy_slot")

    def __init__(self, entry_price, buy_slot):
        self.entry_price = entry_price
        self.peak_price = entry_price
        self.buy_slot = buy_slot


stats = {}       # mint -> MintStats, insertion order (deterministic)
positions = {}   # mint -> Position, insertion order (deterministic)


def on_batch(state, batch):
    slot = batch["slot"]

    # 1. Fold this batch's raw events into per-mint stats (in event order).
    for e in batch["events"]:
        mint = e["mint"]
        kind = e["event"]
        if kind == "CreateEvent":
            price = scaled_price(int(e["virtual_quote_reserves"]),
                                 int(e["virtual_token_reserves"]))
            stats[mint] = MintStats(e["slot"], price)
        elif kind == "TradeEvent":
            st = stats.get(mint)
            if st is None:
                st = MintStats(None, 0)
                stats[mint] = st
            price = scaled_price(int(e["virtual_quote_reserves"]),
                                 int(e["virtual_token_reserves"]))
            st.note_trade(price, e["is_buy"], int(e["sol_amount"]))
        else:  # CompleteEvent
            st = stats.get(mint)
            if st is not None:
                st.complete = True

    orders = []
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()

    # 2. Exits: register new fills, then check every held position.
    for mint in list(positions.keys()):
        if mint not in state.positions:
            del positions[mint]
    for mint, holding in state.positions.items():
        if mint not in positions:
            entry = scaled_price(holding.cost_lamports, holding.token_amount)
            positions[mint] = Position(entry, slot)
    pending_sells = {p.order["mint"] for p in state.pending.values()
                     if p.order["side"] == "sell"}
    for mint, pos in list(positions.items()):
        if mint in pending_sells:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        price = scaled_price(curve.virtual_quote_reserves,
                             curve.virtual_token_reserves)
        if price <= 0 or pos.entry_price <= 0:
            continue
        if price > pos.peak_price:
            pos.peak_price = price
        # integer comparisons: price/entry vs thresholds, no floats.
        take_profit = price * 100 >= pos.entry_price * TP_NUM
        stop_loss = price * 100 <= pos.entry_price * SL_NUM
        trailing = (pos.peak_price * 100 >= pos.entry_price * TRAIL_ARM_NUM
                    and price * 100 <= pos.peak_price * TRAIL_GIVEBACK_NUM)
        too_old = slot - pos.buy_slot >= MAX_HOLD_SLOTS
        if take_profit or stop_loss or trailing or too_old:
            holding = state.positions[mint]
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": holding.token_amount,
                           "max_slippage_bps": SLIPPAGE_BPS})

    # 3. Entries: first dip that meets every filter, in first-seen order.
    if len(orders) < caps["max_orders_per_batch"]:
        free = state.free_cash_lamports()
        slots_open = caps["max_open_positions"] - state.committed_position_count()
        pending_buys = {p.order["mint"] for p in state.pending.values()
                        if p.order["side"] == "buy"}
        for mint, st in stats.items():
            if len(orders) >= caps["max_orders_per_batch"] or slots_open <= 0:
                break
            if st.decided or st.complete or mint in state.positions:
                continue
            if mint in pending_buys:
                continue
            if st.trades < MIN_TRADES:
                continue
            if st.created_slot is None:
                continue
            age = slot - st.created_slot
            if age < MIN_AGE_SLOTS or age > MAX_AGE_SLOTS:
                continue
            curve = state.curves.get(mint)
            if curve is None or curve.complete:
                continue
            price = scaled_price(curve.virtual_quote_reserves,
                                 curve.virtual_token_reserves)
            if price <= 0 or st.create_price <= 0 or st.peak_price <= 0:
                continue
            if price * 100 > st.peak_price * DIP_NUM:
                continue  # not dipped enough from its peak
            if price * 100 < st.low_since_peak * BOUNCE_NUM:
                continue  # no bounce off the dip low yet: still falling
            if price * 100 < st.create_price * ALIVE_NUM:
                continue  # below launch: dead, not a dip
            if st.recent_buy_share_pct() < MIN_RECENT_BUY_PCT:
                continue  # recent flow is sell-dominated
            if curve.real_quote_reserves < MIN_REAL_SOL:
                continue
            cap = state.max_buy_lamports(mint)
            if cap < MIN_BUY_LAMPORTS:
                continue
            amount = min(STAKE_LAMPORTS, cap)
            if free < amount + tx:
                continue
            orders.append({"side": "buy", "mint": mint,
                           "quote_lamports": amount,
                           "max_slippage_bps": SLIPPAGE_BPS})
            st.decided = True
            free -= amount + tx
            slots_open -= 1

    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
