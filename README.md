# DEMON ZONE — Gaming Cafe & Booking Platform

[![CI](https://github.com/prathammalkan/GAMING-CAFE/actions/workflows/ci.yml/badge.svg)](https://github.com/prathammalkan/GAMING-CAFE/actions/workflows/ci.yml)
[![Live Production](https://img.shields.io/badge/Live-Vercel-000000?style=flat-square&logo=vercel)](https://gamezone-bay-theta.vercel.app)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square)](./LICENSE)
[![Security Policy](https://img.shields.io/badge/Security-Policy-green.svg?style=flat-square)](./SECURITY.md)

> A full-stack gaming lounge booking, station availability, catalog wishlist, and cafe commerce platform built with Django 6, PostgreSQL (Neon), WhiteNoise, and Vercel (`21` automated Django tests + strict `--deploy` checks).

**Live Production:** https://gamezone-bay-theta.vercel.app  
**Health Check:** https://gamezone-bay-theta.vercel.app/health/

---

## Try a station listing with synthetic data

Install the Python dependencies, then run `python scripts/smoke_local.py`. It migrates a temporary SQLite database, inserts a synthetic PC station, and checks that `/health/` succeeds and `/stations/` renders that station. No production credentials, database, or reservations are involved. CI runs the same smoke check.

---

## Motive

Physical gaming cafes struggle with manual WhatsApp/walk-in PC scheduling, double-booked overnight slots crossing midnight, and disconnected snack counter billing.  
**DEMON ZONE** unifies gaming catalog discovery, live collision-checked seat reservations, and cafeteria ordering into one fail-closed Django platform with database-backed concurrency checks and structured security auditing.

---

## What It Contains

* **Domain Models (`gamezone/core/models.py`):** `Genre`, `Platform`, `Game`, `GalleryImage`, `Review`, `Wishlist`, `GamingStation`, `GameBooking`, `FoodItem`, `FoodOrder`, `FoodOrderItem` (all inheriting `TimeStampedModel`).
* **Customer & Commerce Routes (`gamezone/core/urls.py`):**
  * Catalog & Engagement: `/browse/`, `/games/<slug>/`, `/games/<slug>/wishlist/`, `/games/<slug>/review/delete/`, `/wishlist/`.
  * Station Reservations: `/stations/`, `/book/`, `/api/station-availability/`, `/bookings/<int:booking_id>/cancel/`.
  * Cafe Commerce: `/cafeteria/`, `/cart/`, `/cart/add/<int:item_id>/`, `/cart/remove/<int:item_id>/`, `/cart/clear/`, `/cart/checkout/`, `/orders/<int:order_id>/cancel/`.
  * Account & Governance: `/signup/`, `/dashboard/`, `/account/export/`, `/account/delete/`, `/privacy/`, `/terms/`.
  * Platform & SEO: `/health/` (`SELECT 1` readiness probe), `robots.txt`, `llms.txt`, `sitemap.xml`.
* **Security Middleware & Audit Logging:** `core.middleware.SecurityHeadersMiddleware`, `core.audit`, and `21` unit/integration tests in `core`.

---

## Core Use Cases

1. **Gamer Slot Reservation:** Check real-time availability on PC/console rigs (`/api/station-availability/`) and book hourly or overnight sessions without collisions.
2. **Game Library & Community Reviews:** Browse lounge-installed titles by genre/platform, save wishlists, and post/delete reviews.
3. **In-Seat Cafe Ordering:** Add snacks/beverages to a session cart, place food orders, and cancel eligible orders from the user dashboard.
4. **DPDP Account Sovereignty:** Download full structured account data (`/account/export/`) or permanently erase account records (`/account/delete/`).

---

## How It Works — Procedures & Workflows

### 1. Overlap-Safe Station Booking & Midnight Wrap Procedure
1. User selects a `GamingStation`, start date/time, and duration via `/book/` (after querying `/api/station-availability/`).
2. Booking validation computes time intervals — explicitly handling sessions that wrap past midnight onto `target_date + 1`.
3. Conflicting existing `GameBooking` windows are rejected atomically before persisting; cancellations verify `can_cancel` ownership & window rules.

### 2. Fail-Closed Production Security & Audit Procedure
1. When `DEBUG=False`, Django startup enforces a non-insecure `SECRET_KEY` (`>= 50` chars) and mandatory PostgreSQL `DATABASE_URL` (`dj-database-url`).
2. `CSRF_TRUSTED_ORIGINS` dynamically normalizes Vercel HTTPS deployment hosts.
3. `core.middleware.SecurityHeadersMiddleware` injects `X-Frame-Options: DENY`, HSTS, and Content-Security-Policy headers; per-IP rate limiting protects signup and auth forms.
4. Security-sensitive actions (logins, bookings, food orders, rate-limit trips, data exports, account deletions) emit structured logs through `core.audit`.

---

## Tech Stack

* **Backend:** Python 3.12 · Django 6.1 · Gunicorn
* **Database:** PostgreSQL (`dj-database-url`, `psycopg[binary]`, Neon in production; SQLite in local dev)
* **Static Serving & Deployment:** WhiteNoise (`CompressedStaticFilesStorage`) · Vercel (`@vercel/python`)

---

## Local setup

Django reads process environment variables. Copying the example environment file alone does not configure the app. A local run uses SQLite when `DATABASE_URL` is unset.

```bash
git clone https://github.com/prathammalkan/GAMING-CAFE.git
cd GAMING-CAFE
python -m venv .venv
```

macOS/Linux:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
unset DATABASE_URL
export DEBUG=True
python gamezone/manage.py migrate
python gamezone/manage.py runserver
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
$env:DEBUG = "True"
python gamezone/manage.py migrate
python gamezone/manage.py runserver
```

Open `http://127.0.0.1:8000/stations/`. The local database starts empty; use Django admin to add stations. For deployment, configure a dedicated `SECRET_KEY`, a PostgreSQL `DATABASE_URL`, and `DEBUG=False` on the host rather than reusing local settings.

Run `python gamezone/manage.py test core` for the Django suite.

---

## Security & License

* Disclosure Policy: [SECURITY.md](./SECURITY.md)
* License: [MIT](./LICENSE)
