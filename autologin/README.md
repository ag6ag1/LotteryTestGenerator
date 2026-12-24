# Chrome auto sign-in

`login.py` opens Chrome, goes to the site in your `.env` file, fills in your username and password, and clicks **Log in**. Chrome stays open and signed in when the script ends.

Tested site: **lldj.com**. `.env.example` is already set up for it.

## Setup (once)
```
python -m pip install -r requirements.txt
copy .env.example .env
```
Open `.env` and fill in `LOGIN_USERNAME`. Leave `LOGIN_PASSWORD` empty to be asked each time, or type it in. It's saved in plain text in that file on your PC only; git ignores `.env`.

## Run
Double-click `login.bat`, or run:
```
python login.py                       uses .env
python login.py --env .env.facebook   another site: one .env file per site
python login.py --check               dry run: shows which fields it found, types nothing
```

## How it works
- It finds the password box, then the username box nearest above it. Newsletter and search boxes are skipped.
- Two-step sign-ins also work: on sites that ask for the username first, it clicks **Next**, then fills in the password.
- If auto-detection picks the wrong field, set `USERNAME_SELECTOR`, `PASSWORD_SELECTOR` and `SUBMIT_SELECTOR` (CSS) in the `.env`. Use `--check` to see what it found.
- Chrome runs with its own profile in `chrome-profile\`, so cookies are kept between runs. If you're still signed in, the script just opens the page. This is a separate Chrome window from your normal one, and git ignores the folder.
- The script reports one of three results:
  - **Signed in**: the password box is gone.
  - **Still on the sign-in page**: wrong password, a CAPTCHA, or a verification code. Finish in the browser; the script never tries to get past those.

## Settings (`.env`)
| Key | Default | Meaning |
|---|---|---|
| `LOGIN_URL` | required | Sign-in page (or a page that redirects to it) |
| `LOGIN_USERNAME` | required | Username / e-mail / phone |
| `LOGIN_PASSWORD` | ask | Empty = asked when the script runs |
| `CHROME_PROFILE` | `chrome-profile` | Folder for this Chrome's cookies |
| `KEEP_OPEN` | `true` | Leave Chrome open after signing in |
| `HEADLESS` | `false` | Run without a window |

Google and some other sites block sign-in from automated Chrome ("this browser may not be secure"). Sign in by hand once in this Chrome window; the profile then remembers you.

## Loto scripts (lldj.com)
Both use this folder's `.env` and `chrome-profile\`, and sign in through `login.py` when the session has expired.

| Run | What it does |
|---|---|
| `balance.bat` / `python balance.py` | Prints your balance and how many grids it covers; saves `..\data\balance.json`. `--no-login` = only use the saved session. |
| `buy_tickets.bat --dry-run` | Fills the cart with the newest `..\plays\draw_<next>.json`, unticks Zeed, checks every grid and the total, stops before BUY. |
| `buy_tickets.bat` | Same, then asks you to type **BUY**, buys, checks the balance dropped by the right amount, marks the play file `purchased: true` and saves a screenshot. |
| `python buy_tickets.py --yes` | No question, for a scheduled task. Capped by `MAX_SPEND_LBP` in `.env`. |
| `python buy_tickets.py --retry` | For when BUY was pressed but never confirmed, and Account History shows that the order isn't there. |

It refuses to buy if: the play file isn't for the next draw or is already bought, BUY was already pressed for it without a confirmation (`buy_pressed` in the play file), the cart isn't empty, any grid is missing/extra/duplicated, the total isn't grids × 100,000, the balance is too low, or the cost is over `MAX_SPEND_LBP`.

Typical round: `python ..\generate.py 99 --max-overlap 2 --save` → `buy_tickets.bat` → after the draw `python ..\check_plays.py`.
