# Security and privacy

## What protects the data

- **Uploads and edits never reach MySQL.** Each session works in its own DuckDB file. MySQL is only
  read, inside a read-only transaction, and copied.
- **SQL is parsed, not pattern-matched.** sqlglot and DuckDB's own parser must both agree that a
  query is one read-only statement on tables that are switched on.
- **The database enforces it too.** Queries run in a read-only transaction, with file and network
  access locked off, a time limit and a row limit.
- **Sessions are separate processes.** One that uses too much memory is stopped and restarted.
- **Results have a size limit,** so a few huge rows cannot fill the memory of the server.
- **One visitor cannot use up the server.** New sessions, requests running at once, disk space and
  daily questions are limited for each visitor or session. Everyone else keeps their own share.
  When the server is full, sessions where nothing was asked or uploaded are removed first.
- **Requests are checked before they are read.** An upload without a valid session is refused before
  the server accepts the file.
- **Changes need confirmation.** The model can propose a change but cannot apply one.
- **Uploads are handled carefully.** File size and unpacked size are limited, and files are stored
  under random names.
- **Only listed websites may call the API.** `ALLOWED_ORIGINS` does not accept `*`. On your own
  computer the server also answers only to its own address (`ALLOWED_HOSTS`).
- **The public site is locked down.** `vercel.json` lets the page run only its own scripts and stops
  other sites from embedding it. The container runs without administrator rights, and package
  versions are fixed.

## What accounts add

Accounts are optional, and are set up with [these steps](login.md). When they are on:

- **Firebase keeps the passwords.** Querious never receives or stores one.
- **The server checks every request,** not only the login page. A token must carry Google's signature
  for your project, and must not have ended.
- **Email addresses must be confirmed,** so nobody can use an address that is not theirs.
- **Data belongs to one account.** Knowing somebody else's session id is not enough to open it.
- **Deleting an account removes its data** and the login.
- **The Firebase values are not secret.** They name your project, and every visitor's browser gets them.
  Never add a Firebase service account file. Querious does not need one.

A login that you switch off in Firebase can still work for up to an hour, until its token ends.

## What is sent to Groq

- Table and column names, a few sample values, and the full list of values in text columns that
  hold 15 or fewer
- Your questions, and recent questions with their short explanations and SQL
- Up to 30 rows of each result

Do not load data you may not share with Groq.

## Limits to know about

- **Without accounts, a session id is the only key.** Anyone who has it can open that session. Switch
  accounts on before you share a public link.
- **Public links spend your key.** `QUESTIONS_PER_MINUTE` limits each session,
  `QUESTIONS_PER_VISITOR` each visitor and `QUESTIONS_PER_DAY` the server. The daily counts restart
  with the server, so set a spending limit in Groq too.
- **Visitors are told apart by network address.** People on the same network share one allowance, and
  someone with many addresses gets more than one.

## Keeping secrets out of Git

`.gitignore` leaves out `.env`, session data and installed packages. If a key is ever committed,
revoke it: deleting the file does not remove it from the history.
