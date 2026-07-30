"""
Pokemon Pack Simulator -- ESAP final project.

Run it with:
    pip install -r requirements.txt
    python app.py
then open http://127.0.0.1:5000

How money works
---------------
The first version of this project passed money around inside the URL
(/battle/<card>/<money>), which broke as soon as you refreshed the page and
lost the cents because of an `| int` filter. Now every player gets a random
id stored in their Flask session cookie, and their balance lives in the
SQLite database. Nothing about money is kept in the URL any more, so it is
the same on every page and it survives restarting the server.
"""

import os
import random
import uuid

from flask import (
    Flask, jsonify, redirect, render_template, request, session, url_for
)

import cards
import db

app = Flask(__name__)

# Needed to sign the session cookie. Set a real value in the environment
# if this is ever deployed publicly.
app.secret_key = os.environ.get("SECRET_KEY", "esap-pitch-black-dev-key")

app.teardown_appcontext(db.close_db)

# Create instance/game.db and its tables if they are not there yet. This runs
# at import time so the app also works when started with `flask run`, not
# just with `python app.py`.
db.init_db()

# Percentages the shop trades at. It buys low and sells high, like a real one.
SHOP_BUY_RATE = 0.80    # you get 80% of market when you sell a card
SHOP_SELL_RATE = 1.20   # you pay 120% of market when you buy a single

# Battle wager options.
WAGERS = [1.00, 5.00, 10.00, 25.00]


def current_player():
    """Return the id of the player using this browser session."""
    if "player_id" not in session:
        session["player_id"] = uuid.uuid4().hex
        session.permanent = True
    player_id = session["player_id"]
    db.get_player(player_id)  # makes sure the row exists
    return player_id


@app.context_processor
def inject_globals():
    """
    Anything returned here is available in every template without each
    route having to pass it in. This is what makes the money in the header
    correct on all four pages.
    """
    player_id = current_player()
    player = db.get_player(player_id)
    return {
        "money": player["money"],
        "player": player,
        "pack_price": cards.PACK_PRICE,
        "total_cards": len(cards.CARDS),
        # Default page background. Individual routes override this by
        # passing their own bg_image to render_template -- values passed
        # to render_template take priority over a context processor.
        "bg_image": "images/back.jpg",
    }


# ------------------------------------------------------------------ pages

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/collection")
def collection():
    player_id = current_player()
    owned = db.get_collection(player_id)

    # Build a list of all 120 cards, marking which ones the player has.
    binder = []
    for number in sorted(cards.CARDS):
        card = dict(cards.CARDS[number])
        card["copies"] = owned.get(number, 0)
        binder.append(card)

    portfolio = round(
        sum(cards.CARDS[n]["price"] * c for n, c in owned.items()), 2
    )

    return render_template(
        "collection.html",
        binder=binder,
        unique_owned=len(owned),
        total_owned=sum(owned.values()),
        portfolio=portfolio,
        history=db.get_history(player_id),
    )


@app.route("/shop")
def shop():
    player_id = current_player()
    owned = db.get_collection(player_id)

    # Cards the player owns, most valuable first -- these are sellable.
    sellable = []
    for number, copies in owned.items():
        card = dict(cards.CARDS[number])
        card["copies"] = copies
        card["sell_price"] = round(card["price"] * SHOP_BUY_RATE, 2)
        sellable.append(card)
    sellable.sort(key=lambda c: c["price"], reverse=True)

    # A rotating shelf of singles for sale. Seeded by player id so the
    # stock stays the same for a given player instead of changing on every
    # page load.
    rng = random.Random(player_id)
    shelf_numbers = rng.sample(sorted(cards.CARDS), 8)
    shelf = []
    for number in shelf_numbers:
        card = dict(cards.CARDS[number])
        card["buy_price"] = round(card["price"] * SHOP_SELL_RATE, 2)
        card["owned"] = owned.get(number, 0)
        shelf.append(card)
    shelf.sort(key=lambda c: c["buy_price"])

    return render_template(
        "shop.html", sellable=sellable, shelf=shelf,
        bg_image="images/poke.jpg",
    )


@app.route("/battle")
def battle():
    player_id = current_player()
    owned = db.get_collection(player_id)

    roster = []
    for number, copies in owned.items():
        card = dict(cards.CARDS[number])
        card["copies"] = copies
        roster.append(card)
    # Strongest first so the obvious pick is at the top.
    roster.sort(
        key=lambda c: (cards.rarity_rank(c["rarity"]), c["price"]), reverse=True
    )

    # The result of the last fight comes back as query-string arguments
    # from the /battle/fight redirect, so refreshing does not re-run it.
    result = request.args.get("result")
    mine = cards.CARDS.get(request.args.get("mine", type=int))
    theirs = cards.CARDS.get(request.args.get("theirs", type=int))

    return render_template(
        "battle.html", roster=roster, wagers=WAGERS,
        result=result, mine=mine, theirs=theirs,
        wager=request.args.get("wager"),
        bg_image="images/battle.jpg",
    )


# --------------------------------------------------------- POST endpoints

@app.post("/api/open-pack")
def api_open_pack():
    """
    The main POST endpoint.

    It charges the player, rolls a 10-card pack on the server using the
    rarity pools from the CSV, writes every card into the collection table,
    logs the purchase, and returns the pack as JSON for the reveal
    animation. All of the randomness happens here rather than in the
    browser, so a player cannot edit the JavaScript to give themselves
    a Mega Darkrai.
    """
    player_id = current_player()
    money = db.get_money(player_id)

    if money < cards.PACK_PRICE:
        return jsonify({
            "ok": False,
            "error": f"You need ${cards.PACK_PRICE:.2f} to buy a pack. "
                     f"Sell some cards in the shop.",
            "money": money,
        }), 400

    numbers = cards.generate_pack()

    balance = db.change_money(
        player_id, -cards.PACK_PRICE, "Bought a pack", "Pitch Black booster"
    )
    db.add_cards(player_id, numbers)
    db.bump_stat(player_id, "packs_opened")

    pack = cards.hydrate(numbers)
    for card in pack:
        card["image_url"] = url_for("static", filename=card["image"])
        card["rank"] = cards.rarity_rank(card["rarity"])

    # The hit is the last card in the list.
    hit = pack[-1]

    return jsonify({
        "ok": True,
        "pack": pack,
        "hit": hit,
        "value": cards.pack_value(numbers),
        "money": balance,
        "wrapper": url_for("static", filename="images/pack.webp"),
    })


@app.post("/shop/sell")
def shop_sell():
    """Sell one copy of a card for 80% of its market price."""
    player_id = current_player()
    number = request.form.get("card_number", type=int)

    if number not in cards.CARDS:
        return redirect(url_for("shop", msg="That card does not exist."))

    if not db.remove_card(player_id, number):
        return redirect(url_for("shop", msg="You do not own that card."))

    card = cards.CARDS[number]
    payout = round(card["price"] * SHOP_BUY_RATE, 2)
    db.change_money(player_id, payout, "Sold a card", card["name"])

    return redirect(url_for(
        "shop", msg=f"Sold {card['name']} for ${payout:.2f}."
    ))


@app.post("/shop/buy")
def shop_buy():
    """Buy a single card for 120% of its market price."""
    player_id = current_player()
    number = request.form.get("card_number", type=int)

    if number not in cards.CARDS:
        return redirect(url_for("shop", msg="That card does not exist."))

    card = cards.CARDS[number]
    price = round(card["price"] * SHOP_SELL_RATE, 2)

    if db.get_money(player_id) < price:
        return redirect(url_for(
            "shop", msg=f"You cannot afford {card['name']} (${price:.2f})."
        ))

    db.change_money(player_id, -price, "Bought a card", card["name"])
    db.add_cards(player_id, [number])

    return redirect(url_for(
        "shop", msg=f"Bought {card['name']} for ${price:.2f}."
    ))


@app.post("/battle/fight")
def battle_fight():
    """
    Wager money and put one of your cards up against a random opponent.
    Whichever card has the higher market price wins the pot. Ties refund
    the wager. The opponent's card is picked from a similar price bracket
    so battles are not automatically decided.
    """
    player_id = current_player()
    number = request.form.get("card_number", type=int)
    wager = request.form.get("wager", type=float)

    if number not in cards.CARDS:
        return redirect(url_for("battle", msg="Pick a card first."))

    if wager not in WAGERS:
        return redirect(url_for("battle", msg="Pick a valid wager."))

    owned = db.get_collection(player_id)
    if owned.get(number, 0) < 1:
        return redirect(url_for("battle", msg="You do not own that card."))

    if db.get_money(player_id) < wager:
        return redirect(url_for("battle", msg="You cannot cover that wager."))

    mine = cards.CARDS[number]

    # Opponent draws from cards worth between half and double ours, so a
    # cheap common is not guaranteed to lose to a chase card every time.
    low, high = mine["price"] * 0.5, mine["price"] * 2.0
    bracket = [
        n for n, c in cards.CARDS.items() if low <= c["price"] <= high
    ] or list(cards.CARDS)
    theirs = cards.CARDS[random.choice(bracket)]

    if mine["price"] > theirs["price"]:
        result, delta = "win", wager
        db.bump_stat(player_id, "battles_won")
    elif mine["price"] < theirs["price"]:
        result, delta = "loss", -wager
        db.bump_stat(player_id, "battles_lost")
    else:
        result, delta = "tie", 0.0

    if delta:
        db.change_money(
            player_id, delta, f"Battle {result}",
            f"{mine['name']} vs {theirs['name']}",
        )

    return redirect(url_for(
        "battle",
        result=result,
        mine=mine["number"],
        theirs=theirs["number"],
        wager=f"{wager:.2f}",
    ))


@app.post("/reset")
def reset():
    """Start over with $50.00 and an empty binder."""
    db.reset_player(current_player())
    return redirect(url_for("home"))


if __name__ == "__main__":
    import os
    # Get port from Railway environment variables, defaulting to 5000 locally
    port = int(os.environ.get("PORT", 5000))
    # Must bind to 0.0.0.0 to accept public external traffic
    app.run(host='0.0.0.0', port=port)
