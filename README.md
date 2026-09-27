# Hopeful Generation Academy

A production-oriented school management, identity/security, and fee-collection platform for Hopeful Generation Academy. The repository contains a Django REST API, PostgreSQL schema, responsive bilingual Next.js portal, granular RBAC, audit logging, tests, and container deployment assets.

> **Delivery status:** The credential-independent application, security remediation, bilingual operational portals, live reporting, protected identity workflow, calculated invoice issuance, and verified-payment boundary are implemented and validated. Certified production liveness, genuine Telebirr/CBE Birr/Awash contracts and credentials, Google/SMTP tenant acceptance, private cloud object storage, and target-infrastructure testing remain external deployment gates. See the [security review](docs/SECURITY_REVIEW.md), [approved plan](docs/HGA_PHASE_1_PLAN.md), and [roadmap](docs/ROADMAP.md). External integrations always fail closed until configured.

## Implemented

### Identity and account lifecycle

- Email/password signup, one-time email verification, secure password reset, Google OIDC with server-side state/nonce/PKCE, rate limiting, and lockout history.
- Short-lived JWT access tokens and rotating refresh tokens in HttpOnly/SameSite cookies.
- Server-tracked sessions with immediate invalidation on logout, logout-all, password reset, rejection, or suspension.
- Optional TOTP for teachers and administrators with encrypted secrets and one-time recovery-code generation.
- One onboarding flow for email and Google users, English/Amharic UI, and mobile-first account status screens.
- Users may request only self-service roles. Administrators with explicit approval and assignment permissions review requests; protected roles cannot be self-requested.
- Approval advances an account only to `approved`. Main-system access remains denied until live-photo review activates the account.

### Protected identity and digital ID

- Versioned English/Amharic guardian-consent evidence for linked minors; every grant/revocation records the exact document hash and actor context.
- Live browser camera flow with one-time expiring sessions and no protected-photo file/gallery upload endpoint.
- Fail-closed liveness provider boundary. The local development adapter is explicitly non-biometric and cannot satisfy production-grade approval when production evidence is required.
- Validated camera images are application-encrypted before database storage; content is returned only through authorized, no-store endpoints and every access is recorded.
- Administrator review queue with approve/reject/retake evidence, activation transaction, one-current-photo/card constraints, printable digital IDs, private QR generation, rate-limited authenticated gate checks, and invalid results for inactive/revoked/expired identities.

### School platform foundation

- Granular database-backed permissions and strict object-scoping boundaries for administrators, teachers, students, guardians, finance users, and security staff.
- Configurable school identity, the supplied official blue/gold Academy crest with configurable branding, English/Amharic translation files, responsive portal, and light/dark themes.
- Students, guardians, applications, enrollment, academics, timetable, exams, assignments, attendance, finance, communications, library, transport, inventory, HR leave, discipline, and counseling schemas/APIs.
- Fixed-precision invoices and balances, idempotency/audit boundaries, pending provider payments, manual-payment controls, and receipts. Telebirr, CBE Birr and Awash are the primary digital-payment targets, with Chapa retained as an optional connector. Secure initiation, immutable webhook evidence, replay defense and provider reconfirmation boundaries are implemented; live credentials and provider-specific sandbox certification remain pending.
- Structured API errors and request IDs, immutable application audit records, health checks, OpenAPI/Swagger, backups, Docker/Nginx assets, and automated tests.

No screenshot, browser callback, or client claim can confirm a payment. Production confirmation will require a signature-verified provider webhook followed by Telebirr, CBE Birr, Awash, or Chapa API reconfirmation and an atomic payment, invoice-balance, receipt, and notification update.

## Documentation

- [Approved Phase 1 architecture, RBAC, schema, screens, and wireframes](docs/HGA_PHASE_1_PLAN.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Database](docs/DATABASE.md)
- [REST API](docs/API.md)
- [Authentication and RBAC](docs/RBAC.md)
- [Security](docs/SECURITY.md)
- [Security remediation and validation report](docs/SECURITY_REVIEW.md)
- [Payment provider connection guide](docs/PAYMENT_PROVIDERS.md)
- [Roadmap](docs/ROADMAP.md)
- [Linux/cloud deployment](docs/DEPLOYMENT.md)
- [Windows development](docs/WINDOWS_DEVELOPMENT.md)
- [User guide](docs/USER_GUIDE.md)

## Local development

Requirements: Python 3.11+, Node.js 22+, and PostgreSQL 16+ (SQLite may be used only for local tests).

```bash
cp .env.example .env
# Configure local database, allowed hosts/origins, and development-only DEBUG.
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend
python manage.py migrate
python manage.py seed_demo                 # development only
python manage.py runserver 0.0.0.0:8000
```

In a second terminal:

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000`; API documentation is at `http://localhost:8000/api/docs/`.

Development seed login: `admin@demo.edumanage.et` / `ChangeMe!2026` unless `DEMO_PASSWORD` was set. These compatibility demo credentials are local-only and must never be deployed.

## Verification

```bash
cd backend && ../.venv/bin/pytest
cd ../frontend && npm run typecheck && npm run build && npm audit --omit=dev
```

## Docker

```bash
cp .env.example .env
# Set strong unique secrets and POSTGRES_PASSWORD.
docker compose up --build
```

Production requires HTTPS, managed secrets, PostgreSQL, encrypted private media, off-site tested backups, monitoring, provider-certified integrations, accessibility/security testing, and completion of the remaining roadmap phases. Never run `seed_demo` in production.
