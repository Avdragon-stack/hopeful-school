# Hopeful Generation Academy REST API

Base path: `/api/v1/`. OpenAPI: `/api/schema/`; Swagger UI: `/api/docs/`.

## Conventions

- JSON bodies, ISO-8601 timestamps, UUID business identifiers, and fixed-precision monetary values.
- Collections use `{count,next,previous,results}` pagination.
- Filtering, ordering, and search use query parameters.
- Errors use `{type, code, message, details, request_id}`.
- Dangerous attendance/financial mutations require idempotent service boundaries.
- The API and database are authoritative; optimistic browser state never confirms identity or payment success.

## Account and identity routes

| Purpose | Route |
|---|---|
| Sign up / sign in / refresh | `auth/signup/`, `auth/token/`, `auth/token/refresh/` |
| Verify/resend email | `auth/email/verify/`, `auth/email/resend/` |
| Request/confirm password reset | `auth/password/reset/request/`, `auth/password/reset/confirm/` |
| Complete Google OIDC | `auth/google/complete/` |
| Current user and onboarding | `auth/me/`, `auth/onboarding/profile/` |
| Session list/revoke | `auth/sessions/`, `auth/sessions/{id}/revoke/` |
| Logout current/all | `auth/logout/`, `auth/logout-all/` |
| TOTP setup/confirm/challenge | `auth/two-factor/setup/`, `auth/two-factor/confirm/`, `auth/two-factor/login/` |
| Review role requests | `admin/role-requests/`, `admin/role-requests/{id}/approve/`, `.../reject/` |
| Suspend/reactivate | `admin/accounts/{id}/suspend/`, `.../reactivate/` |

## Protected identity routes

| Purpose | Route |
|---|---|
| Identity/consent state | `identity/status/`, `identity/consent-documents/` |
| Linked-minor options and immutable consent events | `identity/guardian-consents/options/`, `identity/guardian-consents/` |
| Start and submit one-time live capture | `identity/capture-sessions/`, `identity/captures/submit/` |
| Authorized protected photo content | `identity/photos/{id}/content/` |
| Administrator photo review | `identity/photo-reviews/`, `identity/photo-reviews/{id}/review/` |
| Own/admin digital ID | `identity/me/digital-id/`, `identity/cards/` |
| Private QR image / credential revocation | `identity/cards/{id}/qr/`, `identity/cards/{id}/revoke/` |
| Authenticated online gate check | `identity/gate/verify/` |

Capture accepts a JSON camera data URL bound to a short-lived server session—not a multipart/gallery upload. Production capture fails closed until a certified liveness adapter is available. Photo content requires authentication and object scope; gate photo grants expire in 60 seconds and responses are `private, no-store`.

## Platform resources

| Area | Routes |
|---|---|
| Dashboard/search | `dashboard/summary/`, `search/` |
| Students | `students/`, `guardians/`, `enrollments/`, `applications/`, `identity-verifications/`, `student-documents/` |
| Academics | `academic-years/`, `grade-levels/`, `classes/`, `subjects/`, `staff/`, `timetable/`, `exams/`, `results/`, `assignments/`, `assignment-submissions/` |
| Attendance | `attendance/sessions/`, `attendance/records/`, `attendance/staff/`, `attendance/scan/` |
| Finance baseline | `fee-types/`, `fee-structures/`, `invoices/`, `payments/`, `receipts/` |
| Communications | `announcements/`, `notifications/`, `events/` |
| Operations | `library/books/`, `library/loans/`, `transport/vehicles/`, `transport/routes/`, `inventory/`, `discipline/`, `counseling/`, `staff-leave/` |
| Administration | `settings/`, `audit-logs/`, `backups/` |
| Public verification | `public/certificates/verify/{certificate_id}/` |

Digital payment endpoints include `payment-providers/`, `payments/initiate_digital/`, and the unauthenticated-but-signature-protected `payments/webhooks/{provider}/`. Telebirr, CBE Birr, Awash, and optional Chapa connectors remain unavailable until all HTTPS endpoints, merchant credentials, and webhook secrets are configured. A valid signature alone never credits an invoice: the backend re-queries the provider, matches reference/amount/currency, preserves encrypted immutable evidence, rejects replay, and applies the payment/balance/receipt/notification changes in one database transaction. Each live connector still requires the provider's current sandbox certification.
