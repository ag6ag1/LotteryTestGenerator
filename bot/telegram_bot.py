"""Loto Telegram bot: prepare grids, buy them, check balance and results from your phone.

Runs on the laptop (start_bot.bat). Settings in bot/.env:
  TELEGRAM_TOKEN=123456:ABC...        from @BotFather
  ALLOWED_CHAT_IDS=111111111          your chat id (send /start once; the bot tells you yours)

Buying always goes: /buy -> summary with Confirm / Cancel -> Confirm runs autologin/buy_tickets.py --yes.
After every draw the bot checks the result by itself and sends it.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import tg_menu as M

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
PLAYS = PROJECT / "plays"
AUTOLOGIN = PROJECT / "autologin"
PRICE = 100_000

sys.path.insert(0, str(PROJECT))
import fetch_draws  # noqa: E402


# ---------------- settings / telegram ----------------
def read_env(path: Path) -> dict[str, str]:
    cfg = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip("'\"")
    return cfg


CFG = read_env(HERE / ".env")
TOKEN = CFG.get("TELEGRAM_TOKEN", "")
ALLOWED = {int(x) for x in CFG.get("ALLOWED_CHAT_IDS", "").replace(" ", "").split(",") if x.lstrip("-").isdigit()}
API = f"https://api.telegram.org/bot{TOKEN}/"
STATE = HERE / "state.json"
STATE_LOCK = threading.Lock()
JOB = threading.Lock()  # one script at a time (prepare / buy / balance)


_down_since = None  # when Telegram stopped answering (one log line per outage, not one per retry)


def stamp() -> str:
    return time.strftime("%Y-%m-%d %H:%M")


def tg(method: str, **params):
    global _down_since
    data = urllib.parse.urlencode({k: json.dumps(v) if isinstance(v, (dict, list)) else v
                                   for k, v in params.items()}).encode()
    try:
        with urllib.request.urlopen(API + method, data=data, timeout=70) as r:
            out = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:  # Telegram answered with an error: always worth a line
        print(f"{stamp()} telegram {method} failed: HTTP {e.code} {e.reason}")
        return {}
    except Exception as e:  # no connection: log once, the main loop keeps retrying
        if _down_since is None:
            _down_since = time.time()
            print(f"{stamp()} can't reach Telegram ({e}) - retrying quietly until it's back")
        return {}
    if _down_since is not None:
        print(f"{stamp()} Telegram reachable again after {(time.time() - _down_since) / 60:.0f} min")
        _down_since = None
    return out


def send(chat, text, markup=None) -> bool:
    """True when Telegram took the whole message."""
    ok = True
    for k in range(0, max(len(text), 1), 3900):
        ok = bool(tg("sendMessage", chat_id=chat, text=text[k:k + 3900],
                     **({"reply_markup": markup} if markup and k + 3900 >= len(text) else {}))) and ok
    return ok


# ---------------- helpers ----------------
def run(args: list[str], cwd: Path, timeout=900) -> tuple[int, str]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    try:
        p = subprocess.run([sys.executable, *args], cwd=cwd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, env=env)
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 1, "Timed out."


def last_draw() -> int:
    return json.loads((PROJECT / "data" / "draws.json").read_text())[-1]["draw"]


def next_play() -> tuple[Path, dict | None]:
    n = last_draw() + 1
    f = PLAYS / f"draw_{n}.json"
    return f, (json.loads(f.read_text()) if f.exists() else None)


def fmt_grids(grids, methods=None) -> str:
    """One ticket per line; with the method that picked it when the play file has them."""
    names = methods if methods and len(methods) == len(grids) else [""] * len(grids)
    return "\n".join(f"{i:>2}. " + " ".join(f"{x:>2}" for x in g) + (f"  {m}" if m else "")
                     for i, (g, m) in enumerate(zip(grids, names), 1))


def grids_id(play) -> str:
    """Short fingerprint of the exact grids, so an old Confirm button can't buy different ones."""
    return hashlib.sha256(json.dumps(play["grids"]).encode()).hexdigest()[:12]


def load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def update_state(**changes):
    with STATE_LOCK:  # the main loop and the watcher both write this file
        STATE.write_text(json.dumps({**load_state(), **changes}))


# ---------------- commands ----------------
def cmd_help(chat, _):
    send(chat, "Commands:\n/menu – buttons\n/prepare N – make N grids for the next draw (/prepare all = whole balance)\n"
               "/grids – show prepared grids\n/buy – buy them (asks Confirm first)\n/balance – lldj balance\n"
               "/results – last draw vs your grids\n/ledger – all plays, spent and won")


def cmd_menu(chat, _):
    title, markup = M.keyboard()
    send(chat, title, markup)


def cmd_balance(chat, _):
    with JOB:
        code, out = run(["balance.py"], AUTOLOGIN, timeout=180)
    send(chat, out.splitlines()[-1] if out else "No answer from balance.py")


def cmd_prepare(chat, arg):
    with JOB:
        run(["fetch_draws.py"], PROJECT)
        f, play = next_play()
        if play and play.get("purchased"):
            return send(chat, f"Draw {play['draw']} is already bought ({len(play['grids'])} grids). Nothing changed.")
        if play and play.get("buy_pressed"):
            return ask_if_bought(chat, play)
        if arg.strip().lower() == "all":
            code, out = run(["balance.py"], AUTOLOGIN, timeout=180)
            if code:
                return send(chat, "Couldn't read the balance: " + (out.splitlines()[-1] if out else "?"))
            n = json.loads((PROJECT / "data" / "balance.json").read_text())["balance_lbp"] // PRICE
        else:
            try:
                n = int(arg.strip())
            except ValueError:
                return send(chat, "Use /prepare 4 (a number) or /prepare all")
        if not 1 <= n <= 300:
            return send(chat, f"{n} grids? Choose between 1 and 300.")
        # the methods' own tickets (none random), best replay first, spread out so that as many
        # draws as possible give at least one prize (all_methods.py picks how much they may share)
        code, out = run(["all_methods.py", str(n // 22 + 2), "--set", "all", "--max-shared", "auto",
                         "--limit", str(n), "--save"], PROJECT, timeout=600)
        if code:
            return send(chat, "all_methods.py failed:\n" + out[-1500:])
    f, play = next_play()
    k = len(play["grids"])
    send(chat, f"Draw {play['draw']}: {k} tickets from the methods (none random), {k * PRICE:,} LBP (Zeed off)."
               f"\n\n{fmt_grids(play['grids'], play.get('methods'))}",
         M.confirm_buttons(f"/buyask", "🛒 Buy these"))


def cmd_grids(chat, _):
    f, play = next_play()
    if not play:
        return send(chat, "No grids prepared for the next draw. Use /prepare 4")
    status = ("BOUGHT" if play.get("purchased") else
              "BUY was pressed but not confirmed (send /buy)" if play.get("buy_pressed") else "not bought yet")
    send(chat, f"Draw {play['draw']} – {len(play['grids'])} grids – {status}\n\n"
               f"{fmt_grids(play['grids'], play.get('methods'))}")


def cmd_buy(chat, _):
    """Step 1: summary + Confirm / Cancel. Nothing is bought here."""
    f, play = next_play()
    if not play:
        return send(chat, "No grids prepared for the next draw. Use /prepare 4 first.")
    if play.get("purchased"):
        return send(chat, f"Draw {play['draw']} is already bought.")
    if play.get("buy_pressed"):
        return ask_if_bought(chat, play)
    n = len(play["grids"])
    send(chat, f"Buy {n} grids for draw {play['draw']}?\nTotal {n * PRICE:,} LBP, Zeed off.\n\n"
               f"{fmt_grids(play['grids'], play.get('methods'))}",
         M.confirm_buttons(f"/buyconfirm {play['draw']} {n} {grids_id(play)}", "✅ Confirm – buy"))


def cmd_buyconfirm(chat, arg):
    """Step 2: only from the Confirm button; draw, count and the exact grids must still match the file."""
    f, play = next_play()
    try:
        draw, n, gid = arg.split()
        draw, n = int(draw), int(n)
    except ValueError:
        return send(chat, "That button is from an older message. Send /buy again.")
    if (not play or play["draw"] != draw or len(play["grids"]) != n or grids_id(play) != gid
            or play.get("purchased")):
        return send(chat, "The prepared grids changed since that button was shown. Send /buy again.")
    if not JOB.acquire(blocking=False):
        return send(chat, "Busy with another job, try again in a minute.")
    try:
        send(chat, f"Buying {n} grids for draw {draw}… (1–3 minutes)")
        code, out = run(["buy_tickets.py", "--yes", "--file", str(f)], AUTOLOGIN, timeout=900)
    finally:
        JOB.release()
    tail = "\n".join(out.splitlines()[-6:])
    play = json.loads(f.read_text())
    if code and play.get("buy_pressed"):  # it failed after pressing BUY, so the order may exist
        print(f"{stamp()} purchase not confirmed: {tail}")
        return ask_if_bought(chat, play)
    send(chat, ("✅ " if code == 0 else "⚠️ Not bought. ") + tail)
    shot = f.with_suffix(".png")
    if code == 0 and shot.exists():
        boundary = "----lotto"
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat}\r\n"
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"{shot.name}\"\r\n"
                f"Content-Type: image/png\r\n\r\n").encode() + shot.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(API + "sendPhoto", data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            urllib.request.urlopen(req, timeout=60).read()
        except Exception as e:
            print("sendPhoto failed:", e)


def ask_if_bought(chat, play):
    """BUY was pressed but never confirmed. Only Account History can tell, so nothing is bought until it's settled."""
    n, d = len(play["grids"]), play["draw"]
    send(chat, f"⚠️ I'm not sure your {n} tickets for draw {d} were bought. BUY was pressed at "
               f"{play['buy_pressed'][:16].replace('T', ' ')}, but lldj didn't confirm it.\n\n"
               f"Look in Account History on lldj.com: is there an order for {n * PRICE:,} LBP from then?",
         {"inline_keyboard": [[{"text": "✅ Yes, it's there", "callback_data": f"/settle {d} yes"},
                               {"text": "❌ No, it isn't", "callback_data": f"/settle {d} no"}]]})


def cmd_settle(chat, arg):
    """The answer to ask_if_bought."""
    draw, _, answer = arg.strip().partition(" ")
    if not draw.isdigit() or answer not in ("yes", "no"):
        return send(chat, "Use the buttons under the question. /buy shows it again.")
    f = PLAYS / f"draw_{draw}.json"
    with JOB:
        play = json.loads(f.read_text()) if f.exists() else {}
        if not play.get("buy_pressed"):
            return send(chat, "That question is already settled.")
        pressed = play.pop("buy_pressed")
        if answer == "yes":
            play.update(purchased=True, purchased_at=pressed, bought_via="telegram bot (order seen in Account History)")
        f.write_text(json.dumps(play, indent=1))
    send(chat, f"✅ Draw {draw} is marked as bought." if answer == "yes" else
               f"OK, draw {draw} is marked as not bought. Send /buy to try again.")


def ledger_rows() -> list[str]:
    led = (PLAYS / "ledger.md").read_text(encoding="utf-8").splitlines()
    return [l for l in led if l.startswith("| ") and not l.startswith("| Draw")]


def cmd_results(chat, _):
    with JOB:
        run(["check_plays.py"], PROJECT)
    rows = ledger_rows()
    send(chat, "Last play:\n" + (rows[-1] if rows else "none") + "\n\n(columns: draw | date | result | grids | bought | cost | hits 3/4/5/5+B/6 | won | net)")


def cmd_ledger(chat, _):
    with JOB:
        run(["check_plays.py"], PROJECT)
    text = (PLAYS / "ledger.md").read_text(encoding="utf-8")
    send(chat, text.replace("|---|---|---|---|---|---|---|---|---|\n", ""))


COMMANDS = {"/start": cmd_menu, "/menu": cmd_menu, "/help": cmd_help, "/balance": cmd_balance,
            "/prepare": cmd_prepare, "/grids": cmd_grids, "/buy": cmd_buy, "/buyask": cmd_buy,
            "/buyconfirm": cmd_buyconfirm, "/settle": cmd_settle, "/results": cmd_results, "/ledger": cmd_ledger}


def dispatch(chat, text):
    cmd, _, arg = text.strip().partition(" ")
    fn = COMMANDS.get(cmd.split("@")[0].lower())
    if cmd.lower() == "/buyconfirm" and not getattr(dispatch, "from_button", False):
        return send(chat, "Buying only works from the ✅ Confirm button. Send /buy.")
    if fn:
        threading.Thread(target=fn, args=(chat, arg), daemon=True).start()
    elif (sec := M.section_for(text)):
        title, markup = M.keyboard(sec)
        send(chat, title, markup)
    else:
        send(chat, "Send /menu for the buttons.")


# ---------------- automatic result check after each draw ----------------
def result_message(n: int) -> str:
    """Draw n in plain words: the winning numbers, then each saved ticket that won something."""
    d = next(x for x in json.loads((PROJECT / "data" / "draws.json").read_text()) if x["draw"] == n)
    msg = f"🎱 Draw {n} ({d['date']})\nWinning numbers: {' '.join(map(str, d['main']))}   bonus: {d['bonus']}"
    play_file = PLAYS / f"draw_{n}.json"
    if play_file.exists():
        play = json.loads(play_file.read_text())
        main, wins = set(d["main"]), []
        for g in play["grids"]:
            k = len(main & set(g))
            if k >= 3:
                what = "5 numbers + bonus" if k == 5 and d["bonus"] in g else f"{k} numbers"
                wins.append(f"✅ {' '.join(map(str, g))}  → matched {what}")
        msg += f"\n\nYour {len(play['grids'])} tickets:\n" + ("\n".join(wins) if wins else
                                                            "no ticket matched 3 or more numbers")
        won = play.get("result", {}).get("won", 0)
        msg += (f"\nWon: {won:,} LBP" if play.get("purchased") else
                f"\nPrize if you bought them: {won:,} LBP (not marked as bought yet)")
    return msg + "\n\nNext draw: /prepare 4 makes 4 new tickets, then /buy"


def unannounced() -> list[int]:
    """Saved draws whose result wasn't sent yet, 5 at most. /results, /prepare or a run on the laptop can save
    a draw before the watcher sees it, so "is there a new one on lldj?" isn't enough."""
    n, done = last_draw(), load_state().get("announced")
    return [n] if done is None else list(range(max(done, n - 5) + 1, n + 1))


def announce_results():
    if fetch_draws.fetch(last_draw() + 1) or unannounced():
        with JOB:
            code, out = run(["check_plays.py"], PROJECT)  # saves new draws first, then scores the tickets
        if code:
            raise RuntimeError("check_plays.py failed: " + out[-300:])
    for n in unannounced():
        msg, buttons = result_message(n), M.keyboard("tickets")[1]
        # tried twice, because the laptop's line to Telegram often drops
        if not any([send(chat, msg, buttons) or send(chat, msg, buttons) for chat in ALLOWED]):
            return  # nobody got it: again at the next check
        update_state(announced=n)


def watcher():
    while True:
        try:
            if ALLOWED:
                announce_results()
        except Exception as e:
            print(f"{stamp()} watcher: {e}")
        time.sleep(15 * 60)


# ---------------- main loop ----------------
def main():
    if not TOKEN:
        sys.exit("Put TELEGRAM_TOKEN (and ALLOWED_CHAT_IDS) in bot/.env – see .env.example")
    print("Loto bot running. Allowed chats:", ALLOWED or "none yet (send /start to get your id)")
    threading.Thread(target=watcher, daemon=True).start()
    offset = load_state().get("offset", 0)
    while True:
        res = tg("getUpdates", offset=offset, timeout=50, allowed_updates=["message", "callback_query"])
        for u in res.get("result", []):
            offset = u["update_id"] + 1
            update_state(offset=offset)
            if "callback_query" in u:
                q = u["callback_query"]
                chat = q["message"]["chat"]["id"]
                tg("answerCallbackQuery", callback_query_id=q["id"])
                if chat not in ALLOWED:
                    continue
                kind, *rest = M.press(q.get("data", ""))
                if kind == "edit":
                    tg("editMessageText", chat_id=chat, message_id=q["message"]["message_id"],
                       text=rest[0], reply_markup=rest[1])
                elif kind == "say":
                    send(chat, rest[0])
                elif kind == "run":
                    # remove the buttons so a Confirm can't be pressed twice
                    tg("editMessageReplyMarkup", chat_id=chat, message_id=q["message"]["message_id"],
                       reply_markup={"inline_keyboard": []})
                    dispatch.from_button = True
                    dispatch(chat, rest[0])
                    dispatch.from_button = False
            elif "message" in u and "text" in u["message"]:
                chat = u["message"]["chat"]["id"]
                if chat not in ALLOWED:
                    send(chat, f"Not allowed. Your chat id is {chat} – add it to ALLOWED_CHAT_IDS in bot/.env "
                               "on the laptop and restart the bot.")
                    continue
                dispatch(chat, u["message"]["text"])
        if not res:
            time.sleep(5)


if __name__ == "__main__":
    main()
