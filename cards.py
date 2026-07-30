"""
cards.py -- loads the Pitch Black card list from data/pokemon_dataset.csv
and handles all of the pack-opening randomness.

The CSV came from TCGPlayer and has one row per card with its real
market price, so every price in the app is a real price.
"""

import csv
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "data", "pokemon_dataset.csv")

# How much a booster pack costs the player.
PACK_PRICE = 5.00

# Every pack holds 10 cards. The first 9 are filler and the last one is
# the "hit" slot -- the card everybody actually cares about.
PACK_SIZE = 10

# Odds for the hit slot, in percent. These are our own estimates.
# (For reference, the published rates from a 753-pack sample are
#  MHR 0.13, SIR 0.80, UR 3.60, IR 11.60, Double Rare 25.00, Rare 53.40.
#  Swap the numbers below if you want the app to match those exactly.)
HIT_ODDS = [
    ("Mega Hyper Rare", 0.09),
    ("Special Illustration Rare", 1.25),
    ("Ultra Rare", 8.30),
    ("Illustration Rare", 11.01),
    ("Double Rare", 21.02),
    ("Rare", 58.33),
]

# The 9 filler cards: 4 commons, 3 uncommons, 2 reverse holos.
FILLER_SLOTS = [
    ("Common", 4),
    ("Uncommon", 3),
    ("Reverse", 2),
]


def _clean_name(raw):
    """'Fomantis - 003/084' -> 'Fomantis'"""
    return raw.split(" - ")[0].strip()


def _clean_price(raw):
    """'$12.34 ' -> 12.34"""
    return float(raw.replace("$", "").replace(",", "").strip())


def load_cards():
    """Read the CSV and return {card_number: card_dict}."""
    cards = {}
    # utf-8-sig strips the byte-order mark the spreadsheet export left behind.
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            number = row["Number"].strip()
            if not number:
                continue  # the "Code Card" row has no number, skip it
            n = int(number)
            cards[n] = {
                "number": n,
                "name": _clean_name(row["Product Name"]),
                "rarity": row["Rarity"].strip(),
                "printing": row["Printing"].strip(),
                "price": _clean_price(row["Market Price"]),
                "image": f"images/{n}.webp",
            }
    return cards


CARDS = load_cards()

# Group the card numbers by rarity so the pack generator can draw from pools.
POOLS = {}
for _card in CARDS.values():
    POOLS.setdefault(_card["rarity"], []).append(_card["number"])

# A reverse holo can be any non-ex card from the main set (numbers 1-84).
POOLS["Reverse"] = [
    n for n in sorted(CARDS)
    if n <= 84 and CARDS[n]["rarity"] in ("Common", "Uncommon", "Rare")
]

# Highest rarity first -- used for sorting and for deciding what counts as a hit.
RARITY_ORDER = [
    "Common",
    "Uncommon",
    "Rare",
    "Double Rare",
    "Illustration Rare",
    "Ultra Rare",
    "Special Illustration Rare",
    "Mega Hyper Rare",
]


def rarity_rank(rarity):
    """Bigger number = rarer. Unknown rarities sort to the bottom."""
    if rarity in RARITY_ORDER:
        return RARITY_ORDER.index(rarity)
    return -1


def roll_hit_rarity():
    """Pick the rarity of the hit slot using HIT_ODDS."""
    roll = random.uniform(0, sum(weight for _, weight in HIT_ODDS))
    for rarity, weight in HIT_ODDS:
        roll -= weight
        if roll <= 0:
            return rarity
    return HIT_ODDS[-1][0]


def generate_pack():
    """
    Build one 10-card pack and return a list of card numbers.
    The hit is always last so the reveal saves the best card for the end.
    """
    pack = []

    for pool_name, count in FILLER_SLOTS:
        pool = POOLS[pool_name]
        # random.sample avoids pulling the same card twice in one slot group
        pack.extend(random.sample(pool, min(count, len(pool))))

    hit_rarity = roll_hit_rarity()
    pack.append(random.choice(POOLS[hit_rarity]))

    return pack


def hydrate(numbers):
    """Turn a list of card numbers into a list of full card dictionaries."""
    return [CARDS[n] for n in numbers if n in CARDS]


def pack_value(numbers):
    """Total market value of a list of card numbers."""
    return round(sum(CARDS[n]["price"] for n in numbers if n in CARDS), 2)
