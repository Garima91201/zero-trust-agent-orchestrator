# Setup and Running Guide

Complete instructions for running the Zero-Trust Async Agent Orchestrator
on your local machine.

---

## Prerequisites

- Python 3.10 or higher
- A free Groq API key — get one at https://console.groq.com (no credit card)

---

## Step 1 — Clone and Enter the Project

```bash
cd Zero_trust_orchestrator
```

---

## Step 2 — Create a Virtual Environment

Always use a dedicated virtual environment. Never install project
dependencies into your global Python.

**Windows (PowerShell):**
```bash
python -m venv venv
venv\Scripts\activate
```

**Mac / Linux:**
```bash
python -m venv venv
source venv/bin/activate
```

You should see `(venv)` at the start of your terminal prompt.

---

## Step 3 — Install Dependencies

```bash
pip install fastapi uvicorn "python-jose[cryptography]" "passlib[bcrypt]" pydantic-settings httpx groq bcrypt==4.0.1
```

---

## Step 4 — Configure Environment Variables

Create a `.env` file in the project root:

```
JWT_SECRET=pick-a-long-random-string-here
JWT_ALGORITHM=HS256
JWT_EXPIRY_MINUTES=30
MAX_CONCURRENT_AGENTS=10
GROQ_API_KEY=your-groq-api-key-here
```

**Important:**
- Never commit `.env` to Git
- Change `JWT_SECRET` to a long random string in production
- Get your Groq API key from https://console.groq.com

---

## Step 5 — Start the Server

**Windows (PowerShell):**
```bash
$env:PYTHONPATH = "src"
venv\Scripts\python.exe src/orchestrator/main.py
```

**Mac / Linux:**
```bash
PYTHONPATH=src python src/orchestrator/main.py
```

You should see:
```
INFO:     Uvicorn running on http://0.0.0.0:8000
INFO:     Application startup complete.
```

---

## Step 6 — Test the API

Open a second terminal window and run these commands in order.

### Register a user

Create `register.json`:
```json
{"email": "alice@test.com", "password": "secret123", "role": "operator"}
```

```bash
# Windows
cmd /c "curl.exe -X POST http://localhost:8000/api/v1/auth/register -H ""Content-Type: application/json"" -d @register.json"

# Mac / Linux
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d @register.json
```

Expected response:
```json
{"message": "User created", "email": "alice@test.com"}
```

---

### Login and get a token

Create `login.json`:
```json
{"email": "alice@test.com", "password": "secret123"}
```

```bash
# Windows
cmd /c "curl.exe -X POST http://localhost:8000/api/v1/auth/login -H ""Content-Type: application/json"" -d @login.json"

# Mac / Linux
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d @login.json
```

Expected response:
```json
{"access_token": "eyJ...", "token_type": "bearer"}
```

Copy the `access_token` value.

---

### Run an agent (allowed tool)

Create `agent.json`:
```json
{"tool": "api.call"}
```

```bash
# Windows
cmd /c "curl.exe -X POST http://localhost:8000/api/v1/agents/run -H ""Content-Type: application/json"" -H ""Authorization: Bearer YOUR_TOKEN_HERE"" -d @agent.json"

# Mac / Linux
curl -X POST http://localhost:8000/api/v1/agents/run \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN_HERE" \
  -d @agent.json
```

Expected response:
```json
{"user_id": "alice@test.com", "tool": "api.call", "result": "..."}
```

---

### Test zero trust — try a forbidden tool

Update `agent.json`:
```json
{"tool": "file.delete"}
```

Run the same agent request. Expected response:
```json
{"detail": "Tool not permitted for your role"}
```

Alice is an `operator`. `file.delete` requires `admin`.
The system correctly denies her — even though her JWT is valid.

---

## Roles Reference

| Role | Can do |
|---|---|
| viewer | database.read, file.read |
| operator | database.read, file.read, api.call |
| admin | everything |

To test as admin, register a new user with `"role": "operator"` 
changed to `"role": "admin"`.

---

## Common Errors

| Error | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError: No module named 'orchestrator'` | PYTHONPATH not set | Run `$env:PYTHONPATH = "src"` first |
| `401 Token expired` | Token is older than 30 minutes | Login again to get a fresh token |
| `403 Tool not permitted` | Role doesn't have access to that tool | Expected behaviour — try a permitted tool |
| `500 Internal Server Error` | LLM API issue | Check server logs for the Groq error message |
| `curl: Failed to connect` | Server not running | Start the server first in another terminal |

---

## API Reference

| Method | Path | Auth | Body |
|---|---|---|---|
| POST | `/api/v1/auth/register` | None | `{email, password, role}` |
| POST | `/api/v1/auth/login` | None | `{email, password}` |
| POST | `/api/v1/agents/run` | Bearer token | `{tool}` |
| GET | `/health` | None | — |
