# Cloud Server

## Stack

Python 3.12, FastAPI, SQLAlchemy async, PostgreSQL, Alembic, Jinja2 server-rendered HTML, and private S3-compatible object storage.

## Local development

1. Create a virtual environment and install requirements:

   python -m venv .venv
   . .venv/bin/activate
   pip install -r requirements.txt

2. Copy .env.example to .env and configure DATABASE_URL and all S3 settings.
3. Start PostgreSQL separately, or use the deployment Docker Compose stack.
4. Apply migrations:

   alembic upgrade head

5. Create the single owner account:

   python scripts/bootstrap_owner.py --email you@example.com\n\n   The command prompts for the password twice so it is not placed in shell history or process arguments.

6. Start the API from the server directory:

   uvicorn app.main:app --reload

7. Open /login and sign in.

The first migration creates the initial schema from SQLAlchemy metadata. For future schema changes, add explicit Alembic revisions and test upgrades/downgrades before deploying.

## Production notes

- Never commit .env or cloud credentials.
- The S3 bucket must be private and reachable by both the server (for HEAD/delete/presign) and the desktop client (for presigned PUT).
- Apply deployment/s3-lifecycle.json to the bucket.
- Configure the host retention timer in deployment/README.md.
- Set COOKIE_SECURE=true behind HTTPS.
- Provision exactly one owner account through the CLI; no public registration route exists.
