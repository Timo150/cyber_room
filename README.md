# ENSICAEN PDF Library

ENSICAEN PDF Library is a small web application for publishing course PDFs. Anyone can view the library and download a PDF. An administrator can sign in to add, rename, reorder, and delete PDFs.

## Features

- Public PDF list and PDF downloads
- Administrator sign-in with an encrypted, browser-side session cookie
- PDF upload with a 20 MiB size limit
- Filename validation and PDF content-signature validation
- PDF renaming without changing the `.pdf` extension
- Drag-and-drop or arrow-button reordering
- Responsive interface for desktop and mobile screens
- PostgreSQL storage and persistent Docker volumes

## What runs

| Component | Technology | Purpose |
| --- | --- | --- |
| Web interface | React, Vite, nginx | Shows the library and administrator controls |
| API | Python, FastAPI | Handles authentication, PDFs, and document order |
| Database | PostgreSQL | Stores PDF names and display order |
| File storage | Docker volume | Stores uploaded PDF files |

Docker Compose starts all three services and publishes the app on port `8080`.

## Quick start

### 1. Requirements

- Docker Engine
- Docker Compose v2 (`docker compose`)

On Ubuntu, Docker Compose v2 can be installed with:

```sh
sudo apt install docker-compose-v2
```

### 2. Configure the app

Copy the example configuration:

```sh
cp .env.example .env
```

Open `.env` and replace every example password and secret. At minimum, set:

| Variable | Required | Description |
| --- | --- | --- |
| `ADMIN_USERNAME` | Yes | Administrator sign-in name |
| `ADMIN_PASSWORD` | Yes | Administrator sign-in password |
| `SECRET_KEY` | Yes | Random long key used to sign admin sessions |
| `COOKIE_SECURE` | Recommended | Set to `true` behind HTTPS; use `false` for local HTTP |
| `POSTGRES_DB` | Yes | PostgreSQL database name |
| `POSTGRES_USER` | Yes | PostgreSQL user |
| `POSTGRES_PASSWORD` | Yes | PostgreSQL password |

Example values are not secrets. Keep `.env` private and do not commit it. Generate a session key with:

```sh
openssl rand -hex 32
```

### 3. Start

From the project root:

```sh
docker compose up --build -d
```

Open [http://localhost:8080](http://localhost:8080).

Useful commands:

```sh
docker compose ps          # Show service status
docker compose logs -f     # Follow application logs
docker compose down        # Stop containers, keeping volumes
docker compose down -v     # Stop containers and delete all app data
docker compose up --build  # Rebuild and start in the foreground
```

## Using the app

### Visitors

1. Open the library.
2. Select a PDF name.
3. The browser downloads or opens the PDF.

### Administrators

1. Select **Admin**.
2. Enter the configured username and password.
3. Use **Add PDF**, **Rename**, **Delete**, the arrow buttons, or the drag handle.

The admin session expires after 12 hours. Select **Sign out** to end it sooner.

### Upload rules

- The file must contain a PDF header.
- The filename must end in `.pdf`.
- The maximum file size is 20 MiB.
- PDFs are displayed without the final `.pdf` suffix.
- Renaming changes the display and download name only.

## Local development

### Backend

Create a virtual environment and install development dependencies:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt
```

Set the required environment variables and start the API:

```sh
export DATABASE_URL='sqlite:///./paperstack.db'
export UPLOAD_DIR='./uploads'
export ADMIN_USERNAME='admin'
export ADMIN_PASSWORD='change-me'
export SECRET_KEY='a-long-local-development-secret'
cd backend
uvicorn app.main:app --reload
```

The API runs at [http://localhost:8000](http://localhost:8000). The interactive API documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs).

### Frontend

In another terminal:

```sh
cd frontend
npm ci
npm run dev
```

Vite serves the interface at [http://localhost:5173](http://localhost:5173) and proxies `/api` requests to `http://localhost:8000`.

## Tests and validation

Run the backend test suite:

```sh
python -m pytest backend/tests
```

Run the frontend production build:

```sh
cd frontend
npm ci
npm run build
```

The backend tests cover authentication, same-origin checks, uploads, downloads, renaming, deletion, ordering, and database migration. The frontend currently has no browser/unit test runner; `npm run build` verifies that the React application compiles and produces a deployable production bundle.

## API summary

| Method | Path | Access | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | Health check |
| `GET` | `/api/auth/me` | Public | Check whether the browser is signed in |
| `POST` | `/api/auth/login` | Public | Sign in |
| `POST` | `/api/auth/logout` | Public | Sign out |
| `GET` | `/api/documents` | Public | List PDFs |
| `GET` | `/api/documents/{id}/download` | Public | Download a PDF |
| `POST` | `/api/documents` | Administrator | Upload a PDF |
| `PATCH` | `/api/documents/{id}` | Administrator | Rename a PDF |
| `PUT` | `/api/documents/order` | Administrator | Save the PDF order |
| `DELETE` | `/api/documents/{id}` | Administrator | Delete a PDF |

State-changing API requests must come from the same origin. Interactive request details are available at `/docs` on a direct API instance.

## Data and backups

Docker Compose uses:

- `postgres_data` for PostgreSQL database records
- `pdf_uploads` for uploaded PDF files

A database backup alone is not enough to restore the library; back up both volumes. One simple database dump method is:

```sh
docker compose exec -T db pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > paperstack.sql
```

The shell expands `$POSTGRES_USER` and `$POSTGRES_DB` from your local environment, not from `.env`. Export them first or use the values written in `.env`.

To copy the complete PDF volume:

```sh
docker run --rm -v cyber_room_pdf_uploads:/data -v "$PWD:/backup" alpine \
  tar czf /backup/pdf_uploads.tar.gz -C /data .
```

The volume name is Compose-project-prefixed. If Docker reports that `cyber_room_pdf_uploads` does not exist, find it with `docker volume ls`.

## Project structure

```text
backend/app/main.py       FastAPI application and data model
backend/tests/test_api.py Backend API tests
frontend/src/App.jsx      React application and interface behavior
frontend/src/styles.css   Application styles
frontend/nginx.conf       Frontend server and API proxy
compose.yaml              Docker Compose services and volumes
.env.example              Configuration template
```

## Security and deployment notes

- Use strong, unique administrator and database passwords.
- Generate a random `SECRET_KEY`; never reuse the development or example key.
- Deploy behind HTTPS and set `COOKIE_SECURE=true`.
- Do not publish `.env` or database credentials.
- The app has one environment-configured administrator account; it does not provide public registration or password reset.
- Mutation requests are restricted to the same origin, and PDFs are limited in size.

## Troubleshooting

### Port 8080 is already in use

Stop the other process or change the `web` service port in `compose.yaml`, for example from `"8080:80"` to `"8081:80"`.

### The API cannot connect to PostgreSQL

Check the database variables in `.env`, then inspect status and logs:

```sh
docker compose ps
docker compose logs db api
```

### Changes do not appear

Rebuild the containers:

```sh
docker compose up --build --force-recreate
```
