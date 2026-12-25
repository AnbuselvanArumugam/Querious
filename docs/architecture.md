# Architecture

## Overview

```mermaid
flowchart TB
    B[Browser<br/>React] -->|REST and Server-Sent Events| F[FastAPI<br/>main.py]
    F --> CH[Chat service<br/>chat.py]
    CH --> AG[Agents] --> L[llm.py] --> G[(Groq)]
    F --> S[Session store<br/>sessions.py]
    CH --> S
    S --> W1[Session process] --> D1[(DuckDB file)]
    S --> W2[Session process] --> D2[(DuckDB file)]
    M[(MySQL, optional)] -->|read-only copy| W1
```

## Agents

One orchestrator and three specialists, in `backend/modules/agents/`. Agents never call each other.

| Agent | Job |
|---|---|
| Orchestrator | Sends each message to a question, a data change or conversation, using the last 6 turns. For a question it also writes the first SQL, which saves a model call |
| Query | Corrects SQL from its error messages, and writes it when the orchestrator did not |
| Editing | Proposes one data change. It has no way to apply it |
| Insights | Writes a heading, a headline figure, one sentence and 3 follow-up questions |

A question normally takes two model calls. Every call goes through `complete()` in `llm.py`. There is
one model and no fallback.

Every question sends the schema, so it is kept short: one line for each table, with all values listed
only for columns that hold a few categories or names. Large schemas lose detail in steps, down to
table and column names.

## From question to answer

1. **Reading schema.** The orchestrator gets the active tables, columns and sample values.
2. **Writing SQL.** The orchestrator writes one statement.
3. **Checking.** `validator.py` parses it with sqlglot, then again with DuckDB's own parser.
4. **Running.** The query runs in a read-only transaction with time, row and memory limits.
5. **Explaining.** `visualizer.py` picks a chart by rule. The insights agent explains the result.

If checking or running fails, the error goes back to the query agent, at most 3 times. After that
the user gets a clear message. If only the explanation fails, the app writes a plain one itself.

## Not doing work twice

- **First questions are remembered.** If someone asks the same first question about the same tables, the
  stored SQL runs again without a model call. The explanation is reused only if the result is still the
  same. Follow-ups are never answered this way. The memory holds 500 answers and empties on a restart.
- **Repeated values are read once.** When a column in an uploaded file repeats a few values,
  `file_loader.py` works out the type from the different values only.
- **Large replies are compressed,** except Excel files, which are compressed already.
- **The page loads in parts.** Charts, animations and the login code arrive after the first screen.

## SQL typed in the chat

`own_sql.py` looks at each message before the orchestrator does. Clear SQL goes straight to the same
checks as above, uses no model call and does not count as a question. A data change becomes a preview.
Text that only might be SQL, such as "Select customers from orders", is tried and becomes a normal
question if it does not run.

## Sessions

Each session has a folder with one DuckDB file and the original uploads:

```
DATA_DIR/sessions/<session id>/
├── owner            The account it belongs to, if there are accounts
├── pins.json        Charts on the dashboard
├── data.duckdb      Tables, plus history and versions in the `_querious` schema
└── uploads/         Original files, never changed
```

Every session in use runs in its own process (`worker.py`). DuckDB's memory limit does not cover
everything a query can allocate, so the server watches each process and stops one that uses too much
memory or temporary disk space. Only that session restarts. Results are also limited in size before
they reach the server.

`slots.py` keeps the number of processes under a firm limit. When all are busy, a request waits up
to 20 seconds for a free one. Idle processes are put to sleep, and sessions are deleted after 72
hours without use, or 30 days if they belong to an account.

## Before a request is accepted

`main.py` checks every request before it reads the body: the address it was sent to, its size,
whether the session exists, and how many requests that visitor already has running. Extra requests
wait up to 10 seconds for their turn and are then refused with a clear message.

## Accounts

Accounts are optional. They are on when the `FIREBASE_` settings are filled in.

1. The website asks `GET /config` whether there are accounts, and loads Firebase only if there are.
2. Firebase signs the person in and gives the browser a token that lasts one hour. The browser renews
   it by itself.
3. Every request carries the token. `accounts.py` checks Google's signature, the project, the dates
   and that the email address is confirmed, before the body of the request is read.
4. Each account has one session, named in an `owner` file in the session folder. A session id alone
   opens nothing: the account has to match as well.

The backend never sees a password. Work done before accounts were switched on moves into the first
account that logs in from the same browser.

## Data changes

1. **Preview.** The change runs inside a transaction, the differences are recorded, and it is
   rolled back. Random values are refused, because the preview could not show what will happen.
2. **Apply.** The whole table is copied first, then the change runs. A preview is refused if the
   table changed after it was made.
3. **Undo.** The copy replaces the table. The last 20 changes to each table can be undone.

## Streaming

`POST /chat` streams each step with Server-Sent Events, and sends a keep-alive every 10 seconds.
The browser gives each question an id. Sending the same id again joins the running work or returns
the stored answer, which is why a dropped connection never runs a question twice.

## Backend files

| File | What it does |
|---|---|
| `main.py` | API routes |
| `modules/accounts.py` | Checks who is logged in |
| `modules/chat.py` | Runs a message from start to finish, with corrections and limits |
| `modules/own_sql.py` | Recognises SQL typed in the chat |
| `modules/sessions.py` | Sessions, datasets and the read-only query path |
| `modules/worker.py`, `slots.py` | Runs each session in its own process, with a firm limit |
| `modules/validator.py` | Decides whether SQL may run |
| `modules/edits.py` | Preview, apply and undo |
| `modules/messages.py` | The stored conversation |
| `modules/file_loader.py`, `names.py` | CSV and Excel files to typed, safely named tables |
| `modules/exporter.py` | Tables to CSV and Excel |
| `modules/mysql_source.py` | Read-only copy from MySQL |
| `modules/visualizer.py` | Chooses the chart |
| `modules/suggestions.py` | Starter questions |
| `modules/llm.py` | The only place that calls the model |
| `modules/limits.py`, `visitors.py` | Size of results, and the limits for each visitor |
| `modules/times.py` | UTC times |
| `modules/config.py`, `errors.py`, `cache.py` | Settings, error format and a small cache |
