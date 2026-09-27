# Hopeful Generation Academy — Architecture

## System context

Hopeful Generation Academy uses an API-first modular monolith. A Next.js web/PWA client and backend-for-frontend (BFF) communicate with a versioned Django REST Framework API. PostgreSQL is the transactional source of truth; Redis/Celery, encrypted S3-compatible storage, email, SMS, Telebirr/CBE Birr/Awash/Chapa, and liveness providers are replaceable adapters.

```mermaid
flowchart LR
  Browser[Responsive EN / AM browser UI] -->|HTTPS| BFF[Next.js BFF]
  BFF -->|Bearer JWT, server side| API[Django REST API]
  API --> DB[(PostgreSQL)]
  API --> Cache[(Redis)]
  API --> Store[(Encrypted private object storage)]
  API --> Queue[Celery workers]
  Queue --> Notify[Email / SMS / in-app]
  API --> Pay[Telebirr / CBE Birr / Awash / Chapa]
  API --> Live[Liveness provider]
  API --> Observe[Logs / metrics / error tracking]
```

## Application boundaries

- **accounts**: registration, verification/reset, Google OIDC identities, onboarding, role requests, approvals, tracked sessions, TOTP, and lifecycle status.
- **core**: school settings, immutable audit events, shared UUID/soft-delete behavior, integrations, health, search, and backups.
- **students**: applications, guardians, consent, student identity, protected documents/photos, verification, and enrollment.
- **academics**: academic years, grades/classes, teachers, subjects, timetable, exams, marks, and assignments.
- **attendance**: idempotent attendance sessions, records, and QR/RFID scans.
- **finance**: fee structures, immutable invoice lines, provider transactions, allocations, receipts, and refunds.
- **communications**: announcements, events, in-app notifications, templates, and delivery queue.
- **operations**: library, transportation, inventory, discipline, leave, and confidential counseling.

## Identity and session flow

The browser never stores tokens in localStorage. Email/password and Google OIDC both return to the same onboarding state machine. The BFF stores access and refresh tokens in HttpOnly cookies; state-changing BFF requests reject cross-origin submissions. Access tokens are bound to a server-side `LoginSession`, so logout, logout-all, password reset, suspension, and rejection invalidate access immediately. Rotating refresh tokens are blacklisted and may be used only while the tracked session remains active.

Account status is an independent activation gate:

`pending_email → onboarding → pending_approval → approved → active`

Administrator role approval stops at `approved`. Phase 3 photo/liveness approval is the only normal transition to `active`. Protected APIs require both an active account and their granular permission code.

## Runtime and deployment

The frontend is stateless apart from encrypted/HttpOnly browser cookies. Horizontal frontend and API replicas share PostgreSQL and Redis. Nginx or a managed load balancer terminates TLS. Production protected media belongs in encrypted private object storage and is returned only through short-lived authorized URLs. Camera captures must be created in-app; protected account photos do not accept gallery uploads.

## Security decisions

- Deny by default; endpoint actions map to database permission codes and scoped querysets.
- Argon2 is the first password hasher, with Django validators and temporary sign-in lockout.
- Google OIDC validates state, nonce, PKCE, issuer, audience, signature, expiry, and verified email.
- TOTP secrets and sensitive identifiers use application-layer encryption; provider credentials remain server-side.
- Identity and payment success require authorized review/provider evidence. Screenshots and browser callbacks are never confirmation.
- Digital payment success requires both signature-verified provider webhook evidence and provider API reconfirmation under an idempotent transaction.
- Counseling, discipline, payroll, identity/photo, and finance permissions are separate.
- Audit events are application-immutable; production database privileges should also deny audit-table UPDATE/DELETE.
- Exact origin/host allowlists, secure headers, throttles, bounded inputs, dependency scanning, and private-media malware scanning are required.

## Scaling path

Start with redundant frontend/API replicas, managed PostgreSQL, Redis workers, and private object storage. Add read replicas/materialized views for reporting and a dedicated search adapter when needed. The current design is single-school; multi-tenancy would require adding `school_id` to aggregate roots and every authorization scope.
