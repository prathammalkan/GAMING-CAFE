# DEMON ZONE — Gaming Cafe & Booking Platform

[![CI](https://github.com/prathammalkan/GAMING-CAFE/actions/workflows/ci.yml/badge.svg)](https://github.com/prathammalkan/GAMING-CAFE/actions/workflows/ci.yml)
[![Live Production](https://img.shields.io/badge/Live-Vercel-000000?style=flat-square&logo=vercel)](https://gamezone-bay-theta.vercel.app)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg?style=flat-square)](./LICENSE)
[![Security Policy](https://img.shields.io/badge/Security-Policy-green.svg?style=flat-square)](./SECURITY.md)

> A full-stack gaming lounge booking, station management, catalog wishlist, and cafe commerce platform built with Django 6, PostgreSQL (Neon), and WhiteNoise (`21` automated Django tests + strict `--deploy` checks).

**Live Production:** https://gamezone-bay-theta.vercel.app  
**Health Check:** https://gamezone-bay-theta.vercel.app/health/

---

## Engineering & Security Highlights

* **Overlap-Safe Station Booking Engine:** Enforces date + time-slot collision checks including overnight midnight wrap (`target_date + 1`) and validates cancellation eligibility (`can_cancel`).
* **Production-Hardened Django Settings:**
  * Fail-closed `SECRET_KEY` (>= 50 chars, non-insecure prefix when `DEBUG=False`) and required `DATABASE_URL` in hosted environments.
  * Dynamic Vercel host & HTTPS `CSRF_TRUSTED_ORIGINS` normalization, `X-Frame-Options: DENY`, HSTS, strict Content-Security-Policy middleware (`core.middleware.SecurityHeadersMiddleware`), and per-IP signup/auth rate limiting.
  * Structured security audit logging (`core.audit`) for logins, bookings, orders, rate-limit trips, data exports, and deletions.
* **DPDP Self-Service Controls:** Built-in user account data export and permanent account deletion workflows.
* **SEO & Health Probe:** Dynamic Django sitemap, `/stations/` route, and DB-backed `/health/` readiness check (`SELECT 1`).

---

## Tech Stack

* **Backend:** Python 3.12 · Django 6.1 · Gunicorn
* **Database:** PostgreSQL (`dj-database-url`, `psycopg[binary]`, Neon in production; SQLite in local dev)
* **Static Serving & Deployment:** WhiteNoise (`CompressedStaticFilesStorage`) · Vercel (`@vercel/python`)

---

## Local Setup & Verification

```bash
git clone https://github.com/prathammalkan/GAMING-CAFE.git
cd GAMING-CAFE
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

```bash
# Run migrations & local server
python gamezone/manage.py migrate
python gamezone/manage.py runserver

# Run test suite & production security checks
python gamezone/manage.py test core
SECRET_KEY="local-check-key-at-least-50-characters-long-123456" DEBUG=False python gamezone/manage.py check --deploy
```

---

## Security & License

* Security disclosure guidelines: [SECURITY.md](./SECURITY.md)
* License: [MIT](./LICENSE)
