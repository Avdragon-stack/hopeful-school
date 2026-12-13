# Database design

PostgreSQL is the production source of truth. Mutable business aggregates use UUID primary keys, `created_at`/`updated_at`, and `deleted_at` where recovery/audit semantics permit soft deletion. Monetary values use fixed-precision decimals. Dates are stored as Gregorian values; Ethiopian-calendar conversion is presentation-only.

```mermaid
erDiagram
  USER ||--o{ USER_ROLE : has
  ROLE ||--o{ USER_ROLE : grants
  ROLE ||--o{ ROLE_PERMISSION : contains
  PERMISSION ||--o{ ROLE_PERMISSION : assigned
  USER ||--o{ LOGIN_SESSION : opens
  USER ||--o{ LOGIN_HISTORY : records
  USER ||--o{ VERIFICATION_TOKEN : owns
  USER ||--o{ OAUTH_IDENTITY : links
  USER ||--o| ACCOUNT_PROFILE : completes
  USER ||--o{ ROLE_REQUEST : requests
  STUDENT ||--o{ STUDENT_GUARDIAN : linked
  GUARDIAN ||--o{ STUDENT_GUARDIAN : cares_for
  STUDENT ||--o{ ENROLLMENT : has
  ACADEMIC_YEAR ||--o{ ENROLLMENT : scopes
  GRADE_LEVEL ||--o{ CLASS_ROOM : contains
  CLASS_ROOM ||--o{ ENROLLMENT : includes
  CLASS_ROOM ||--o{ ATTENDANCE_SESSION : has
  ATTENDANCE_SESSION ||--o{ ATTENDANCE_RECORD : contains
  ENROLLMENT ||--o{ ATTENDANCE_RECORD : marks
  EXAM ||--o{ EXAM_RESULT : produces
  ENROLLMENT ||--o{ EXAM_RESULT : receives
  STUDENT ||--o{ INVOICE : billed
  INVOICE ||--o{ PAYMENT : settles
  PAYMENT ||--o| RECEIPT : generates
  USER ||--o{ AUDIT_LOG : performs
```

## Account constraints

- Email is unique case-insensitively.
- Only one pending role request may exist per user.
- OAuth provider subject and `(user, provider)` links are unique.
- Tracked refresh-session identifiers are unique and revocable.
- Verification/challenge tokens are stored only as hashes and are one-time/expiring.
- Protected roles are not self-requestable; assignment records preserve the administrator actor.

## Academic and finance constraints

- Only one active enrollment per student and academic year.
- Attendance is unique per `(session, enrollment)`; provider/scan idempotency keys are unique.
- Class, teacher, and room timetable overlaps are checked through database-backed conflict validation.
- Payment provider references, idempotency keys, and receipt numbers are unique.
- Marks are unique per `(exam, enrollment)` and cannot exceed the exam maximum.
- Only one academic year can be current; closed years reject ordinary writes.

## Protected identity schema

Phase 3 implements consent documents, immutable guardian consent events, one-time capture sessions, immutable liveness evidence, encrypted protected-photo versions, append-only photo reviews/access logs, digital IDs, and gate scan events. Only one approved photo and one active card may exist per user; replacements revoke/version existing records rather than overwriting evidence.

## Phase 4 schema expansion

The approved plan adds Telebirr/CBE Birr/Awash/Chapa webhook evidence, provider reconfirmation, payment allocation, installment/discount/scholarship detail, refund, receipt, ledger, and notification-outbox records. Financial evidence remains immutable and all confirmed allocation/balance/receipt/outbox changes commit atomically.

Django migrations are the executable schema. Production migration validation must run against PostgreSQL, not only SQLite.
