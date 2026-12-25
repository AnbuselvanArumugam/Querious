# API reference

On your own computer the server also has interactive documentation at `/docs`.

Every route except `POST /sessions`, `GET /config` and `GET /health` needs the `X-Session-Id` header.

If accounts are on, every route except `GET /config` and `GET /health` also needs a Firebase ID token:
`Authorization: Bearer TOKEN`. Without one the reply is `401 signed_out`. `POST /sessions` then returns
the session of the account, and creates it only the first time.

| Route | Purpose |
|---|---|
| `POST /sessions` | Create a session with starting data |
| `GET /datasets` | Datasets with row counts, and the changes that can be undone |
| `POST /datasets` | Upload a .csv, .xlsx or .xls file, in the form field `file` |
| `PATCH /datasets/{id}` | Switch a dataset on or off: `{"active": false}` |
| `DELETE /datasets/{id}` | Remove a dataset |
| `GET /schema` | Tables, columns, types, row counts, sample rows and suggested questions |
| `POST /chat` | Ask a question, request a change or send SQL. Replies with a stream |
| `POST /sql/run` | Run one read-only query: `{"sql": "..."}` |
| `POST /edits/preview` | Preview a change: `{"request": "..."}` in words, or `{"sql": "..."}` |
| `POST /edits/apply` | Apply a previewed change: `{"edit_id": "..."}` |
| `POST /edits/undo` | Undo the latest change |
| `GET /history` | Past questions and SQL. Add `?answers=true` for the latest 20 full replies |
| `GET /export?table=orders&format=csv` | Download a table as `csv` or `xlsx` |
| `GET /pins`, `PUT /pins` | The charts on the dashboard: `{"pins": [...]}` |
| `DELETE /account` | Remove everything stored for the account |
| `GET /config` | What the website needs to show the login page |
| `GET /health` | Status of storage, MySQL and the model |

## Example

```bash
# 1. Create a session and note the session_id
curl -X POST http://127.0.0.1:8000/sessions -H "Content-Length: 0"

# 2. Run a query
curl http://127.0.0.1:8000/sql/run \
  -H "X-Session-Id: YOUR_SESSION_ID" -H "Content-Type: application/json" \
  -d '{"sql": "SELECT country, count(*) AS customers FROM customers GROUP BY 1"}'

# 3. Ask a question. Use a new request_id for each question
curl -N http://127.0.0.1:8000/chat \
  -H "X-Session-Id: YOUR_SESSION_ID" -H "Content-Type: application/json" \
  -d '{"question": "Customers per country?", "request_id": "my-question-1"}'
```

## The chat stream

```
event: step
data: {"step": "writing_sql", "label": "Writing SQL"}

event: result
data: {"id": "my-question-1", "kind": "answer", "headline": "...", "sql": "...", ...}
```

`kind` is `answer`, `edit` (a preview waiting for confirmation), `message` or `error`.

## Errors

Every error has the same shape and says what to do next:

```json
{"error": {"code": "sql_rejected", "message": "What went wrong", "next_step": "What to do"}}
```
