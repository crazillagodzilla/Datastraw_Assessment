# 🗓️ Smart Roster Management System

*A browser-based tool for planning, generating, and validating employee rosters.*

Built with Django REST Framework, PostgreSQL, React, and an OR-Tools constraint solver.

## ✨ Features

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

## 🧰 Technology Stack

- **Frontend:** React, TypeScript, and Vite
- **Backend/API:** Python, Django, Django REST Framework, and Gunicorn
- **Database:** PostgreSQL (Neon)
- **Roster optimization:** Google OR-Tools CP-SAT

## 🏗️ Architecture

```mermaid
flowchart LR
    Planner[Planner]

    subgraph Browser["Browser"]
        UI["React + TypeScript<br/>Vite"]
        Export["CSV export"]
        UI -->|download| Export
    end

    subgraph Backend["Django backend"]
        API["Django REST Framework API"]
        Solver["OR-Tools CP-SAT<br/>Roster generator"]
        Validator["Roster validator"]
        API -->|generation request and inputs| Solver
        Solver -->|proposed assignments| API
        API -->|validate roster| Validator
        Validator -->|status and conflicts| API
    end

    DB[("PostgreSQL / Neon")]

    Planner --> UI
    UI <-->|REST / JSON| API
    API <-->|roster and configuration data| DB
```

## 📊 Performance and Hosting Notes

- **Local benchmark:** With 8 solver workers, roster generation took about **8.9 seconds**,
  peaked at approximately **688 MB of RAM**, and produced **zero validation errors**.
- **Hosting constraint:** The Render Free instance has a **512 MB memory limit**, below the
  observed peak. A previous deployed run ran out of memory during roster generation, though
  the Render version is currently working; memory use can vary with the roster workload.
- **Deployed demo caveat:** Treat hosted generation as workload-dependent: it may be slow or
  fail under higher memory demand. The local benchmark is a measurement, not a guarantee of
  hosted performance.
- **Starting estimate:** **2 vCPU, 2 GiB RAM, one concurrent request, at most one instance,
  and a 240-second request timeout.** This is an estimate, not a measured minimum or
  guarantee; actual needs depend on data size and runtime conditions.

## 🧠 Tradeoffs and answers to questions

1. **How did you model employees, brands, processes, pods, and their relationships?**

   A pod contains employees and can have an employee as its lead. Employees, brands, and
   processes are separate entities; `EmployeeAssignment` connects an employee to a
   brand/process pair as either its primary owner or relief. A `BrandProcessRule` defines
   staffing and operating days for each pair, while a monthly roster contains the resulting
   daily entries and validation conflicts.

2. **How does your system generate a roster and determine whether it satisfies the
   required constraints?**

   OR-Tools CP-SAT creates assignment choices for eligible employees on each operating day.
   Availability, configured weekly offs, and the limit of one brand per employee per day
   constrain those choices. The objective prioritizes meeting required coverage, then limits
   relief use and balances preferences and workload. A separate validator checks the
   generated roster and marks it validated only when there are no errors.

3. **How did you handle the difference between single-resource brands and brands with
   multiple employees?**

   Staffing is defined per brand/process pair. Each pair must have one primary owner and can
   have additional relief employees. When the required minimum is one, the primary can cover
   a single-resource pair alone; higher minimums require enough eligible relief assignments.
   The solver prefers the primary and uses relief when needed to meet coverage.

4. **What happens when an employee manages all processes for a brand but is unavailable on
   a required working day?**

   The unavailable employee is excluded from that day's candidate assignments across their
   processes. An eligible, available relief employee can cover the work. If coverage is still
   short, the validator records a `COVERAGE_GAP` error and may suggest available assigned
   replacements; it does not force an unavailable employee onto the roster.

5. **How does your system handle conflicting requirements or insufficient staffing?**

   The generator allows a penalized coverage shortfall so it can return the best feasible
   roster instead of silently assigning an ineligible person. Validation reports issues such
   as missing primary owners, coverage gaps, overlapping brands, unavailability, and
   assignments outside operating rules as errors. Overriding a preferred day off is a
   warning. A roster with errors remains a draft for human review.

6. **Which parts of the process did you automate, and which did you leave under human
   control? Why?**

   I automated schedule generation, constraint validation, conflict reporting, and CSV
   export. People remain responsible for maintaining assignments, staffing rules,
   availability, and preferences, and for reviewing conflicts and making manual edits. This
   keeps policy decisions and exceptions reviewable rather than having the solver guess how
   to resolve them.

7. **If the company doubled its team and brand count, what would you change about your
   solution?**

   The number of solver choices grows with eligible employees, brand/process rules, and days,
   so I would first profile model size, solve time, and memory with larger realistic data. I
   would then optimize candidate loading and constraint construction, and move generation to
   a background job with progress reporting. I would partition independent work only where
   that preserves cross-brand constraints.

8. **If you had one additional week to work on this, what would you improve first?**

   I would add authentication and role-based access because the current app has no login and
   includes data-changing operations. After that, I would focus on reliable roster generation
   under hosting memory limits, with larger load tests and clearer recovery when generation
   fails.

## 🚀 Run Locally

### Prerequisites

- Python with `venv` and `pip`
- Node.js with npm
- A running PostgreSQL database

### 1. Set up the backend

From the repository root, create the Python environment and install the backend
requirements:

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r backend/requirements.txt
```

### 2. Configure the database and load sample data

If you don't already have a local `.env`, copy `.env.example` to `.env` and update the
database settings for your local PostgreSQL database. Keep `.env` private and never commit
it. Apply migrations and load sample data into an empty, disposable local database. Do not
point this step at production or Neon; `seed_roster` resets sample assignment data when
rerun.

```bash
./.venv/bin/python backend/manage.py migrate
./.venv/bin/python backend/manage.py seed_roster
```

### 3. Start the backend

Run this in one terminal:

```bash
./.venv/bin/python backend/manage.py runserver 127.0.0.1:8000
```

### 4. Start the frontend

In a second terminal, install the frontend dependencies and start Vite:

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1
```

The frontend's `.env.example` sets `VITE_API_URL` to the local backend. Copy it to
`frontend/.env` only if you need to change that default. Open
`http://localhost:5173`.
