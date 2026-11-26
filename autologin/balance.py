"""Show your lldj.com balance (signs in with .env through login.py when the session expired).

Usage:
  python balance.py               sign in if needed, print balance, save ../data/balance.json
  python balance.py --no-login    only use the saved session; fail if signed out
  python balance.py --show        run with a visible Chrome window
"""
import argparse
import json
from datetime import datetime

import lldj


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-login", action="store_true")
    ap.add_argument("--show", action="store_true", help="visible browser (default: headless)")
    a = ap.parse_args()

    cfg = {**lldj.load_cfg(), "KEEP_OPEN": "false", "HEADLESS": "false" if a.show else "true"}
    driver = lldj.open_play_page(cfg, allow_login=not a.no_login)
    try:
        bal = lldj.read_balance(driver)
        nxt = lldj.next_draw_date(driver)
    finally:
        driver.quit()
    info = {"checked": datetime.now().isoformat(timespec="seconds"), "balance_lbp": bal,
            "grids_affordable": bal // 100_000, "next_draw": nxt}
    (lldj.PROJECT / "data").mkdir(exist_ok=True)
    (lldj.PROJECT / "data" / "balance.json").write_text(json.dumps(info, indent=1))
    print(f"Balance: {bal:,} LBP  ({bal // 100_000} grids)   Next draw: {nxt}")


if __name__ == "__main__":
    main()
