import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "games.db"


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS games (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                genre TEXT NOT NULL,
                platform TEXT NOT NULL,
                publisher TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS statistics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                player_count INTEGER NOT NULL,
                recorded_at TEXT NOT NULL,
                FOREIGN KEY (game_id) REFERENCES games (id) ON DELETE CASCADE
            )
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_statistics_game_date
            ON statistics (game_id, recorded_at)
            """
        )
        connection.commit()


def reset_db():
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute("DROP TABLE IF EXISTS statistics")
        cursor.execute("DROP TABLE IF EXISTS games")
        connection.commit()
    init_db()


def get_games():
    with closing(get_connection()) as connection:
        rows = connection.execute(
            """
            SELECT
                g.*,
                COALESCE((
                    SELECT s.player_count
                    FROM statistics s
                    WHERE s.game_id = g.id
                    ORDER BY s.recorded_at DESC
                    LIMIT 1
                ), 0) AS latest_player_count,
                COALESCE((
                    SELECT s.recorded_at
                    FROM statistics s
                    WHERE s.game_id = g.id
                    ORDER BY s.recorded_at DESC
                    LIMIT 1
                ), g.created_at) AS latest_recorded_at
            FROM games g
            ORDER BY g.name COLLATE NOCASE
            """
        ).fetchall()
        return [dict(row) for row in rows]


def get_game(game_id):
    with closing(get_connection()) as connection:
        row = connection.execute(
            "SELECT * FROM games WHERE id = ?",
            (game_id,),
        ).fetchone()
        return dict(row) if row else None


def add_game(name, genre, platform, publisher):
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO games (name, genre, platform, publisher)
            VALUES (?, ?, ?, ?)
            """,
            (name, genre, platform, publisher),
        )
        connection.commit()
        return get_game(cursor.lastrowid)


def add_stat(game_id, player_count, recorded_at):
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO statistics (game_id, player_count, recorded_at)
            VALUES (?, ?, ?)
            """,
            (game_id, player_count, recorded_at),
        )
        connection.commit()
        return get_stat(cursor.lastrowid)


def get_stat(stat_id):
    with closing(get_connection()) as connection:
        row = connection.execute(
            """
            SELECT s.*, g.name AS game_name
            FROM statistics s
            JOIN games g ON g.id = s.game_id
            WHERE s.id = ?
            """,
            (stat_id,),
        ).fetchone()
        return dict(row) if row else None


def get_stats_for_game(game_id):
    with closing(get_connection()) as connection:
        rows = connection.execute(
            """
            SELECT id, game_id, player_count, recorded_at
            FROM statistics
            WHERE game_id = ?
            ORDER BY recorded_at ASC
            """,
            (game_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_latest_stat_for_game(game_id):
    with closing(get_connection()) as connection:
        row = connection.execute(
            """
            SELECT id, game_id, player_count, recorded_at
            FROM statistics
            WHERE game_id = ?
            ORDER BY recorded_at DESC, id DESC
            LIMIT 1
            """,
            (game_id,),
        ).fetchone()
        return dict(row) if row else None


def get_latest_stat_date():
    with closing(get_connection()) as connection:
        row = connection.execute(
            "SELECT MAX(recorded_at) AS latest_recorded_at FROM statistics"
        ).fetchone()
        latest_recorded_at = row["latest_recorded_at"] if row else None
        if not latest_recorded_at:
            return None
        return datetime.fromisoformat(latest_recorded_at).date()


def get_history(limit=500):
    with closing(get_connection()) as connection:
        rows = connection.execute(
            """
            SELECT
                s.id,
                s.game_id,
                g.name AS game_name,
                g.genre,
                g.platform,
                s.player_count,
                s.recorded_at
            FROM statistics s
            JOIN games g ON g.id = s.game_id
            ORDER BY s.recorded_at DESC, s.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_summary():
    with closing(get_connection()) as connection:
        summary = connection.execute(
            """
            WITH latest_stats AS (
                SELECT s1.game_id, s1.player_count
                FROM statistics s1
                JOIN (
                    SELECT game_id, MAX(recorded_at) AS max_recorded_at
                    FROM statistics
                    GROUP BY game_id
                ) recent
                    ON recent.game_id = s1.game_id
                   AND recent.max_recorded_at = s1.recorded_at
            )
            SELECT
                (SELECT COUNT(*) FROM games) AS total_games,
                (SELECT COUNT(*) FROM statistics) AS total_records,
                COALESCE((SELECT SUM(player_count) FROM latest_stats), 0) AS tracked_players,
                COALESCE((SELECT MAX(recorded_at) FROM statistics), '') AS latest_update
            """
        ).fetchone()
        return dict(summary)
