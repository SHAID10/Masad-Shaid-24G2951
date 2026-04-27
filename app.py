from datetime import date
from statistics import mean

from flask import Flask, jsonify, render_template, request

from database import (
    add_game,
    add_stat,
    get_game,
    get_games,
    get_history,
    get_latest_stat_date,
    get_stats_for_game,
    get_summary,
    init_db,
)


app = Flask(__name__)


def ensure_demo_data():
    init_db()
    if get_summary()["total_games"] == 0:
        from seed_data import seed

        seed()
    ensure_daily_updates()


def ensure_daily_updates():
    latest_stat_date = get_latest_stat_date()
    if not latest_stat_date:
        return

    today = date.today()
    if latest_stat_date >= today:
        return

    from seed_data import append_daily_updates

    append_daily_updates(today)


def compute_trend(stats):
    if len(stats) < 2:
        return "Insufficient Data"

    last_seven = stats[-7:]
    midpoint = max(1, len(last_seven) // 2)
    earlier = [item["player_count"] for item in last_seven[:midpoint]]
    later = [item["player_count"] for item in last_seven[midpoint:]]
    earlier_avg = mean(earlier)
    later_avg = mean(later)
    delta = later_avg - earlier_avg
    threshold = max(2500, earlier_avg * 0.03)

    if delta > threshold:
        return "Increasing"
    if delta < -threshold:
        return "Decreasing"
    return "Stable"


def filter_stats_by_range(stats, start_date=None, end_date=None):
    filtered = []
    for item in stats:
        recorded_date = item["recorded_at"][:10]
        if start_date and recorded_date < start_date:
            continue
        if end_date and recorded_date > end_date:
            continue
        filtered.append(item)
    return filtered


def parse_date_range():
    start_date = request.args.get("start_date", "").strip() or None
    end_date = request.args.get("end_date", "").strip() or None

    for value in (start_date, end_date):
        if value:
            date.fromisoformat(value)

    if start_date and end_date and start_date > end_date:
        raise ValueError("Start date must be before end date")

    return start_date, end_date


def build_analysis(game_id, start_date=None, end_date=None):
    game = get_game(game_id)
    stats = filter_stats_by_range(get_stats_for_game(game_id), start_date, end_date)
    if not game:
        return None

    counts = [item["player_count"] for item in stats]
    return {
        "game": game,
        "count": len(counts),
        "average": round(mean(counts), 2) if counts else 0,
        "max": max(counts) if counts else 0,
        "min": min(counts) if counts else 0,
        "latest": counts[-1] if counts else 0,
        "trend": compute_trend(stats),
        "start_date": start_date,
        "end_date": end_date,
    }


def build_comparison(start_date=None, end_date=None, limit=10):
    comparison = []
    for game in get_games():
        stats = filter_stats_by_range(get_stats_for_game(game["id"]), start_date, end_date)
        if not stats:
            continue

        counts = [item["player_count"] for item in stats]
        comparison.append(
            {
                "game_id": game["id"],
                "name": game["name"],
                "average": round(mean(counts), 2),
                "latest": counts[-1],
                "max": max(counts),
            }
        )

    comparison.sort(key=lambda item: item["average"], reverse=True)
    return comparison[:limit]


@app.route("/")
def index():
    ensure_demo_data()
    return render_template("index.html", summary=get_summary(), games=get_games()[:6])


@app.route("/dashboard")
def dashboard():
    ensure_demo_data()
    games = get_games()
    selected_game = games[0] if games else None
    initial_analysis = build_analysis(selected_game["id"]) if selected_game else None
    return render_template(
        "dashboard.html",
        games=games,
        selected_game=selected_game,
        initial_analysis=initial_analysis,
    )


@app.route("/history")
def history():
    ensure_demo_data()
    return render_template("history.html", records=get_history(), games=get_games())


@app.route("/add-data")
def add_data():
    ensure_demo_data()
    return render_template("add_data.html", games=get_games())


@app.get("/api/games")
def api_get_games():
    ensure_demo_data()
    return jsonify(get_games())


@app.post("/api/games")
def api_add_game():
    payload = request.get_json(silent=True) or request.form
    required_fields = ("name", "genre", "platform", "publisher")
    missing = [field for field in required_fields if not payload.get(field)]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    try:
        game = add_game(
            payload["name"].strip(),
            payload["genre"].strip(),
            payload["platform"].strip(),
            payload["publisher"].strip(),
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(game), 201


@app.get("/api/stats/<int:game_id>")
def api_get_stats(game_id):
    ensure_demo_data()
    if not get_game(game_id):
        return jsonify({"error": "Game not found"}), 404
    try:
        start_date, end_date = parse_date_range()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(filter_stats_by_range(get_stats_for_game(game_id), start_date, end_date))


@app.post("/api/stats")
def api_add_stats():
    ensure_demo_data()
    payload = request.get_json(silent=True) or request.form
    required_fields = ("game_id", "player_count", "recorded_at")
    missing = [field for field in required_fields if not payload.get(field)]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    try:
        game_id = int(payload.get("game_id"))
    except (TypeError, ValueError):
        return jsonify({"error": "Game ID must be numeric"}), 400

    game = get_game(game_id)
    if not game:
        return jsonify({"error": "Game not found"}), 404

    try:
        stat = add_stat(
            game_id,
            int(payload["player_count"]),
            payload["recorded_at"],
        )
    except ValueError:
        return jsonify({"error": "Player count must be numeric"}), 400
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(stat), 201


@app.get("/api/analysis/<int:game_id>")
def api_analysis(game_id):
    ensure_demo_data()
    try:
        start_date, end_date = parse_date_range()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    analysis = build_analysis(game_id, start_date, end_date)
    if not analysis:
        return jsonify({"error": "Game not found"}), 404
    analysis["series"] = filter_stats_by_range(get_stats_for_game(game_id), start_date, end_date)
    return jsonify(analysis)


@app.get("/api/comparison")
def api_comparison():
    ensure_demo_data()
    try:
        start_date, end_date = parse_date_range()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(build_comparison(start_date, end_date))


if __name__ == "__main__":
    ensure_demo_data()
    app.run(debug=True)
