# NewsGlobe

A multi-country news aggregator. Readers pick the countries they care about, and the homepage, search and
recommendations follow that choice.

![Python](https://img.shields.io/badge/Python-3.10--3.13-blue) ![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688)
![React](https://img.shields.io/badge/React-19-61dafb) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon-336791)
![TensorFlow](https://img.shields.io/badge/TensorFlow-CNN-ff6f00)

## Features

**For readers**
- Choose several countries with a searchable picker, and change them any time
- Homepage sections for each chosen country, plus country and category pages
- "Compare coverage" shows how different publishers report the same story
- Recommendations and bookmarks
- Newspaper view, dark mode, Hindi interface, installable app
- Secure accounts

**Behind the scenes**
- RSS collection that separates where a publisher is from and what a story is about
- Duplicate detection with TF-IDF and cosine similarity
- A TensorFlow text CNN for World, Sports, Business and Technology
  (92.21% accuracy on the held-out AG News test set, which is not the same as accuracy on live feeds)
- Old news is deleted automatically, so a small database does not fill up

**For administrators**
- Review window: new stories publish after 10 minutes unless hidden or deleted
- Manage users, articles, sources, countries and models
- Analytics, service monitoring, job history and audit logs

**Also:** a "Free Palestine" link in the top navigation.

## Tech stack
| Layer | Tools |
|---|---|
| Frontend | React, Material UI, React Router, Axios, Vite |
| Backend | Python, FastAPI, JSON-RPC 2.0 services |
| Database | PostgreSQL (Neon) |
| Machine learning | TensorFlow (training), NumPy (predictions), scikit-learn |
| Security | JWT in HttpOnly cookies, CSRF header, bcrypt, role checks on the server |

## Architecture
    React (MUI, Router, Axios) -> API Gateway :8000 (FastAPI, REST, auth, RBAC)
                                     |  JSON-RPC 2.0 (shared token, localhost)
      Collector :8001   Duplicate detection :8002   CNN classifier :8003   Recommender :8004
                                     |
                               Neon PostgreSQL

`source_country` is where the publisher is based. `news_country` / `article_countries` is what the story is about,
detected from its text (`services/collector/geo.py`). The publisher's country is used only for a source explicitly
marked *domestic*, and that is recorded as `method='domestic_feed'`.

## Setup (Python 3.10-3.13, Node 20+)
1. Create a Neon project and copy its connection string.
2. `cp .env.example .env` and fill in `DATABASE_URL`, `JWT_SECRET`, `RPC_TOKEN`.
3. Backend:

        cd backend
        python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
        pip install -r requirements.txt
        python cli.py migrate
        python cli.py seed                  # 249 ISO countries, 35 feeds (all inactive)
        python cli.py create-admin --email you@yourdomain.com     # prompts for a password
        python cli.py verify-sources        # activates only the feeds that respond with valid entries

4. Model: a trained one ships in `backend/models/`. To train your own:
   `sh data/download_dataset.sh && python -m services.classifier.train`
   (the dataset is also needed for retraining from the admin panel; the download script needs a POSIX shell, e.g. Git Bash).
5. Frontend: `cd ../frontend && npm install && npm run build`
6. Run: `cd ../backend && python run.py`, then open http://127.0.0.1:8000
   (for frontend development, also run `npm run dev` and use the Vite URL).

## Admin
Sign in at `/login` with the account from `create-admin`, then open `/admin`. There is no other way to create the
first administrator. Running the command again for an existing email promotes it and resets its password.
Role and status are read from the database on every request.

## Tests
    createdb newsglobe_test
    TEST_DATABASE_URL=postgresql://USER:PASS@localhost/newsglobe_test python -m pytest tests
The target database is **wiped**; its URL must contain `test`. Never point it at production.

## API docs
`/docs` and `/openapi.json` are off by default. Set `ENABLE_DOCS=1` in `.env` to turn them on for local development (this also turns off the Content-Security-Policy header, so do not use it on a public server).

## Old news
News older than `Keep news for (days)` (Admin > Settings, default 30) is deleted automatically, with old logs.
Saved articles are kept. Set 0 to keep everything.

## Deploy free on Render
1. Push this repository to GitHub.
2. In Render choose **New > Blueprint** and select the repository.
3. Set `DATABASE_URL` (Neon connection string).
4. Run `create-admin` and `verify-sources` from your own computer against the same database.

`render.yaml` runs everything in one process (`backend/single.py`) with `requirements-lite.txt`, which has no
TensorFlow. Classification works; retraining must be done on your own computer.

## Deployment notes
- Serve behind HTTPS and set `COOKIE_SECURE=true`.
- Only the gateway should be public. Never expose ports 8001-8004.
- Run one collector instance, and host the services in the same region as your Neon database.
- `run.py` is a simple supervisor; use systemd or containers in production.
- Login rate limiting is held in memory, per gateway process.

## Limits worth knowing
- **Feed URLs are unverified** until you run `verify-sources`. Publishers move and retire feeds.
- **Feed terms:** check each publisher's terms. Only headlines, short feed summaries and links are stored, not full text.
- **Countries without a local source** still show stories about them from other publishers, or a clear empty state.
  Add sources in the admin panel.
- **CNN scope:** trained on AG News (World, Sports, Business, Technology), a 2004-era English corpus provided for
  non-commercial use. Its test score measures that dataset, not today's feeds. Politics, Health, Entertainment and
  Science come from a feed's configured category or an admin's correction. Manual corrections outside the four model
  classes are not learned. Non-English articles are left unclassified. Replace the dataset before commercial use.
- **Country detection** matches names, demonyms and major places. It will miss or misread some stories; admins can correct them.
- **Duplicate detection** compares word overlap, so it will not match rewrites in very different wording or across languages.
- Retraining runs on the collector's job worker, so collection waits until it finishes.
- Reading time covers this site's article page only, not time spent on the publisher's site.

## Forgotten passwords
The app sends no email. Reset a password from a computer connected to the database:
`python cli.py reset-password --email someone@example.com`

## Languages
- Hindi: countries in Hindi headlines are detected and duplicates are compared within Hindi. The CNN is English only,
  so Hindi stories are uncategorised unless their feed has a category.
- The app can be installed from the browser on `localhost` or over HTTPS.

## Removed country
Israel is switched off (migration 002): not selectable, no country page, no label on stories, its feed removed and
articles from publishers based there hidden. Stories that mention it remain. An admin can switch it on again under
Admin > Countries.
