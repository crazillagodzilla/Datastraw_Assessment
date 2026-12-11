# Smart Roster Management System

Browser-based roster planning application built with Django REST Framework, PostgreSQL, and React TypeScript.

## Features

- Manage pods, employees, brands, processes, assignments, coverage rules, holidays, and availability
- Generate day-level monthly rosters
- Generate schedules with OR-Tools CP-SAT constraint solver
- Model primary owners separately from shared relief eligibility
- Cover routine weekly offs and leave with relief staff; prioritize coverage over preferences
- Edit individual working/off assignments and revalidate immediately
- Validate mandatory coverage and overlapping responsibilities
- View rosters in a company-wide employee matrix
- Publish only rosters without mandatory conflicts
- Seed 30 employees and 25 brands (20 with one primary owner and shared relief, 5 with dedicated relief support)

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
