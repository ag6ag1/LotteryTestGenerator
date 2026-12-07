"""Send the "Buy N grids?" message with Confirm / Cancel to the owner's Telegram chat.

Buys nothing. The running bot (start_bot.bat) buys only if the owner taps Confirm.
Usage: python ask_confirm.py
"""
import sys

import telegram_bot as B

if not B.TOKEN or len(B.ALLOWED) != 1:
    sys.exit(f"Need a token and exactly one allowed chat in bot/.env (found {len(B.ALLOWED)} chats).")
_, play = B.next_play()
if not play or play.get("purchased"):
    sys.exit("No unbought grids prepared for the next draw.")

sent = []
real_tg = B.tg


def tg(method, **params):
    r = real_tg(method, **params)
    sent.append(bool(r.get("ok")))
    return r


B.tg = tg
B.cmd_buy(next(iter(B.ALLOWED)), "")
if not sent or not all(sent):
    sys.exit("Telegram did not accept the message.")
print(f"Delivered: confirmation for draw {play['draw']}, {len(play['grids'])} grids, "
      f"{len(play['grids']) * B.PRICE:,} LBP. Nothing is bought until Confirm is tapped.")
