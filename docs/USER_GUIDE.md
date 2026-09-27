# Hopeful Generation Academy user guide

## Registration and sign-in

Create an account with email/password or Google. Email/password users must open the one-time verification link. Complete the profile, choose only an eligible requested role, accept the privacy notice, and submit it for school review. Requesting a role does not assign it.

An administrator verifies the request and assigns an approved role. The account then shows **Photo required**; main-system access remains locked until Phase 3 live capture/liveness and administrator photo review are complete. Five failed passwords temporarily lock sign-in. Use the verified reset workflow rather than sharing credentials.

Teachers and administrators may enable TOTP after activation. Store recovery codes in an approved secure location. The Sessions screen/API can revoke a device; logout-all ends every tracked session immediately.

## Administrator account review

Open **Approvals**, inspect the applicant's verified email, profile, requested role, and reason, then approve or reject with a clear reason. Protected administrator roles are never available through self-service. Suspension immediately ends the user's sessions; reactivation restores the prior lifecycle status but does not bypass photo approval.

## Photo and guardian workflow (Phase 3)

Protected photos must be captured live in the application—do not accept gallery files. Verify the guardian link and record guardian consent before capturing a minor. Camera capture is not proof of liveness; wait for authoritative provider evidence and administrator review. Suspend or revoke questionable identities and preserve audit evidence.

## Teacher workflow

Open Attendance, choose an assigned class/date, set Present/Absent/Late/Excused, and save. Enter marks only for assigned classes and within exam limits. Teachers must not access finance, salary, settings, or unrelated students.

## Finance workflow (Phase 4 controls)

Select the correct student/invoice. Confirm cash only after authorized physical receipt. Digital payments remain Pending until a signed Telebirr, CBE Birr, Awash, or Chapa webhook is verified and the backend reconfirms the transaction directly with that provider. A screenshot or browser message is supporting material only and never confirms payment. Successful confirmation atomically updates allocations/balances and issues a receipt.

## Parent/student access

Portals are object-scoped: a guardian may switch only among linked children; a student sees only their own profile, class, timetable, attendance, work, results, documents, and permitted billing information.

## Security gate (Phase 3)

Scan the digital ID QR through the authorized gate screen. Trust only the current online verification result. Suspended, revoked, expired, unapproved, or replaced credentials must display invalid. Security staff do not receive broad student, academic, or finance access.

## Privacy

Do not copy photo/identity, counseling, discipline, medical, payroll, or payment data outside approved workflows. Use search and exports only for an authorized school purpose. Sensitive changes and review decisions are audited.
