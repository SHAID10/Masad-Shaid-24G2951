import random
from datetime import date, datetime, time, timedelta

from database import (
    add_game,
    add_stat,
    get_games,
    get_latest_stat_for_game,
    init_db,
    reset_db,
    bulk_seed,
)


random.seed(42)


GAMES = [
    ("Counter-Strike 2", "FPS", "PC", "Valve", 880000, 0.04),
    ("Fortnite", "Battle Royale", "PC / Console", "Epic Games", 2400000, 0.03),
    ("League of Legends", "MOBA", "PC", "Riot Games", 1700000, 0.02),
    ("VALORANT", "FPS", "PC", "Riot Games", 920000, 0.05),
    ("Dota 2", "MOBA", "PC", "Valve", 620000, -0.02),
    ("Apex Legends", "Battle Royale", "PC / Console", "EA", 410000, 0.01),
    ("Call of Duty: Warzone", "FPS", "PC / Console", "Activision", 680000, 0.02),
    ("Minecraft", "Sandbox", "Multi-platform", "Mojang", 1500000, 0.01),
    ("Roblox", "UGC Platform", "Multi-platform", "Roblox", 2200000, 0.03),
    ("PUBG: Battlegrounds", "Battle Royale", "PC / Console", "Krafton", 310000, -0.01),
    ("Genshin Impact", "RPG", "PC / Mobile / Console", "HoYoverse", 540000, 0.02),
    ("World of Warcraft", "MMORPG", "PC", "Blizzard", 290000, 0.01),
    ("Final Fantasy XIV", "MMORPG", "PC / Console", "Square Enix", 260000, 0.03),
    ("Helldivers 2", "Co-op Shooter", "PC / PS5", "Sony", 180000, -0.03),
    ("Destiny 2", "Looter Shooter", "PC / Console", "Bungie", 140000, -0.02),
    ("Rocket League", "Sports", "PC / Console", "Epic Games", 210000, 0.01),
    ("EA Sports FC 25", "Sports", "PC / Console", "EA", 190000, 0.02),
    ("Rainbow Six Siege", "Tactical FPS", "PC / Console", "Ubisoft", 125000, 0.01),
    ("Overwatch 2", "Hero Shooter", "PC / Console", "Blizzard", 230000, 0.00),
    ("Marvel Rivals", "Hero Shooter", "PC / Console", "NetEase", 350000, 0.04),
    ("Path of Exile", "ARPG", "PC / Console", "Grinding Gear Games", 95000, 0.01),
    ("Warframe", "Action RPG", "PC / Console", "Digital Extremes", 85000, 0.02),
    ("Sea of Thieves", "Adventure", "PC / Console", "Xbox Game Studios", 76000, 0.01),
    ("Baldur's Gate 3", "RPG", "PC / Console", "Larian Studios", 112000, -0.01),
    ("Monster Hunter Wilds", "Action RPG", "PC / Console", "Capcom", 440000, 0.05),
    ("Palworld", "Survival", "PC / Console", "Pocketpair", 205000, -0.02),
    ("Teamfight Tactics", "Auto Battler", "PC / Mobile", "Riot Games", 270000, 0.02),
    ("Dead by Daylight", "Horror", "PC / Console", "Behaviour", 66000, 0.01),
    ("The Elder Scrolls Online", "MMORPG", "PC / Console", "Bethesda", 71000, 0.00),
    ("Honkai: Star Rail", "RPG", "PC / Mobile", "HoYoverse", 320000, 0.03),
]

GAME_PROFILES = {
    name: {
        "genre": genre,
        "platform": platform,
        "publisher": publisher,
        "base_count": base_count,
        "growth_bias": growth_bias,
    }
    for name, genre, platform, publisher, base_count, growth_bias in GAMES
}


def build_daily_value(base_count, growth_bias, day_index):
    wave = 1 + 0.06 * (1 if day_index % 7 in (4, 5, 6) else -0.3)
    trend = 1 + growth_bias * (day_index / 29)
    volatility = 1 + random.uniform(-0.045, 0.045)
    return max(1000, int(base_count * wave * trend * volatility))


def build_next_daily_value(previous_count, base_count, growth_bias, current_date):
    weekday_wave = 1.04 if current_date.weekday() in (4, 5, 6) else 0.985
    directional_drift = 1 + growth_bias * 0.08
    base_pull = 1 + ((base_count - previous_count) / max(base_count, 1)) * 0.03
    volatility = 1 + random.uniform(-0.03, 0.03)
    return max(1000, int(previous_count * weekday_wave * directional_drift * base_pull * volatility))


def seed():
    reset_db()
    end_date = date.today()
    start_date = end_date - timedelta(days=29)

    all_data = []
    for name, genre, platform, publisher, base_count, growth_bias in GAMES:
        game_stats = []
        for offset in range(30):
            current_day = start_date + timedelta(days=offset)
            recorded_at = datetime.combine(current_day, time(hour=18, minute=0)).isoformat()
            player_count = build_daily_value(base_count, growth_bias, offset)
            game_stats.append((player_count, recorded_at))
        all_data.append((name, genre, platform, publisher, game_stats))

    bulk_seed(all_data)


def append_daily_updates(target_date=None):
    target_date = target_date or date.today()

    for game in get_games():
        latest_stat = get_latest_stat_for_game(game["id"])
        if not latest_stat:
            continue

        latest_date = datetime.fromisoformat(latest_stat["recorded_at"]).date()
        current_count = latest_stat["player_count"]
        profile = GAME_PROFILES.get(game["name"])
        if not profile:
            profile = {
                "base_count": max(current_count, 1000),
                "growth_bias": 0.0,
            }

        next_date = latest_date + timedelta(days=1)
        while next_date <= target_date:
            current_count = build_next_daily_value(
                current_count,
                profile["base_count"],
                profile["growth_bias"],
                next_date,
            )
            recorded_at = datetime.combine(next_date, time(hour=18, minute=0)).isoformat()
            add_stat(game["id"], current_count, recorded_at)
            next_date += timedelta(days=1)


if __name__ == "__main__":
    init_db()
    seed()
    print("Seeded games.db with 30 games and 30 days of history per game.")
