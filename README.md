# PlayerPulse Deployment Notes

This project now supports two database modes:

- Local development: SQLite via `games.db`
- Production deployment: PostgreSQL via `DATABASE_URL`

## Local run

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

If `DATABASE_URL` is not set, the app uses the local SQLite database automatically.

## Vercel deployment

1. Import the GitHub repository into Vercel.
2. Choose the `master` branch as the Production Branch.
3. Add an environment variable named `DATABASE_URL`.
4. Use a hosted PostgreSQL database such as Supabase or Neon.
5. Redeploy after saving the environment variable.

Vercel can run the Flask app directly from `app.py`, so no branch rename is required.

## Recommended database setup

Supabase and Neon both provide PostgreSQL connection strings that work with this app.

Use the full connection string format:

```env
DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DBNAME
```
