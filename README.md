# Bot Send Microservice

FastAPI microservice that uses Telethon to manage Telegram accounts and send messages to users stored in a database.

## Requirements

- Python 3.12+
- PostgreSQL
- Telethon API credentials (`API_ID`, `API_HASH`)

## Environment

Create a `.env` file in the project root:

```
API_ID=123456
API_HASH=your_api_hash
DATABASE_URL=postgresql+asyncpg://telegram_user:strong_password@localhost:5432/telegram_db
SESSIONS_DIR=sessions
```

## Database (Docker)

Start PostgreSQL (and the app) with Docker Compose:

```
docker compose up -d
```

Defaults can be overridden with environment variables:

- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `POSTGRES_DB`

## Install & Run (local)

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app
```

## Docker Compose Notes

- The app container connects to PostgreSQL using the service name `postgres`.
- Compose overrides `DATABASE_URL` for the container so you can keep `localhost` in your local `.env`.

## Core Endpoints

- `POST /api/send`  
  Sends a message to active users (only users with public `username` are eligible).

  Example:
  ```
  {
    "message": "Hello!"
  }
  ```

- `POST /api/listen`  
  Start/stop listening for incoming messages to capture users.

  Example:
  ```
  { "start": true }
  ```

- `GET /api/health`  
  Returns service health and listener status.

## Telegram Account Login (CLI)

Create a Telegram session and store the account in the database:

```
python -m app.utils.telegram_login --session acc_01 --phone +79991234567
```

Session files are stored in `SESSIONS_DIR` (default: `sessions/`).

## Notes

- Users are stored in the `users` table.  
- `status_code` indicates how many times a user received a message.  
- Only users with a public `username` are used for sending.
