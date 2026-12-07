"""Shared lldj.com helpers for balance.py and buy_tickets.py.

Uses login.py (same .env) to open Chrome and sign in when needed. Every run gets its own
temporary Chrome profile: on this PC a used profile can't be reopened by Selenium (Windows denies
it access to Chrome's Preferences file). Set CHROME_PROFILE in .env to force a fixed folder.
"""
from __future__ import annotations

import atexit
import re
import shutil
import tempfile
import time
from pathlib import Path

from selenium.common.exceptions import WebDriverException

import login as L

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
PLAY_URL = "https://www.lldj.com/en/DrawGames/Loto/PlayOnline"


def load_cfg(env: Path | None = None) -> dict[str, str]:
    return L.read_env(env or HERE / ".env")


def needs_login(driver, cfg) -> bool:
    driver.switch_to.default_content()
    if "#login" in driver.current_url or "reUrl=" in driver.current_url:
        return True
    return bool(L.find_fields(driver, cfg)[1]) and "Your Balance" not in page_text(driver)


def sign_in(driver, cfg) -> bool:
    """Fill the sign-in form with the .env details. Returns True when signed in."""
    user, password = cfg.get("LOGIN_USERNAME", ""), cfg.get("LOGIN_PASSWORD", "")
    if not user or not password:
        raise SystemExit("LOGIN_USERNAME / LOGIN_PASSWORD missing in .env (needed to sign in unattended).")
    user_el, pw_el = L.wait_for(lambda: (f := L.find_fields(driver, cfg)) != (None, None) and f,
                                L.FIND_TIMEOUT) or (None, None)
    if not pw_el:
        return False
    if user_el:
        L.type_into(user_el, user)
    L.type_into(pw_el, password)
    L.submit(driver, pw_el, cfg)
    time.sleep(3)
    driver.get(PLAY_URL)
    return L.wait_for(lambda: "Your Balance" in page_text(driver), L.STEP_TIMEOUT) is not None


def open_play_page(cfg, allow_login=True):
    """Start Chrome on the Loto play page, signing in if needed. Returns the driver."""
    if not cfg.get("CHROME_PROFILE"):
        tmp = tempfile.mkdtemp(prefix="lldj-chrome-")
        cfg = {**cfg, "CHROME_PROFILE": tmp}
        if not L.is_true(cfg.get("KEEP_OPEN"), True):  # a window left open still needs its folder
            atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    driver = L.start_chrome(cfg)
    driver.get(PLAY_URL)
    ready = L.wait_for(lambda: "Your Balance" in page_text(driver) or needs_login(driver, cfg), L.FIND_TIMEOUT)
    if not ready or "Your Balance" not in page_text(driver):
        if not allow_login:
            driver.quit()
            raise SystemExit("Not signed in (session expired). Run without --no-login, or run login.bat.")
        if not sign_in(driver, cfg):
            driver.quit()
            raise SystemExit("Sign-in failed: wrong password, CAPTCHA or a verification step. Check in the browser.")
    return driver


def page_text(driver) -> str:
    try:
        driver.switch_to.default_content()
        return driver.execute_script("return document.body ? document.body.innerText : ''") or ""
    except WebDriverException:
        return ""


def _lbp(s: str) -> int:
    return int(re.sub(r"[^\d]", "", s) or 0)


def read_balance(driver) -> int:
    m = re.search(r"Your Balance\s*([\d,]+)\s*LBP", page_text(driver))
    if not m:
        raise SystemExit("Couldn't read the balance on the play page.")
    return _lbp(m.group(1))


def read_total(driver) -> int:
    m = re.search(r"TOTAL\s*([\d,]+)\s*LBP", page_text(driver))
    return _lbp(m.group(1)) if m else -1


def next_draw_date(driver) -> str:
    m = re.search(r"Next Draw On\s*:\s*([^\n]+)", page_text(driver))
    return m.group(1).strip() if m else "?"


def cart_grids(driver) -> list[str]:
    """Grids in the cart as the site shows them (numbers concatenated, e.g. '263134383941')."""
    return re.findall(r"\n(\d+)\tBasic\t100,000", page_text(driver))
