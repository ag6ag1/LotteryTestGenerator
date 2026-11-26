"""Open Chrome and sign in to a website with the details in a .env file.

.env keys (copy .env.example to .env and fill it in):
  LOGIN_URL        the sign-in page, e.g. https://www.facebook.com/login
  LOGIN_USERNAME   your username / email / phone
  LOGIN_PASSWORD   your password. Leave it empty to be asked each time (safer).

Optional keys:
  USERNAME_SELECTOR, PASSWORD_SELECTOR, SUBMIT_SELECTOR
                   CSS selectors, only if auto-detection picks the wrong field
  CHROME_PROFILE   folder where this Chrome keeps its cookies (default: chrome-profile).
                   Reusing it keeps you signed in between runs.
  KEEP_OPEN        true (default) leaves Chrome open when the script ends
  HEADLESS         true runs Chrome without a window (default false)

Usage:
  python login.py                     uses .env next to this script
  python login.py --env .env.facebook  use another file (one per website)
"""
from __future__ import annotations

import argparse
import getpass
import re
import sys
import time
from pathlib import Path

try:
    from selenium import webdriver
    from selenium.common.exceptions import WebDriverException
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
except ImportError:
    sys.exit("Selenium is missing. Run:  python -m pip install -r requirements.txt")

HERE = Path(__file__).resolve().parent
USER_CSS = "input[type=email], input[type=text], input[type=tel], input:not([type])"
USER_HINT = re.compile(r"user|email|e-mail|login|phone|mobile|account|identifier", re.I)
NOT_LOGIN = re.compile(r"search|newsletter|subscribe|coupon|promo|barcode", re.I)
SUBMIT_WORDS = re.compile(r"log ?in|sign ?in|submit|continue|next", re.I)
CLICKABLE = "button, input[type=submit], input[type=button], a, [role=button]"
FIND_TIMEOUT = 20   # seconds to wait for the sign-in form
STEP_TIMEOUT = 15   # seconds to wait for the next step / result


def read_env(path: Path) -> dict[str, str]:
    """Tiny .env parser: KEY=value, # comments, optional quotes and 'export'."""
    if not path.is_file():
        sys.exit(f"No env file at {path}. Copy .env.example to .env and fill it in.")
    cfg: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        elif " #" in val:
            val = val.split(" #", 1)[0].rstrip()
        cfg[key] = val
    return cfg


def is_true(v: str | None, default: bool) -> bool:
    return default if not v else v.strip().lower() in ("1", "true", "yes", "on")


def usable(elements):
    out = []
    for e in elements:
        try:
            if e.is_displayed() and e.is_enabled():
                out.append(e)
        except WebDriverException:
            pass
    return out


def user_score(e) -> int:
    attrs = " ".join(filter(None, (e.get_attribute(a) for a in
                                   ("autocomplete", "name", "id", "placeholder", "aria-label"))))
    score = 0
    if "username" in (e.get_attribute("autocomplete") or "") or e.get_attribute("type") == "email":
        score += 3
    if USER_HINT.search(attrs):
        score += 2
    if NOT_LOGIN.search(attrs):
        score -= 5
    return score


def pick_username(driver, users, pw):
    """Best username box: the nearest one above the password box, else the best-scoring one."""
    users = [u for u in users if user_score(u) >= 0]
    if pw is not None:
        above = [u for u in users if driver.execute_script(
            "return !!(arguments[0].compareDocumentPosition(arguments[1]) & Node.DOCUMENT_POSITION_FOLLOWING)", u, pw)]
        if above:
            return above[-1]
    strong = [u for u in users if user_score(u) >= 2]  # no password box yet: only obvious username fields
    return max(strong, key=user_score) if strong else None


def find_fields(driver, cfg):
    """Look in the page and its iframes. Returns (user_el, pass_el); leaves the driver in that frame."""
    frames = [None] + driver.find_elements(By.TAG_NAME, "iframe")
    for frame in frames:
        try:
            driver.switch_to.default_content()
            if frame is not None:
                driver.switch_to.frame(frame)
        except WebDriverException:
            continue
        pw = usable(driver.find_elements(By.CSS_SELECTOR, cfg.get("PASSWORD_SELECTOR") or "input[type=password]"))
        pw = pw[0] if pw else None
        if cfg.get("USERNAME_SELECTOR"):
            users = usable(driver.find_elements(By.CSS_SELECTOR, cfg["USERNAME_SELECTOR"]))
            user = users[0] if users else None
        else:
            user = pick_username(driver, usable(driver.find_elements(By.CSS_SELECTOR, USER_CSS)), pw)
        if pw or user:
            return user, pw
    driver.switch_to.default_content()
    return None, None


def wait_for(fn, timeout):
    end = time.time() + timeout
    while time.time() < end:
        result = fn()
        if result:
            return result
        time.sleep(0.5)
    return None


def type_into(el, text):
    el.click()
    el.clear()
    el.send_keys(text)


def submit(driver, field, cfg):
    if cfg.get("SUBMIT_SELECTOR"):
        btns = usable(driver.find_elements(By.CSS_SELECTOR, cfg["SUBMIT_SELECTOR"]))
        if btns:
            btns[0].click()
            return
    btn = find_submit(field)
    if btn is not None:
        btn.click()
    else:
        field.send_keys(Keys.ENTER)


def find_submit(field):
    """The form's submit button, or a nearby 'Log in' / 'Next' button for forms without a <form>."""
    try:
        forms = field.find_elements(By.XPATH, "./ancestor::form[1]")
        if forms:
            btns = usable(forms[0].find_elements(By.CSS_SELECTOR,
                                                 "button[type=submit], input[type=submit], button:not([type])"))
            if btns:
                return btns[0]
        box = field
        for _ in range(6):  # walk up a few containers looking for a sign-in button
            box = box.find_element(By.XPATH, "..")
            for b in usable(box.find_elements(By.CSS_SELECTOR, CLICKABLE)):
                label = " ".join(filter(None, (b.text, b.get_attribute("value"), b.get_attribute("id"),
                                               b.get_attribute("aria-label"))))
                if SUBMIT_WORDS.search(label) and not re.search(r"forgot|register|sign ?up|facebook|google",
                                                                label, re.I):
                    return b
    except WebDriverException:
        pass
    return None


def start_chrome(cfg) -> webdriver.Chrome:
    profile = Path(cfg.get("CHROME_PROFILE") or "chrome-profile")
    if not profile.is_absolute():
        profile = HERE / profile
    opts = webdriver.ChromeOptions()
    opts.add_argument(f"--user-data-dir={profile}")
    opts.add_argument("--start-maximized")
    opts.add_experimental_option("detach", is_true(cfg.get("KEEP_OPEN"), True))
    if is_true(cfg.get("HEADLESS"), False):
        opts.add_argument("--headless=new")
    try:
        return webdriver.Chrome(options=opts)
    except WebDriverException as e:
        msg = str(e).splitlines()[0]
        if "already in use" in str(e) or (profile.exists() and "session not created" in str(e)):
            msg = (f"Chrome couldn't open the profile {profile}. Close any Chrome window this script "
                   "opened and run again. If it keeps failing, delete that folder (you'll sign in fresh).")
        sys.exit(f"Couldn't start Chrome: {msg}")


def describe(el) -> str:
    if el is None:
        return "not found"
    bits = [f"<{el.tag_name}"] + [f'{a}="{v}"' for a in ("type", "id", "name", "placeholder")
                                  if (v := el.get_attribute(a))]
    text = (el.text or "").strip()
    return " ".join(bits) + ">" + (f" {text[:30]}" if text else "")


def check(cfg, url) -> int:
    """Dry run: show which fields would be used. Nothing is typed or clicked."""
    cfg = {**cfg, "KEEP_OPEN": "false"}
    driver = start_chrome(cfg)
    try:
        driver.get(url)
        found = wait_for(lambda: (f := find_fields(driver, cfg)) != (None, None) and f, FIND_TIMEOUT) or (None, None)
        print(f"Page:     {driver.current_url}")
        print(f"Username: {describe(found[0])}")
        print(f"Password: {describe(found[1])}")
        anchor = found[1] or found[0]
        if anchor is not None:
            btn = None
            if cfg.get("SUBMIT_SELECTOR"):
                btn = next(iter(usable(driver.find_elements(By.CSS_SELECTOR, cfg["SUBMIT_SELECTOR"]))), None)
            btn = btn or find_submit(anchor)
            print(f"Submit:   {describe(btn) if btn is not None else 'none found, will press Enter'}")
        if found[1] is None and found[0] is not None:
            print("(two-step sign-in: the password field should appear after the username)")
        return 0 if any(found) else 2
    finally:
        driver.quit()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", type=Path, default=HERE / ".env", help="env file to use (default: .env)")
    ap.add_argument("--check", action="store_true",
                    help="dry run: open the page and report the fields found, type nothing")
    args = ap.parse_args()
    env_path = args.env if args.env.is_absolute() or args.env.exists() else HERE / args.env

    cfg = read_env(env_path)
    url, user = cfg.get("LOGIN_URL", ""), cfg.get("LOGIN_USERNAME", "")
    if args.check:
        if not url:
            sys.exit(f"{env_path.name} needs LOGIN_URL.")
        return check(cfg, url)
    if not url or not user:
        sys.exit(f"{env_path.name} needs LOGIN_URL and LOGIN_USERNAME.")
    password = cfg.get("LOGIN_PASSWORD") or getpass.getpass(f"Password for {user}: ")
    if not password:
        sys.exit("No password given.")

    driver = start_chrome(cfg)
    driver.get(url)
    print(f"Opened {url}")

    user_el, pw_el = wait_for(lambda: (f := find_fields(driver, cfg)) != (None, None) and f, FIND_TIMEOUT) or (None, None)
    if not user_el and not pw_el:
        print("No sign-in form found. You may already be signed in (the profile remembers you).")
        return 0

    if user_el:
        type_into(user_el, user)
    if not pw_el:  # two-step sign-in: username first, then the password page
        submit(driver, user_el, cfg)
        pw_el = wait_for(lambda: find_fields(driver, cfg)[1], STEP_TIMEOUT)
        if not pw_el:
            print("Typed the username but no password field appeared. Finish in the browser.")
            return 2
    type_into(pw_el, password)
    submit(driver, pw_el, cfg)
    time.sleep(1)
    clear_checks = [0]

    def left_login_page():
        """True once the loaded page has had no password box for two checks in a row."""
        try:
            driver.switch_to.default_content()
            loaded = driver.execute_script("return document.readyState") == "complete"
            gone = loaded and not find_fields(driver, cfg)[1]
        except WebDriverException:
            gone = False
        clear_checks[0] = clear_checks[0] + 1 if gone else 0
        return clear_checks[0] >= 2

    if wait_for(left_login_page, STEP_TIMEOUT):
        driver.switch_to.default_content()
        print(f"Signed in. Now on {driver.current_url.split('?')[0].split('#')[0]}")
        code = 0
    else:
        print("Still on the sign-in page. Check the browser: wrong password, CAPTCHA, or a 2-step code to enter.")
        code = 2
    if not is_true(cfg.get("KEEP_OPEN"), True):
        driver.quit()
    return code


if __name__ == "__main__":
    sys.exit(main())
