"""
db.py -- all of the SQLite code lives here.

The database file is instance/game.db. Because it is a real file on disk,
money and collections survive restarting the server, which is the
"persistent data store" requirement.
"""

import os
import sqlite3

from flask import g

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "instance", "game.db")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# This safely builds the path to schema.sql in your root folder
SCHEMA_PATH = os.path.join(BASE_DIR, 'schema.sql')

STARTING_MONEY = 50.00


def get_db():
    """Open one connection per request and reuse it."""
    if "db" not in g:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row  # lets us use row["money"]
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(exception=None):
    """Called automatically when the request finishes."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create the tables if the database file does not exist yet."""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    fresh = not os.path.exists(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        if fresh:
            with open(SCHEMA_PATH, encoding="utf-8") as f:
                conn.executescript(f.read())
            conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------- players

def get_player(player_id):
    """Fetch a player row, creating it the first time we see this id."""
    db = get_db()
    row = db.execute("SELECT * FROM players WHERE id = ?", (player_id,)).fetchone()
    if row is None:
        db.execute(
            "INSERT INTO players (id, money) VALUES (?, ?)",
            (player_id, STARTING_MONEY),
        )
        db.commit()
        row = db.execute("SELECT * FROM players WHERE id = ?", (player_id,)).fetchone()
    return row


def get_money(player_id):
    return get_player(player_id)["money"]


def change_money(player_id, amount, action, detail=""):
    """
    Add `amount` to the player's balance (use a negative number to spend)
    and write a row into the history log. Returns the new balance.
    """
    db = get_db()
    player = get_player(player_id)
    new_balance = round(player["money"] + amount, 2)

    db.execute("UPDATE players SET money = ? WHERE id = ?", (new_balance, player_id))
    db.execute(
        "INSERT INTO history (player_id, action, detail, amount, balance)"
        " VALUES (?, ?, ?, ?, ?)",
        (player_id, action, detail, round(amount, 2), new_balance),
    )
    db.commit()
    return new_balance


def bump_stat(player_id, column, by=1):
    """Increment one of the counter columns on the players table."""
    if column not in ("packs_opened", "battles_won", "battles_lost"):
        raise ValueError(f"not a stat column: {column}")
    db = get_db()
    get_player(player_id)
    db.execute(
        f"UPDATE players SET {column} = {column} + ? WHERE id = ?", (by, player_id)
    )
    db.commit()


# ------------------------------------------------------------- collection

def add_cards(player_id, card_numbers):
    """Add cards to a player's collection, stacking duplicates."""
    db = get_db()
    for number in card_numbers:
        db.execute(
            "INSERT INTO collection (player_id, card_number, copies)"
            " VALUES (?, ?, 1)"
            " ON CONFLICT (player_id, card_number)"
            " DO UPDATE SET copies = copies + 1",
            (player_id, number),
        )
    db.commit()


def remove_card(player_id, card_number):
    """
    Remove one copy of a card. Returns True if a copy was actually removed,
    False if the player did not own it.
    """
    db = get_db()
    row = db.execute(
        "SELECT copies FROM collection WHERE player_id = ? AND card_number = ?",
        (player_id, card_number),
    ).fetchone()

    if row is None or row["copies"] < 1:
        return False

    if row["copies"] == 1:
        db.execute(
            "DELETE FROM collection WHERE player_id = ? AND card_number = ?",
            (player_id, card_number),
        )
    else:
        db.execute(
            "UPDATE collection SET copies = copies - 1"
            " WHERE player_id = ? AND card_number = ?",
            (player_id, card_number),
        )
    db.commit()
    return True


def get_collection(player_id):
    """Return {card_number: copies} for everything the player owns."""
    db = get_db()
    rows = db.execute(
        "SELECT card_number, copies FROM collection"
        " WHERE player_id = ? AND copies > 0",
        (player_id,),
    ).fetchall()
    return {row["card_number"]: row["copies"] for row in rows}


def get_history(player_id, limit=15):
    db = get_db()
    return db.execute(
        "SELECT * FROM history WHERE player_id = ? ORDER BY id DESC LIMIT ?",
        (player_id, limit),
    ).fetchall()


def reset_player(player_id):
    """Wipe a player back to the starting state."""
    db = get_db()
    db.execute("DELETE FROM collection WHERE player_id = ?", (player_id,))
    db.execute("DELETE FROM history WHERE player_id = ?", (player_id,))
    db.execute(
        "UPDATE players SET money = ?, packs_opened = 0,"
        " battles_won = 0, battles_lost = 0 WHERE id = ?",
        (STARTING_MONEY, player_id),
    )
    db.commit()
