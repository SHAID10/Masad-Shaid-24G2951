import os
import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:
    psycopg = None
    dict_row = None


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "games.db"
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
IS_POSTGRES = urlparse(DATABASE_URL).scheme in {"postgres", "postgresql"}


def _sql(query):
    if IS_POSTGRES:
        return query.replace("?", "%s")
    return query


def _normalize_value(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _normalize_row(row):
    if not row:
        return None
    return {key: _normalize_value(value) for key, value in dict(row).items()}


def get_connection():
    if IS_POSTGRES:
        if psycopg is None:
            raise RuntimeError(
                "psycopg is required when DATABASE_URL points to PostgreSQL."
            )
        return psycopg.connect(DATABASE_URL, row_factory=dict_row)

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    with closing(get_connection()) as connection:
        cursor = connection.cursor()

        if IS_POSTGRES:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS games (
                    id BIGSERIAL PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    genre TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    publisher TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS statistics (
                    id BIGSERIAL PRIMARY KEY,
                    game_id BIGINT NOT NULL,
                    player_count INTEGER NOT NULL,
                    recorded_at TIMESTAMP NOT NULL,
                    CONSTRAINT fk_statistics_game
                        FOREIGN KEY (game_id) REFERENCES games (id) ON DELETE CASCADE
                )
                """
            )
        else:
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
                    ORDER BY s.recorded_at DESC, s.id DESC
                    LIMIT 1
                ), 0) AS latest_player_count,
                COALESCE((
                    SELECT s.recorded_at
                    FROM statistics s
                    WHERE s.game_id = g.id
                    ORDER BY s.recorded_at DESC, s.id DESC
                    LIMIT 1
                ), g.created_at) AS latest_recorded_at
            FROM games g
            ORDER BY LOWER(g.name)
            """
        ).fetchall()
        return [_normalize_row(row) for row in rows]


def get_game(game_id):
    with closing(get_connection()) as connection:
        row = connection.execute(
            _sql("SELECT * FROM games WHERE id = ?"),
            (game_id,),
        ).fetchone()
        return _normalize_row(row)


def add_game(name, genre, platform, publisher):
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        if IS_POSTGRES:
            game_id = cursor.execute(
                """
                INSERT INTO games (name, genre, platform, publisher)
                VALUES (%s, %s, %s, %s)
                RETURNING id
                """,
                (name, genre, platform, publisher),
            ).fetchone()["id"]
        else:
            cursor.execute(
                """
                INSERT INTO games (name, genre, platform, publisher)
                VALUES (?, ?, ?, ?)
                """,
                (name, genre, platform, publisher),
            )
            game_id = cursor.lastrowid
        connection.commit()
        return get_game(game_id)


def add_stat(game_id, player_count, recorded_at):
    with closing(get_connection()) as connection:
        cursor = connection.cursor()
        if IS_POSTGRES:
            stat_id = cursor.execute(
                """
                INSERT INTO statistics (game_id, player_count, recorded_at)
                VALUES (%s, %s, %s)
                RETURNING id
                """,
                (game_id, player_count, recorded_at),
            ).fetchone()["id"]
        else:
            cursor.execute(
                """
                INSERT INTO statistics (game_id, player_count, recorded_at)
                VALUES (?, ?, ?)
                """,
                (game_id, player_count, recorded_at),
            )
            stat_id = cursor.lastrowid
        connection.commit()
        return get_stat(stat_id)


def get_stat(stat_id):
    with closing(get_connection()) as connection:
        row = connection.execute(
            _sql(
                """
                SELECT s.*, g.name AS game_name
                FROM statistics s
                JOIN games g ON g.id = s.game_id
                WHERE s.id = ?
                """
            ),
            (stat_id,),
        ).fetchone()
        return _normalize_row(row)


def get_stats_for_game(game_id):
    with closing(get_connection()) as connection:
        rows = connection.execute(
            _sql(
                """
                SELECT id, game_id, player_count, recorded_at
                FROM statistics
                WHERE game_id = ?
                ORDER BY recorded_at ASC, id ASC
                """
            ),
            (game_id,),
        ).fetchall()
        return [_normalize_row(row) for row in rows]


def get_latest_stat_for_game(game_id):
    with closing(get_connection()) as connection:
        row = connection.execute(
            _sql(
                """
                SELECT id, game_id, player_count, recorded_at
                FROM statistics
                WHERE game_id = ?
                ORDER BY recorded_at DESC, id DESC
                LIMIT 1
                """
            ),
            (game_id,),
        ).fetchone()
        return _normalize_row(row)


def get_latest_stat_date():
    with closing(get_connection()) as connection:
        row = connection.execute(
            "SELECT MAX(recorded_at) AS latest_recorded_at FROM statistics"
        ).fetchone()
        latest_recorded_at = _normalize_row(row)["latest_recorded_at"] if row else None
        if not latest_recorded_at:
            return None
        return datetime.fromisoformat(latest_recorded_at).date()


def get_history(limit=500):
    with closing(get_connection()) as connection:
        rows = connection.execute(
            _sql(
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
                """
            ),
            (limit,),
        ).fetchall()
        return [_normalize_row(row) for row in rows]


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
                COALESCE((SELECT MAX(recorded_at) FROM statistics), NULL) AS latest_update
            """
        ).fetchone()
        return _normalize_row(summary)


def bulk_seed(data):
    """
    Efficiently seeds the database with games and their statistics.
    Expects data to be a list of tuples:
    [(name, genre, platform, publisher, [(player_count, recorded_at), ...]), ...]
    """
    with closing(get_connection()) as connection:
        cursor = connection.cursor()

        for name, genre, platform, publisher, stats in data:
            if IS_POSTGRES:
                # Use ON CONFLICT for Postgres to handle existing games gracefully
                cursor.execute(
                    """
                    INSERT INTO games (name, genre, platform, publisher)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (name) DO UPDATE SET
                        genre = EXCLUDED.genre,
                        platform = EXCLUDED.platform,
                        publisher = EXCLUDED.publisher
                    RETURNING id
                    """,
                    (name, genre, platform, publisher),
                )
                game_id = cursor.fetchone()["id"]
            else:
                # Use INSERT OR IGNORE for SQLite
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO games (name, genre, platform, publisher)
                    VALUES (?, ?, ?, ?)
                    """,
                    (name, genre, platform, publisher),
                )
                if cursor.rowcount == 0:
                    cursor.execute("SELECT id FROM games WHERE name = ?", (name,))
                    game_id = cursor.fetchone()["id"]
                else:
                    game_id = cursor.lastrowid

            # Prepare stats for this game
            stats_to_insert = [(game_id, count, date) for count, date in stats]

            if IS_POSTGRES:
                cursor.executemany(
                    """
                    INSERT INTO statistics (game_id, player_count, recorded_at)
                    VALUES (%s, %s, %s)
                    """,
                    stats_to_insert,
                )
            else:
                cursor.executemany(
                    """
                    INSERT INTO statistics (game_id, player_count, recorded_at)
                    VALUES (?, ?, ?)
                    """,
                    stats_to_insert,
                )

        connection.commit()
