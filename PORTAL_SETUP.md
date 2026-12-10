# Client portal setup

The public site and direct WhatsApp/email requests continue without database storage. Account registration, admin, messages, saved bookings and visitor analytics are gated until a dedicated durable database is configured. Never reuse the database of an unrelated project. Render allows only one active free PostgreSQL database per workspace and free instances expire; use a dedicated external PostgreSQL database or an approved paid persistent storage option.

1. Set the Render build command to `pip install -r requirements.txt && python -m py_compile server.py portal.py`.
2. Set `DATABASE_URL` to the dedicated PostgreSQL connection URI, including appropriate TLS configuration, and `CCH_ADMIN_PASSWORD` to a strong private password (14 characters minimum). Do not commit secrets. Alternatively, mount a persistent disk and set `CCH_DURABLE_DB_PATH` to a SQLite file on it; never point at an ephemeral Render directory. Redeploy.
3. Check `/portal/status`: `ready: true`, `admin_ready: true`. Admin signs in at `/admin/login` with the configured password. Clients create accounts at `/register`. Test with two fictional accounts before collecting real data.
4. Review the privacy notice, retention requirements, backups, account recovery and email verification before production. Analytics are opt-in; visitor counts measure browsers not identified guests. Chat is private asynchronous messaging with refresh, not websocket live chat. No email verification, password reset or push notifications are configured.

Local development only: set `CCH_DURABLE_DB_PATH=./test.sqlite3`, `CCH_ADMIN_PASSWORD` to a local secret, `CCH_LOCAL_DEV=1` and run `python server.py`. Do not set `CCH_LOCAL_DEV` in public hosting. Exclude test databases and private data from commits.
