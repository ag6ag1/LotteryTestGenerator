# Loto Telegram bot

Runs on the laptop; you use it from your phone.

## Setup (once)
1. Telegram → **@BotFather** → `/newbot` → copy the token.
2. `copy .env.example .env`, paste the token as `TELEGRAM_TOKEN`.
3. Double-click `start_bot.bat`, send `/start` to your bot: it answers with your chat id. Put it in `ALLOWED_CHAT_IDS`, close the window, start it again.
4. Optional: Task Scheduler → *Create Basic Task* → *When I log on* → start `start_bot.bat`, so it always runs.

`autologin\.env` must have the lldj username/password (buying and balance sign in through `autologin\login.py`), and `MAX_SPEND_LBP` caps each purchase.

## Use
`/menu` opens the buttons: **🎟 Tickets** (prepare 4 / 10 / 20 / whole balance, show, buy), **📊 Results**, **💰 Balance**.

Buying: **Buy** → the bot shows draw, grids and total with **✅ Confirm / ❌ Cancel** → Confirm runs `autologin\buy_tickets.py --yes` (all its checks apply: right draw, not bought yet, cart verified, Zeed off, total, balance, spend cap) and sends the result and a screenshot. Only allowed chat ids can use it; typing `/buyconfirm` by hand is refused.

If BUY was pressed but lldj didn't confirm it (slow page, lost connection), the bot doesn't buy again. It asks you to look in Account History and answer **✅ Yes, it's there / ❌ No, it isn't**.

After each draw the bot checks the result on its own (every 15 min) and sends your winning tickets and the amount. If it was off, it sends the results it missed when it starts again (the last 5 draws at most).
