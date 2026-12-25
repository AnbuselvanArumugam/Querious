# Configuration and deployment

## Settings

Copy `backend/.env.example` to `backend/.env`. Only `GROQ_API_KEY` and `LLM_MODEL` are needed.

| Setting | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | | Your key from https://console.groq.com/keys |
| `LLM_MODEL` | | The model for every AI call. `.env.example` sets `openai/gpt-oss-120b` |
| `FIREBASE_PROJECT_ID`, `FIREBASE_API_KEY`, `FIREBASE_AUTH_DOMAIN` | | Switch accounts on. See [Login](login.md) |
| `ACCOUNT_TTL_DAYS` | 30 | Time before the unused data of an account is deleted |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` | | Optional MySQL source |
| `ALLOWED_ORIGINS` | `http://localhost:5173`, `http://127.0.0.1:5173` | Websites that may call the API |
| `ALLOWED_HOSTS` | `localhost`, `127.0.0.1`, `[::1]` | Addresses the server answers to. The `Dockerfile` sets `*` |
| `API_DOCS` | true | The page at `/docs`. The `Dockerfile` switches it off |
| `DATA_DIR` | `backend/data` | Where sessions are stored |
| `MAX_UPLOAD_MB` | 25 | Largest upload |
| `MAX_ROWS_PER_TABLE` | 500000 | Largest table |
| `MAX_RESULT_ROWS` | 5000 | Rows returned by a query |
| `MAX_RESULT_MB` | 5 | Largest result of a query |
| `QUERY_TIMEOUT_SECONDS` | 15 | Longest query |
| `SESSION_MEMORY_MB` | 512 | DuckDB memory for each session |
| `WORKER_MEMORY_MB` | 1536 | Total memory for each session process |
| `SESSION_DISK_MB` | 500 | Stored data for each session, and separately the temporary space of a query |
| `MAX_AWAKE_SESSIONS` | 8 | Session processes running at once |
| `MAX_SESSIONS` | 200 | Sessions stored at once |
| `SESSIONS_PER_HOUR` | 20 | New sessions for each visitor. Not counted on your own computer |
| `CLIENT_IP_HEADER` | | Header with the visitor's address behind a proxy. `X-Real-IP` on Railway |
| `SESSION_TTL_HOURS` | 72 | Time before an unused session is deleted |
| `QUESTIONS_PER_MINUTE` | 20 | Limit for each session |
| `QUESTIONS_PER_VISITOR` | 200 | Limit for each visitor in a day. Not counted on your own computer |
| `QUESTIONS_PER_DAY` | 2000 | Limit for the whole server |

The frontend has one setting, `VITE_API_URL` in `frontend/.env`: the backend address.

## Use a MySQL database

Set the `DB_` values. New sessions then start with a copy of that database instead of the sample.
Use an account that can only read:

```sql
CREATE USER 'querious_reader'@'%' IDENTIFIED BY 'choose-a-password';
GRANT SELECT ON northwind.* TO 'querious_reader'@'%';
```

`backend/sample_data/northwind_mysql.sql` creates the sample tables. It expects a database called
`northwind` to exist.

## Deploy

### 1. Backend on Railway

1. Create a service from the repository and set its **Root Directory** to `/backend`. Railway finds
   the `Dockerfile` there.
2. Add a volume with the mount path `/data`. Without it, every deploy deletes all sessions.
3. Add the variables `GROQ_API_KEY` and `LLM_MODEL`, and set `CLIENT_IP_HEADER` to `X-Real-IP`.
   Without the last one, all visitors share the limits meant for one.
4. Set the healthcheck path to `/health`, keep **one** replica and generate a public domain.

The container starts as root only to hand the volume to its own user, then runs the server without
root rights.

### 2. Frontend on Vercel

1. Import the same repository and set the **Root Directory** to `frontend`.
2. Add `VITE_API_URL` with the Railway address, such as `https://your-service.up.railway.app`, and
   deploy.
3. Back in Railway, set `ALLOWED_ORIGINS` to the Vercel address, such as
   `https://your-app.vercel.app`.

### 3. Logging in

1. Add the three `FIREBASE_` variables in Railway. [Login](login.md) explains where they come from.
2. In Firebase, open **Authentication, Settings, Authorized domains** and add the Vercel address
   without `https://`, such as `your-app.vercel.app`.

Vercel needs no Firebase settings, because the website gets them from the backend. If you use your own
domain as `FIREBASE_AUTH_DOMAIN`, add it to `frame-src` in `frontend/vercel.json`.

### Before you share the link

- Switch accounts on. Without them, anyone who opens it can ask questions on your Groq key. See [Security](security.md).
- Groq's free plan limits tokens for each minute and each day. A question on the sample data sends
  roughly 1,500 tokens, so a few people at once can reach it. Your limits are on Groq's limits page.
- If the `DB_` values are set, every visitor gets a copy of that database.
- Each session in use needs roughly 100 MB of memory, and up to `WORKER_MEMORY_MB` for a heavy file
  or query. On a small plan, lower that and `MAX_AWAKE_SESSIONS`.
- Choose a volume size with `MAX_SESSIONS` and `SESSION_DISK_MB` in mind. New uploads and changes
  stop when less than 200 MB is free.

## Update packages

Versions are fixed in `backend/requirements.txt`, which is made from `requirements.in`. Dependabot
suggests updates each week. To update them yourself, install [uv](https://docs.astral.sh/uv/) and run
this in `backend`:

```bash
uv pip compile requirements.in --upgrade --universal --python-version 3.10 -o requirements.txt
```
