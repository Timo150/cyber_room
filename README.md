# ENSICAEN File Library

ENSICAEN File Library is a small web application for publishing course materials. Anyone can view the library and download files. An administrator can unlock management tools with the configured password to add, rename, reorder, and delete files.

## Features

- Public file list and downloads
- Password-only administrator access with a signed, browser-side session cookie
- Extensible upload-type registry with a 20 MiB size limit
- Per-type filename and file-content validation
- PDF parsing that rejects encrypted or active-content files
- Randomized, non-executable storage filenames and attachment-only downloads
- File renaming without changing its extension
- Drag-and-drop or arrow-button reordering
- Responsive interface for desktop and mobile screens
- PostgreSQL storage and persistent Docker volumes

## What runs

| Component | Technology | Purpose |
| --- | --- | --- |
| Web interface | React, Vite, nginx | Shows the library and administrator controls |
| API | Python, FastAPI | Handles authentication, uploads, downloads, and file order |
| Database | PostgreSQL | Stores file names, types, and display order |
| File storage | Docker volume | Stores uploaded files |

Docker Compose starts all three services and publishes the app on port `8080`. The API and web images are rebuilt from the local source whenever `docker compose up` runs; unchanged build layers remain cached.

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
docker compose up -d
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
2. Select a file name.
3. The browser downloads the file.

### Administrators

1. Select **Admin access**.
2. Enter the configured password.
3. Use **Add file**, **Rename**, **Delete**, the arrow buttons, or the drag handle.

The admin session expires after 12 hours. Select **Sign out** to end it sooner.

### Upload rules

- A file must use an enabled extension and pass that type's content validator. PDF is enabled by default.
- The PDF validator parses the document and rejects encrypted PDFs and active actions.
- The maximum file size is 20 MiB.
- Files are displayed without their extension.
- Renaming changes the display and download name only.

To support another format, add an `UploadType` validator and register its key, label, extension(s), and media type in `UPLOAD_TYPES` in `backend/app/main.py`. The upload selector and download handling use this registry; the validator must check the actual file format and should never execute or render untrusted uploads on the server.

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
| `GET` | `/api/upload-types` | Public | List enabled upload types |
| `GET` | `/api/documents` | Public | List files |
| `GET` | `/api/documents/{id}/download` | Public | Download a file |
| `POST` | `/api/documents` | Administrator | Upload a file |
| `PATCH` | `/api/documents/{id}` | Administrator | Rename a file |
| `PUT` | `/api/documents/order` | Administrator | Save file order |
| `DELETE` | `/api/documents/{id}` | Administrator | Delete a file |

State-changing API requests must come from the same origin. Interactive request details are available at `/docs` on a direct API instance.

## Data and backups

Docker Compose uses:

- `postgres_data` for PostgreSQL database records
- `pdf_uploads` for uploaded files

A database backup alone is not enough to restore the library; back up both volumes. One simple database dump method is:

```sh
docker compose exec -T db pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > paperstack.sql
```

The shell expands `$POSTGRES_USER` and `$POSTGRES_DB` from your local environment, not from `.env`. Export them first or use the values written in `.env`.

To copy the complete uploads volume:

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
- The app has one environment-configured administrator password; it does not provide public registration or password reset.
- Mutation requests are restricted to the same origin, and uploads are size-limited.
- Files are stored using generated names with restrictive permissions and served as attachments with MIME sniffing disabled. Uploaded files are never executed by the API. Format validation is not a guarantee that a file is safe to open in every client; users should still handle downloaded files cautiously.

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
