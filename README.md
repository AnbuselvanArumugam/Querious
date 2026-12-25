<div align="center">

<img src="docs/images/logo.svg" alt="Querious logo" width="88">

# Querious

**Ask your data a question in plain English. Get an answer, a chart and the SQL behind it.**

[![Tests](https://github.com/AnbuselvanArumugam/Querious/actions/workflows/tests.yml/badge.svg)](https://github.com/AnbuselvanArumugam/Querious/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.10%2B-272e2e)
![FastAPI](https://img.shields.io/badge/FastAPI-272e2e)
![DuckDB](https://img.shields.io/badge/DuckDB-272e2e)
![React](https://img.shields.io/badge/React-19-272e2e)
![License](https://img.shields.io/badge/License-MIT-272e2e)

[Quick start](#quick-start) · [Features](#features) · [How it works](#how-it-works) · [Documentation](#documentation)

<img src="docs/images/answer.png" alt="A question about freight by month, answered with a headline figure and a line chart" width="850">

</div>

## Features

- **Conversations, not single questions.** Ask "customers per country", then "now only the top 3".
- **The SQL is always there.** Read it, change it and run it again through the same safety checks.
- **Type SQL in the same box.** A query runs straight away, without the AI. `UPDATE`, `INSERT`, `DELETE`
  and `ALTER TABLE` show a preview first.
- **Safe data changes.** Ask for an edit in words, see exactly which rows change, then apply or
  discard it. Undo restores the previous data exactly.
- **Your own files.** Upload CSV and Excel files and ask questions that join them.
- **Charts you can explore.** Click a bar to filter or drill down, switch the chart type, and pin
  charts to a dashboard.
- **Figures you can check.** A figure in the explanation that cannot be traced to the result is
  replaced with one worked out in code.
- **Accounts when you want them.** Email and password or Google, with Firebase. Your files, chat and
  dashboard follow you to any device.
- **Keeps going.** If the connection drops or you reload mid-question, the browser rejoins the same
  work, so a question never runs twice.

| Preview a change before it happens | Pin charts to a dashboard |
|---|---|
| <img src="docs/images/edit.png" alt="An edit preview showing London changing to Pune in four rows"> | <img src="docs/images/dashboard.png" alt="A dashboard with pinned bar charts"> |

## Quick start

You need [Python 3.10+](https://www.python.org/downloads/), [Node.js 22+](https://nodejs.org/) and
a free [Groq API key](https://console.groq.com/keys).

```bash
git clone https://github.com/AnbuselvanArumugam/Querious.git
cd Querious
python run.py
```

The first run installs everything and asks for your key. Your browser then opens
http://localhost:5173 with a sample database ready to use.

<details>
<summary>Set it up by hand instead</summary>

**Backend**

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env              # Windows: copy .env.example .env
uvicorn main:app --port 8000
```

Put your key in `GROQ_API_KEY` in `backend/.env` before the last command.

**Frontend**, in a second terminal

```bash
cd frontend
npm ci
npm run dev
```

</details>

### Switch on accounts

Without setup, Querious opens straight away. To make people sign up and log in, create a free Firebase
project and run `python run.py login`. [Login](docs/login.md) has the steps.

### Things to try

1. Click a suggested question, then ask "now only the top 3".
2. Click a bar and choose **Drill down**. Pin the chart and open **Dashboard**.
3. Open **SQL behind this answer** and run `DROP TABLE orders`. It is refused.
4. Ask "change the city to Pune for customers in London", apply it, then press **Undo last**.
5. Upload two files that share a column and ask a question that needs both.

## How it works

```mermaid
flowchart LR
    U([Your message]) --> O[Orchestrator]
    O -->|question| Q[Orchestrator writes SQL,<br/>query agent corrects it]
    O -->|data change| E[Editing agent<br/>proposes SQL]
    O -->|conversation| R([Reply])
    Q --> C{Safety check}
    C -->|rejected or failed,<br/>at most 3 corrections| Q
    C -->|passed| D[(DuckDB<br/>your session only)]
    D --> I[Chart rules and<br/>insights agent]
    I --> A([Answer, chart and SQL])
    E --> P[Preview]
    P -->|you confirm| V[(New version,<br/>undo available)]
```

The agents only write text and SQL. Checking, running and choosing the chart are plain code. Read
more in [Architecture](docs/architecture.md).

| Part | Built with |
|---|---|
| Backend | Python, FastAPI, DuckDB, sqlglot, pandas |
| Frontend | React, Vite, Tailwind CSS, Motion, Chart.js |
| Accounts | Firebase Authentication, checked by the backend. Optional |
| AI | Groq, with one model set by `LLM_MODEL` |
| Tests | pytest, Node test runner, GitHub Actions |

## Project structure

```
querious/
├── run.py                  Set up and start everything
├── backend/
│   ├── main.py             API routes
│   ├── modules/            Sessions, SQL safety, edits, uploads, charts
│   │   └── agents/         Orchestrator, query, editing and insights agents
│   ├── sample_data/        The Northwind sample
│   ├── eval/               Labelled questions to score the real model
│   └── tests/
├── frontend/
│   ├── src/
│   │   ├── pages/          Landing, Login, Chat, Dashboard, Schema, History
│   │   ├── components/     Answer card, charts, SQL editor, sidebar
│   │   ├── state/          Account, session, conversation and pins
│   │   └── lib/            API calls, streaming, formatting
│   └── tests/
└── docs/                   Architecture, API, login, security, deployment
```

## Tests

```bash
cd backend && pytest
cd frontend && npm run lint && npm test && npm run build
```

The tests use a stand-in for the AI model, so they need no key. To score the real model on 14
labelled questions, add your key and run `python -m eval.run_eval` in `backend`.

## Documentation

- [Architecture](docs/architecture.md): agents, sessions, edits and streaming
- [API reference](docs/api.md): every route, with examples
- [Login](docs/login.md): switch on accounts with Firebase
- [Security and privacy](docs/security.md): how data is protected, and what is sent to Groq
- [Configuration and deployment](docs/deployment.md): settings, MySQL, Railway and Vercel

## Known limits

- Without accounts, the session id in your browser is the only key to your data.
- The server runs as one process per deployment, because DuckDB allows one per database file.

## License

MIT. See [LICENSE](LICENSE).
