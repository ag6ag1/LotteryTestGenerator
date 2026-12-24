"""Buy the Loto grids saved in ../plays/draw_<next>.json on lldj.com.

Safety checks before anything is bought:
  * the play file must be for the NEXT draw and not already purchased
  * BUY is never pressed twice for the same file: if the first time couldn't be confirmed, it stops (--retry)
  * the cart must start empty; Zeed is always unticked
  * every grid in the cart is compared with the file (no missing / extra / duplicate grids)
  * total must equal grids x 100,000 LBP, fit the balance, and stay under MAX_SPEND_LBP (.env)
  * you type BUY to confirm (or pass --yes for unattended runs)

Usage:
  python buy_tickets.py --dry-run     fill + verify the cart, stop before BUY (cart is left filled)
  python buy_tickets.py               fill, verify, ask you to type BUY, then buy
  python buy_tickets.py --yes         same without the question (scheduled runs)
  python buy_tickets.py --file ..\\plays\\draw_2471.json
  python buy_tickets.py --retry       BUY was pressed but never confirmed, and Account History on the
                                      site shows that the order isn't there
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import lldj

PRICE = 100_000
sys.path.insert(0, str(lldj.PROJECT))
import fetch_draws  # noqa: E402  (project root)


def pick_play_file(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    files = sorted((lldj.PROJECT / "plays").glob("draw_*.json"),
                   key=lambda p: int(p.stem.split("_")[1]))
    if not files:
        raise SystemExit("No plays/draw_*.json yet. Generate grids first: python generate.py 4 --save")
    return files[-1]


def save_play(path: Path, play: dict):
    path.write_text(json.dumps(play, indent=1))


def js_click_numbers(driver, grid):
    for n in grid:
        ok = driver.execute_script(
            "const li=[...document.querySelectorAll('.basicgridmanagment ul.ballslisting li')]"
            ".find(l=>l.textContent.trim()===String(arguments[0])); if(!li) return false; li.click(); return true;", n)
        if not ok:
            raise SystemExit(f"Number {n} not found on the grid picker - page layout changed?")
        time.sleep(0.15)
    time.sleep(0.3)
    ok = driver.execute_script(
        "const b=[...document.querySelectorAll('span.add.redbtn')].find(e=>e.offsetParent); if(!b) return false; b.click(); return true;")
    if not ok:
        raise SystemExit("ADD button not found.")
    time.sleep(0.8)


def untick_zeed(driver):
    driver.execute_script("const z=document.getElementById('zeedintotal'); if(z && z.checked) z.click();")
    time.sleep(0.8)
    if driver.execute_script("const z=document.getElementById('zeedintotal'); return !!(z && z.checked);"):
        raise SystemExit("Zeed is still ticked - stopping.")


def click_visible_text(driver, words) -> bool:
    return bool(driver.execute_script(
        "const want=arguments[0].map(w=>w.toLowerCase());"
        "const els=[...document.querySelectorAll('a,button,span,div,input[type=button],input[type=submit]')]"
        ".filter(e=>e.offsetParent && (e.children.length===0 || e.tagName==='BUTTON') &&"
        " want.includes((e.value||e.textContent||'').trim().toLowerCase()));"
        "if(!els.length) return false; els[0].click(); return true;", words))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--show", action="store_true", help="visible browser (default for dry-run / interactive)")
    ap.add_argument("--retry", action="store_true", help="buy although BUY was pressed before (check Account History first)")
    a = ap.parse_args()

    cfg = lldj.load_cfg()
    max_spend = int((cfg.get("MAX_SPEND_LBP") or "0").replace(",", "") or 0)
    play_path = pick_play_file(a.file)
    play = json.loads(play_path.read_text())
    grids = [sorted(g) for g in play["grids"]]
    cost = len(grids) * PRICE

    # 1. right draw, not bought yet
    fetch_draws.main()
    last = json.loads((lldj.PROJECT / "data" / "draws.json").read_text())[-1]["draw"]
    if play["draw"] != last + 1:
        raise SystemExit(f"{play_path.name} is for draw {play['draw']} but the next draw is {last + 1}. "
                         "Generate new grids: python generate.py N --save")
    if play.get("purchased"):
        raise SystemExit(f"{play_path.name} is already marked as purchased.")
    if play.get("buy_pressed") and not a.retry:
        raise SystemExit(f"BUY was already pressed for {play_path.name} ({play['buy_pressed']}) but never confirmed, so "
                         "it may be bought. Look in Account History on lldj.com; if the order isn't there, add --retry.")
    if len({tuple(g) for g in grids}) != len(grids):
        raise SystemExit("The play file contains duplicate grids.")
    if max_spend and cost > max_spend:
        raise SystemExit(f"Cost {cost:,} LBP is above MAX_SPEND_LBP={max_spend:,} in .env.")

    headless = not (a.show or a.dry_run or not a.yes)
    cfg = {**cfg, "KEEP_OPEN": "true" if a.dry_run else "false", "HEADLESS": "true" if headless else "false"}
    driver = lldj.open_play_page(cfg)
    try:
        balance = lldj.read_balance(driver)
        print(f"Draw {play['draw']} ({lldj.next_draw_date(driver)}): {len(grids)} grids = {cost:,} LBP; "
              f"balance {balance:,} LBP")
        if cost > balance:
            raise SystemExit("Not enough balance.")
        if lldj.cart_grids(driver):
            raise SystemExit("The cart already has grids in it. Empty it on the site first, then rerun.")

        # 2. fill cart
        for i, g in enumerate(grids, 1):
            js_click_numbers(driver, g)
            if i % 10 == 0:
                print(f"  added {i}/{len(grids)}")
        untick_zeed(driver)

        # 3. verify cart against the file
        in_cart = lldj.cart_grids(driver)
        expected = ["".join(map(str, g)) for g in grids]
        missing = [e for e in expected if e not in in_cart]
        extra = [c for c in in_cart if c not in expected]
        total = lldj.read_total(driver)
        problems = []
        if missing or extra or len(in_cart) != len(expected):
            problems.append(f"cart mismatch: {len(in_cart)} in cart, missing {missing[:5]}, extra {extra[:5]}")
        if total != cost:
            problems.append(f"site total {total:,} LBP != expected {cost:,} LBP")
        if problems:
            raise SystemExit("Stopped before buying: " + "; ".join(problems))
        print(f"Cart verified: {len(in_cart)} grids, Zeed off, total {total:,} LBP.")

        if a.dry_run:
            print("Dry run: cart left filled in the Chrome window, nothing bought.")
            return

        # 4. confirm
        if not a.yes:
            if input(f"Type BUY to spend {cost:,} LBP on {len(grids)} grids: ").strip() != "BUY":
                raise SystemExit("Not confirmed - nothing bought (cart left as is).")

        # 5. buy and check the balance dropped by the cost. The file says BUY was pressed until that check passes:
        # whatever goes wrong in between, the order may exist and must not be sent a second time.
        play["buy_pressed"] = datetime.now().isoformat(timespec="seconds")
        save_play(play_path, play)
        if not click_visible_text(driver, ["BUY"]):
            del play["buy_pressed"]
            save_play(play_path, play)
            raise SystemExit("BUY button not found - nothing bought.")
        time.sleep(3)
        click_visible_text(driver, ["CONFIRM", "OK", "YES"])  # in case the site asks again
        time.sleep(5)
        driver.get(lldj.PLAY_URL)
        got = lldj.L.wait_for(lambda: (lldj.read_balance(driver),) if "Your Balance" in lldj.page_text(driver) else None, 20)
        after = got[0] if got else None
        shot = play_path.with_suffix(".png")
        driver.save_screenshot(str(shot))
        if after is None or balance - after < cost:
            raise SystemExit(f"Couldn't confirm the purchase (balance before {balance:,}, after {after}). "
                             "Check 'Account History' on the site before running again.")
        del play["buy_pressed"]
        play.update({"purchased": True, "purchased_at": datetime.now().isoformat(timespec="seconds"),
                     "balance_before": balance, "balance_after": after})
        save_play(play_path, play)
        print(f"Bought {len(grids)} grids for draw {play['draw']}. Balance {balance:,} -> {after:,} LBP. "
              f"Saved {play_path.name}, screenshot {shot.name}")
    finally:
        if not a.dry_run:
            driver.quit()


if __name__ == "__main__":
    main()
