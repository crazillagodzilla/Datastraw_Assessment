# Smart Roster Management System

Browser-based roster planning application built with Django REST Framework, PostgreSQL, and React TypeScript.

## Features

- Manage pods, employees, brands, processes, assignments, coverage rules, holidays, and availability
- Generate day-level monthly rosters
- Compare regenerated rosters with the previous schedule, including per-employee/day assignment changes
- Generate schedules with OR-Tools CP-SAT constraint solver
- Model primary owners separately from shared relief eligibility
- Cover routine weekly offs and leave with relief staff; prioritize coverage over preferences
- Edit individual working/off assignments and revalidate immediately
- Export the complete monthly roster to CSV, including multiple process assignments and off-day statuses
- Edit brand/process operating schedules, minimum staffing, and effective dates
- Validate mandatory coverage and overlapping responsibilities
- View rosters in a company-wide employee matrix
- Seed 30 employees and 25 brands (20 with one primary owner and shared relief, 5 with dedicated relief support)

## Free demo deployment (Render + Neon)

This deployment uses a Render web service for Django, a Render static site for React,
and a Neon PostgreSQL database. The free Render web service sleeps after inactivity;
the first request may take about a minute to wake it. Use sample data only: this demo
does not have authentication.

### 1. Create the database

Create a free PostgreSQL project at [Neon](https://neon.tech/). Keep the connection
details private. In the Neon project dashboard, note the host, database name, user,
password, and port.

### 2. Deploy Django on Render

Create a **Web Service** from this GitHub repository and select the branch to deploy.
Set:

- Root Directory: `backend`
- Build Command: `pip install -r requirements.txt`
- Start Command: `python manage.py migrate --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --timeout 120`
- Instance Type: `Free`

Add these environment variables in Render. Set `DJANGO_ALLOWED_HOSTS` to the
backend's Render hostname (without `https://`), and use a new random value for
`DJANGO_SECRET_KEY`.

```text
DJANGO_DEBUG=False
DJANGO_SECRET_KEY=<generate-a-long-random-secret>
DJANGO_ALLOWED_HOSTS=<backend-hostname>.onrender.com
CORS_ALLOWED_ORIGINS=http://localhost:5173
DB_NAME=<Neon-database-name>
DB_USER=<Neon-user>
DB_PASSWORD=<Neon-password>
DB_HOST=<Neon-hostname>
DB_PORT=5432
DB_SSLMODE=require
```

The temporary localhost CORS origin lets you test the API from your local frontend.
After creating the Render static site, replace it with the static site's HTTPS URL.

To load the sample roster into Neon once, temporarily set the database variables in
your ignored local `.env` to the same Neon connection details, then run from the
project root:

```bash
./.venv/bin/python backend/manage.py migrate
./.venv/bin/python backend/manage.py seed_roster
```

Do not run the seed command again after entering real data; it resets assignments.

### 3. Deploy React on Render

Create a **Static Site** from the same repository and branch. Set:

- Root Directory: `frontend`
- Build Command: `npm ci && npm run build`
- Publish Directory: `dist`

Set this environment variable for the static site:

```text
VITE_API_URL=https://<backend-hostname>.onrender.com/api
```

After the static site is created, update the Django service's
`CORS_ALLOWED_ORIGINS` to the static site's HTTPS URL and redeploy the backend.
Share the static site's URL as the project link.

### Alternative: run the Django API on Google Cloud Run

Cloud Run's free usage allowance is monthly and requires a billing account. Usage
over the allowance can be billed; budget alerts are not a hard spending cap. The
settings below limit the service to one instance and one request at a time, but
do not guarantee a zero bill.

The backend includes a Dockerfile. From the repository root, authenticate with
`gcloud`, select a billing-enabled Google Cloud project, then deploy:

```bash
gcloud run deploy datastraw-api \
  --source backend \
  --region us-east1 \
  --allow-unauthenticated \
  --cpu 2 \
  --memory 2Gi \
  --concurrency 1 \
  --min 0 \
  --max 1 \
  --timeout 240
```

In the Cloud Run service's **Variables & Secrets** settings, add:

```text
DJANGO_DEBUG=False
DJANGO_SECRET_KEY=<generate-a-new-random-secret>
DJANGO_ALLOWED_HOSTS=<Cloud-Run-hostname-without-https>
CORS_ALLOWED_ORIGINS=<Render-static-site-HTTPS-URL>
DATABASE_URL=<rotated-Neon-pooled-connection-string>
```

Keep `DJANGO_SECRET_KEY` and `DATABASE_URL` private. Use the actual Cloud Run
hostname for `DJANGO_ALLOWED_HOSTS`, and the frontend's full HTTPS origin for
`CORS_ALLOWED_ORIGINS`. The Neon schema is already migrated. If you add future
migrations, apply them to Neon before deploying the code that depends on them.

Finally, update the Render static site's `VITE_API_URL` to
`https://<Cloud-Run-hostname>/api` and redeploy the static site. Set a billing
budget and monitor usage; budget alerts alone do not stop charges.

## Run locally

Create a local `.env` from `.env.example` and set your PostgreSQL credentials.
Do not commit `.env`; it may contain local secrets.

Backend:

```bash
cd backend
../.venv/bin/python manage.py migrate
../.venv/bin/python manage.py seed_roster
../.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Frontend:

```bash
cd frontend
npm run dev -- --host 0.0.0.0
```

Open `http://localhost:5173`.
