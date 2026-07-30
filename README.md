# Pokemon Pack Simulator

A Flask web app that simulates opening Pokemon TCG booster packs from the
**Pitch Black** set (ME05), then lets you sell your cards in a shop and
gamble them in battles.

Every card in the app is a real card from the set, and every price is the
real TCGPlayer market price, pulled from `data/pokemon_dataset.csv`. That
means a Mega Darkrai ex really is worth $280.95 and a Tropius really is
worth $0.14, which is what makes the shop and the battle mode interesting.

---

## What the app does

You start with **$50.00**.

**Packs** (`/`) — Buy a booster for $5.00. Each pack has 10 cards: 4 commons,
3 uncommons, 2 reverse holos, and one "hit" slot that decides whether the
pack was worth opening. Flip through the cards with the Prev/Next buttons or
the arrow keys. The hit is always the last card, like a real pack.

Hit slot odds:

| Rarity | Chance |
|---|---|
| Rare | 58.33% |
| Double Rare (ex) | 21.02% |
| Illustration Rare | 11.01% |
| Ultra Rare | 8.30% |
| Special Illustration Rare | 1.25% |
| Mega Hyper Rare (gold Mega Darkrai ex) | 0.09% |

**Shop** (`/shop`) — Sell cards for 80% of market price, or buy singles off
the shelf for 120%. Selling duplicates is how you fund more packs when you
run out of money.

**Battle** (`/battle`) — Wager $1, $5, $10 or $25 and put one of your cards
against a random opponent. The higher market price wins the pot. The
opponent is drawn from cards worth between half and double yours, so a good
card is not an automatic win.

**Binder** (`/collection`) — All 120 cards. The ones you own are in colour,
the ones you don't are greyed out. Shows your collection value and a log of
every transaction.

---

## How to run it

You need Python 3.10 or newer.

```bash
git clone <your-repo-url>
cd "Pokemon Pack Simulator"
```

Create a virtual environment and install Flask:

```bash
python -m venv .venv
```

On Windows:

```bash
.venv\Scripts\activate
```

On macOS/Linux:

```bash
source .venv/bin/activate
```

Then:

```bash
pip install -r requirements.txt
```

Start the server:

```bash
python app.py
```

Open <http://127.0.0.1:5000> in a browser.

The database (`instance/game.db`) is created automatically the first time
you run it. There is no other setup.

---

## Point requirements we completed

We did **2 of the 3** point requirements.

### 1. Persistent data store — SQLite

- Schema: [`schema.sql`](schema.sql) — three tables, `players`,
  `collection`, and `history`.
- All database code: [`db.py`](db.py)
- The file lives at `instance/game.db` and is **not** committed (see
  `.gitignore`), so each person who clones the repo gets their own save.

Your money, your cards, and your transaction history all survive stopping
and restarting the server. Each browser gets a random player id stored in
its Flask session cookie (`current_player()` in `app.py`), and that id is
the primary key in the `players` table.

We also use a CSV as a read-only data source: `data/pokemon_dataset.csv`
holds the name, rarity, card number and market price for all 120 cards, and
[`cards.py`](cards.py) loads it at startup and groups the cards into rarity
pools for the pack generator.

### 2. Meaningful POST usage

There are five POST endpoints, all in [`app.py`](app.py):

| Endpoint | Function | What it actually does |
|---|---|---|
| `POST /api/open-pack` | `api_open_pack()` | The main one. Checks you can afford a pack, subtracts $5.00, rolls 10 random cards server-side using the rarity pools, inserts all 10 into the `collection` table, increments `packs_opened`, writes a `history` row, and returns the pack as JSON. |
| `POST /shop/sell` | `shop_sell()` | Deletes one copy of a card and credits 80% of its market price. |
| `POST /shop/buy` | `shop_buy()` | Debits 120% of market price and adds the card. |
| `POST /battle/fight` | `battle_fight()` | Validates the wager, picks an opponent, compares prices, and moves money to the winner. |
| `POST /reset` | `reset()` | Wipes the player back to $50.00 and an empty binder. |

All of the pack randomness happens on the server, not in the browser. That
was deliberate: if `generate_pack()` ran in JavaScript, anyone could open
devtools and give themselves a gold Mega Darkrai.

### 3. Public hosting — not attempted

We ran out of time for this one. The app is local-only.

---

## Two bugs we fixed from the first version

Worth writing down because both were subtle.

**Backgrounds did not show up on most pages.** The CSS said
`background-image: url('static/images/back.jpg')`. A relative URL like that
is resolved against the *current page's URL*, not the site root. On `/` it
happened to work. But the old app passed state in the URL, so the battle
page was at something like `/battle/5/45.0`, and the browser went looking
for `/battle/5/static/images/battle.jpg`, got a 404, and drew nothing.

The fix is in [`templates/base.html`](templates/base.html): build the path
with `url_for('static', filename=bg_image)`, which always produces
`/static/images/...` from the site root. Each route passes its own
`bg_image`. The background is also painted on a fixed `body::before`
pseudo-element in [`static/css/style.css`](static/css/style.css) instead of
a `height: 100vh` div, so it no longer gets cut off when the page is taller
than the window.

**Money did not transfer between pages.** The old version passed the balance
through the URL (`/battle/<card1>/<money1>`) and read it back with
`{{ money2 }}` — a variable name the route never actually passed, so the
generated JavaScript came out as `money = ` and threw a syntax error, which
killed the "Back To Packs" button too. The display also used
`{{ "%.2f"|format(money | int) }}`, and `| int` truncated the cents, so
$45.27 showed up as $45.00.

Now money is never in the URL at all. It lives in SQLite, and a Flask
`@app.context_processor` (`inject_globals()` in `app.py`) injects it into
every template automatically, so the header is correct on all four pages and
after any refresh. The `| int` is gone.

---

## Project layout

```
app.py                    routes, including all POST endpoints
cards.py                  loads the CSV, builds rarity pools, generates packs
db.py                     all SQLite queries
schema.sql                database schema
requirements.txt          Flask
data/
  pokemon_dataset.csv     all 120 cards with real market prices
templates/
  base.html               shared layout, nav, money header
  index.html              pack opening
  shop.html               buy/sell
  battle.html             wagering
  collection.html         binder + history
static/
  css/style.css
  js/pack.js              reveal animation only; no game logic
  images/                 1.webp - 120.webp plus backgrounds
instance/
  game.db                 created on first run, not committed
```

---

## Known limitations

- **No accounts.** Your save is tied to a browser session cookie. Clearing
  cookies, or opening the app in a different browser, gives you a new save
  with $50.00. Two people on the same machine in the same browser share one
  save.
- **Not deployed.** Local only. We also left `debug=True` in `app.py`, which
  is fine for development but must not be used on a public server.
- **The secret key is hardcoded** as a fallback in `app.py`. It reads
  `SECRET_KEY` from the environment first, so a real deployment can override
  it, but the default is checked into the repo.
- **Prices are a snapshot.** The CSV was exported once and does not update.
  Real market prices move constantly.
- **Battle is pure price comparison.** It does not use HP, types, attacks or
  weaknesses — just which card is worth more money.
- **The shop shelf is fixed per player.** It's seeded from the player id so
  it doesn't reshuffle on every page load, which also means it never
  restocks with anything new.
- **Money can hit $0.** If you spend everything on packs and have no cards
  worth selling, the only way out is the "Reset save" button in the footer.
- **Pico CSS loads from a CDN,** so the layout needs an internet connection
  the first time. The card images and everything else are local.
- **Reverse holos are not tracked separately.** A reverse holo Tropius and a
  normal Tropius are the same card in your binder, even though they'd be
  different prices in real life.

---

## Credits

Card data and market prices exported from TCGPlayer. Pokemon and the Pokemon
TCG are trademarks of Nintendo / Creatures Inc. / GAME FREAK inc. This is a
non-commercial school project.
