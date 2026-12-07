# CareBridge

CareBridge is a symptom tracker built with Flask. Patients log their symptoms with a severity score and watch their trend over time. They can also share their history with a doctor they choose. Doctors see only the patients who have connected with them, and an admin verifies doctors before patients can find them.

## Features

**Patients**
- Log a symptom: a description, a severity from 1 to 10, and the date and time.
- See their full symptom history, oldest first, so the newest entry is at the bottom.
- See a line chart of their average severity per day over the last 30 days.
- Find a verified doctor and send a connection request, or remove a connection later.

**Doctors**
- Accept or reject connection requests.
- Open a connected patient's records: a summary, a severity chart and the full history.
- Add private clinical notes about a patient.

**Admins**
- See user counts.
- Verify new doctors after checking their license numbers.
- Deactivate or reactivate accounts.

**JSON API**
- Submit a symptom.
- Get all of a patient's symptoms, sorted by timestamp.

## Tech stack

| Part | Used |
|---|---|
| Backend | Python, Flask 3.1, Flask-SQLAlchemy (SQLite), Flask-WTF (CSRF protection) |
| Front end | Jinja templates, plain CSS and JavaScript, Chart.js 4.6.3 (from a CDN) |
| Tests | Python's built-in `unittest` |

There's no build step and no front-end framework.

## Project structure

```
CareBridge/
├── app.py              # routes, API, access control, caching headers
├── models.py           # database tables
├── create_admin.py     # makes an admin account from the command line
├── requirements.txt
├── static/
│   ├── css/            # app.css (app pages), auth.css (login/register), style.css (home page)
│   └── js/app.js       # menus, confirm dialogs, table search, password toggle
├── templates/          # one page per screen, plus partials/ for sidebars and flash messages
└── tests/test_app.py   # 19 automated tests
```

## Setup and running

You need Python 3.9 or newer. The project was developed and tested on Python 3.14.

### 1. Get the code

```powershell
git clone https://github.com/Manoharsripati6/CareBridge.git
cd CareBridge
```

If you have the .zip instead, unzip it and open a terminal in the `CareBridge` folder.

### 2. Create a virtual environment and install the packages

Windows (PowerShell):

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

macOS or Linux:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Create a `.env` file

Create a file called `.env` in the project folder with a secret key for signing sessions. Pick any long random string:

```
SECRET_KEY=replace-this-with-a-long-random-string
```

Optional: `DATABASE_URL` points the app at a different database. It defaults to `sqlite:///carebridge.db`, which Flask stores at `instance/carebridge.db`.

The `.env` file and the `instance/` folder are listed in `.gitignore`, so your key and data stay out of git.

### 4. Create an admin account (optional)

Admins can't sign up through the website. Create one from the command line instead. The first argument is the email you'll sign in with:

```powershell
python create_admin.py admin@example.com YourPassword123
```

### 5. Run the app

```powershell
python app.py
```

Open http://127.0.0.1:5000. The database tables are created automatically on the first run.

To try it out:
1. Register a **doctor** with a specialization and license number.
2. Sign in as the admin and verify that doctor.
3. Register a **patient**, log a few symptoms, then find the doctor and send a request.
4. Sign in as the doctor, accept the request, and open the patient's records.

### 6. Run the tests

```powershell
python -m unittest discover tests -v
```

The tests use a temporary in-memory database, so they never touch your real data.

## API

Both endpoints use the normal login session (sign in through `/login` first). Without it they return `401` with a JSON error.

### Submit a symptom: `POST /api/symptoms`

This is for patients only. Send JSON:

```json
{
  "description": "Sharp headache behind the eyes",
  "severity": 7,
  "timestamp": "2026-12-07T16:20"
}
```

| Result | Status | Body |
|---|---|---|
| Saved | `201` | `{"message": "Symptom recorded successfully!", "id": 41}` |
| Empty description | `400` | `{"error": "Please enter a symptom description."}` |
| Severity not a whole number from 1 to 10 | `400` | `{"error": "Severity must be ..."}` |
| Missing, invalid, timezone-aware or future timestamp | `400` | `{"error": "..."}` |
| Body is not JSON | `400` | `{"error": "Please send the symptom details as JSON."}` |

### Get a patient's symptoms: `GET /api/patients/<patient_id>/symptoms`

- A patient can read only their own records.
- A doctor can read a patient's records only after the patient's connection request has been accepted.
- Anyone else gets `403`.

Results are sorted by timestamp, oldest first:

```json
{
  "patient_id": 1,
  "symptoms": [
    {"id": 1, "patient_id": 1, "description": "Headache", "severity": 4, "timestamp": "2026-11-08T09:15:00"}
  ]
}
```

## Key decisions

1. **Flask with SQLite.** The app has no external services, so it runs from a fresh clone with `pip install` and a secret key. SQLAlchemy keeps the models portable, so moving to PostgreSQL would only mean changing `DATABASE_URL`.

2. **Severity is checked in two places.** The API rejects bad values with a clear message. A `CHECK (severity BETWEEN 1 AND 10)` constraint in the database stops bad data from any other path.

3. **Sorting happens in the database.** `symptom_logs` has an index on `(patient_id, timestamp)`. The retrieve query orders by `timestamp`, then `id`, so entries with the same time always come back in the same order.

4. **Timestamps are local times without a timezone.** Users enter the time they felt the symptom, so the app stores exactly what they picked. The API rejects timezone offsets rather than silently converting them. It also rejects future times, with a 5-minute allowance for clock differences.

5. **The form and the API share one set of rules.** The patient dashboard form submits to the same `POST /api/symptoms` endpoint with `fetch`, so the website and the API can't disagree about what's valid. Error handling on the page:
   - When the server rejects an entry, the page shows the server's message.
   - A server error (`5xx`) and a network failure each get their own message.
   - The typed text is kept so the user can try again.

6. **Access control lives in one decorator.** `login_required(*roles)` checks for a logged-in, active user with an allowed role on every route.
   - Web pages redirect to `/login` on failure; the API returns a JSON `401` instead.
   - Patients only ever see their own data.
   - Doctors see a patient only after an accepted connection.
   - Doctors appear in patient search only after an admin verifies them.

7. **CSRF protection covers all forms except the JSON API.** Every HTML form carries a CSRF token. The JSON API is exempt so that API clients can call it, and it only accepts `application/json`, which a plain cross-site HTML form can't send.

8. **Caching is split between public files and private pages.**
   - Static CSS and JS files are cached by the browser for a year, and each link carries `?v=<file modified time>`, so a changed file is downloaded straight away.
   - Every page sends `Cache-Control: no-store`, because the pages contain health data. That also means pressing Back after signing out doesn't show the previous user's records.
   - Chart.js is pinned to version 4.6.3 so a new release can't change or break the chart.
   - A server-side cache such as Redis wasn't needed at this size.

9. **Admins are created from the command line only.** Public registration offers only "patient" and "doctor", so nobody can sign themselves up as an admin.

10. **Plain HTML, CSS and JavaScript.** Pages are rendered on the server with Jinja, with small amounts of JavaScript on top. Shared pieces (sidebars, flash messages) are partials, so there's no framework or build step.

## AI usage

**Tools used**
- **ChatGPT** (OpenAI GPT)
- **Claude Code** (Anthropic's Claude), running in the Claude desktop app with access to this project folder

**Which parts they touched**

| Part of the project | AI tool | What it did |
|---|---|---|
| Front end (templates, CSS, JavaScript) | ChatGPT and Claude | ChatGPT enhanced the page designs and front-end behaviour. Claude restyled every page, wrote the shared `app.css`, `app.js` and the sidebar and flash-message partials, and added the symptom form's error handling. |
| Tests (`tests/test_app.py`) | Claude | Wrote the 19 automated tests: the requirements, API validation, login and role protection, CSRF, and caching headers. |
| Backend (`app.py`) | ChatGPT and Claude | Wrote a few parts of the backend, for example the symptom API validation and its error messages, the shared `login_required` access check, and the caching headers. |
| README and demo video | Claude | Drafted this README, recorded the silent demo video, and wrote its narration script. |
| Everything else | None | I wrote the rest of the backend and the database models myself. |

**What was verified**
- All 19 tests pass.
- Every page was opened in a browser for each role.
- The network-error message was tested with the server stopped.
- The server-error message was tested with a real `500` error.
- Pressing Back after signing out goes to the login page instead of showing the old page.
- Static files load from the browser cache on repeat visits and are downloaded again after they change.

**What I checked or changed myself afterwards**
- **Removed a hard-coded secret.** ChatGPT's code put the secret key directly in the app. I moved it into a `.env` file, which is kept out of git, and the app now reads it with `os.getenv("SECRET_KEY")`.
- **Simplified the backend.** Some of the backend code ChatGPT gave me was more complex than it needed to be, so I rewrote it in a simpler form in `app.py`.
- **Simplified the database models.** I also simplified `models.py` to keep only what the app needs.
