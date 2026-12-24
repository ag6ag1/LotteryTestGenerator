"""Send the "Buy N grids?" message with Confirm / Cancel to the owner's Telegram chat.

Buys nothing. The running bot (start_bot.bat) buys only if the owner taps Confirm.
Usage: python ask_confirm.py 618     (last digits of the chat id, must match exactly one allowed chat)
"""
import sys

import telegram_bot as B

if len(sys.argv) != 2 or not sys.argv[1].isdigit():
    sys.exit("Give the last digits of the chat id, e.g. python ask_confirm.py 618")
chats = [c for c in B.ALLOWED if str(c).endswith(sys.argv[1])]
if not B.TOKEN or len(chats) != 1:
    sys.exit(f"Need a token and exactly one matching allowed chat in bot/.env (found {len(chats)}).")
_, play = B.next_play()
if not play or play.get("purchased") or play.get("buy_pressed"):
    sys.exit("No unbought grids prepared for the next draw (or BUY was pressed for them and never confirmed).")

sent = []
real_tg = B.tg


def tg(method, **params):
    r = real_tg(method, **params)
    sent.append(bool(r.get("ok")))
    return r


B.tg = tg
B.cmd_buy(chats[0], "")
if not sent or not all(sent):
    sys.exit("Telegram did not accept the message.")
print(f"Delivered: confirmation for draw {play['draw']}, {len(play['grids'])} grids, "
      f"{len(play['grids']) * B.PRICE:,} LBP. Nothing is bought until Confirm is tapped.")
