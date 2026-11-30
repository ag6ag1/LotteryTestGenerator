"""Telegram menu of buttons in sections (same layout as the user's other bots).

Each button does one of:
    "/command args"     run the command, as if it was typed
    "ask:<key>"         first ask Yes / No, from CONFIRM
    "say:<key>"         answer with a short text, from SAY
    "menu:<section>"    open a section; "menu:" is the top
    "no:"               a No to a question: nothing is done
Telegram allows 64 bytes of data per button, so keys stay short."""
from __future__ import annotations

import re

TITLE = "Loto menu. Choose a section."

MENU = {
    "tickets": ("🎟 Tickets", [
        ("Prepare 4 grids", "/prepare 4"), ("Prepare 10 grids", "/prepare 10"),
        ("Prepare 20 grids", "/prepare 20"), ("Prepare: whole balance", "/prepare all"),
        ("Other number", "say:prepare"), ("Show prepared grids", "/grids"),
        ("🛒 Buy prepared grids", "/buy")]),
    "results": ("📊 Results", [
        ("Last draw", "/results"), ("Ledger (all plays)", "/ledger")]),
    "money": ("💰 Balance", [("Check balance", "/balance")]),
    "help": ("❓ Help", [("All commands", "/help")]),
}

CONFIRM: dict[str, tuple[str, str]] = {}

SAY = {
    "prepare": "Type /prepare and the number of grids, for example /prepare 12",
}


def _rows(buttons: list[tuple[str, str]], per_row: int = 2) -> list[list[dict]]:
    keys = [{"text": label, "callback_data": data} for label, data in buttons]
    return [keys[k:k + per_row] for k in range(0, len(keys), per_row)]


def keyboard(section: str = "", menu: dict | None = None) -> tuple[str, dict]:
    menu = menu or MENU
    if section in menu:
        title, buttons = menu[section]
        return title, {"inline_keyboard": _rows(buttons)}
    return TITLE, {"inline_keyboard": _rows([(title, f"menu:{key}") for key, (title, _) in menu.items()])}


def kept_keyboard(menu: dict | None = None) -> dict:
    titles = [title for title, _ in (menu or MENU).values()]
    rows = [titles[k:k + 2] for k in range(0, len(titles), 2)]
    return {"keyboard": [[{"text": t} for t in row] for row in rows], "resize_keyboard": True, "is_persistent": True}


def _plain(text: str) -> str:
    return re.sub(r"[^a-z ]", "", text.lower()).strip()


def section_for(text: str, menu: dict | None = None) -> str | None:
    words = _plain(text)
    for key, (title, _) in (menu or MENU).items():
        if words and words == _plain(title):
            return key
    return None


def confirm_buttons(yes: str, yes_label: str = "✅ Confirm", no: str = "no:") -> dict:
    return {"inline_keyboard": [[{"text": yes_label, "callback_data": yes}, {"text": "❌ Cancel", "callback_data": no}]]}


def press(data: str, menu: dict | None = None) -> tuple[str, ...]:
    if data.startswith("menu:"):
        return ("edit", *keyboard(data[5:], menu))
    if data.startswith("ask:") and data[4:] in CONFIRM:
        question, command = CONFIRM[data[4:]]
        return ("edit", question, confirm_buttons(command, "Yes"))
    if data == "no:":
        return ("edit", "Cancelled. Nothing was bought or changed.", {"inline_keyboard": []})
    if data.startswith("say:") and data[4:] in SAY:
        return ("say", SAY[data[4:]])
    if data.startswith("/"):
        return ("run", data)
    return ("say", "That button is from an older menu. Send /menu for the new one.")
