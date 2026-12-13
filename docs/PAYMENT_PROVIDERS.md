# Digital payment provider connection guide

Hopeful Generation Academy prioritizes **Telebirr, CBE Birr, and Awash Bank**. Chapa remains an optional connector. The application includes a secure connector contract, provider status UI, checkout initiation, immutable encrypted webhook evidence, replay protection, server-to-server reconfirmation, atomic balance/receipt updates, and administrator notifications.

All connectors fail closed until merchant onboarding and sandbox certification are complete. No screenshot, browser callback, or client-submitted success status can credit an invoice.

## Required confirmation sequence

1. An authorized student/guardian creates an idempotent pending payment for an invoice they can access.
2. The backend sends amount, ETB currency, school payment reference, return URL, and webhook URL to the configured provider over HTTPS.
3. The browser is sent only to the HTTPS checkout URL returned by the provider.
4. The provider sends a webhook to `/api/v1/payments/webhooks/{provider}/`.
5. The backend verifies HMAC-SHA256 over the **exact raw request body** using the configured webhook secret and signature header.
6. The backend re-queries the configured verification endpoint. It requires canonical `successful` status and exact provider reference, school payment reference, amount, and currency.
7. In one database transaction, it locks the payment/invoice, prevents duplicate provider references, credits once, recalculates the balance, creates one receipt, stores immutable encrypted evidence, and queues in-app notifications.
8. Replayed event IDs return the existing outcome and cannot create another credit or receipt.

If a provider's current contract uses RSA/JWS, certificate pinning, mTLS, a different canonical signing string, or different JSON fields, do **not** configure the generic connector. Add and test a provider-specific adapter against the current official sandbox contract first.

## Secure configuration

Use a secret manager or deployment environment—not source control, browser variables, chat, or database settings. For each prefix (`TELEBIRR`, `CBE_BIRR`, `AWASH`, or `CHAPA`) configure:

```text
{PREFIX}_API_KEY=
{PREFIX}_AUTH_SCHEME=Bearer
{PREFIX}_MERCHANT_ID=
{PREFIX}_INITIATE_URL=https://provider.example/...
{PREFIX}_VERIFY_URL_TEMPLATE=https://provider.example/.../{reference}
{PREFIX}_WEBHOOK_SECRET=
{PREFIX}_SIGNATURE_HEADER=X-Provider-Signature
{PREFIX}_SUCCESS_STATUSES=success,successful,completed,paid
```

Also configure:

```text
FRONTEND_URL=https://school.example.edu.et
PUBLIC_API_URL=https://school.example.edu.et/api/v1
```

`VERIFY_URL_TEMPLATE` must contain `{reference}`. Both provider endpoints must use HTTPS. A connector is shown as unavailable unless its API key, initiation URL, verification template, and webhook secret are all present.

## Expected provider response contract

The configurable adapter normalizes common provider field names. Initialization must return:

- HTTPS checkout URL: `checkout_url`, `payment_url`, `data.checkout_url`, or `data.payment_url`
- provider reference: `reference`, `transaction_id`, `data.reference`, `data.transaction_id`, or `data.tx_ref`

Webhook evidence must include a unique event ID and provider transaction reference. Verification must return:

- provider transaction reference
- school merchant reference / `tx_ref`
- canonical status
- exact amount
- ISO currency (`ETB`)

The live provider contract must be reviewed against these mappings before credentials are enabled.

## Provider onboarding checklist

For Telebirr, CBE Birr, and Awash separately:

1. Complete school merchant/KYC onboarding and obtain sandbox access through the provider's official channel.
2. Obtain the current API contract, IP/hostname requirements, signature specification, test accounts, refund rules, and certification checklist.
3. Register the exact production webhook URL and HTTPS return URL.
4. Confirm whether the provider uses HMAC over the raw body. If not, implement the documented provider-specific verifier rather than weakening validation.
5. Configure sandbox secrets in a secret manager and verify that the provider appears **Ready** on the Finance screen.
6. Test successful, failed, cancelled, expired, duplicate, delayed, wrong-amount, wrong-currency, unknown-reference, invalid-signature, stale-event, and provider-timeout cases.
7. Reconcile provider reports against payments, invoices, receipts, webhook evidence, and audit logs.
8. Obtain written sandbox certification/approval before switching endpoints and credentials to production.
9. Rotate credentials and webhook secrets under a documented schedule and incident process.

## Operational behavior

- A browser return only brings the user back to the Finance screen; it does not change payment status.
- Unavailable/time-out provider calls leave the payment pending and never issue a receipt.
- Invalid signatures are rejected and preserved as hashed/encrypted security evidence.
- Provider payloads are encrypted; ordinary administrators see only redacted status/reference summaries.
- Cash remains a separate, explicitly authorized cashier flow.
- Refund API/provider automation still requires provider-specific contracts and approval policy before release.
