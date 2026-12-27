# SMARTCARE authentication and identity

## Implementation sequence

Authentication is introduced incrementally. This change establishes the
database storage and cryptographic primitives; API endpoints and delivery
adapters are added in a subsequent change.

## Passwords

- Hash passwords with Argon2id.
- Use a 12-character minimum and a 128-character maximum.
- Never log, return, or persist plaintext passwords.
- Verify passwords using the Argon2 implementation and rehash when parameters
  change.

## Sessions

- Generate opaque, cryptographically random session tokens.
- Persist only SHA-256 token digests; never persist raw bearer or cookie tokens.
- Keep session state server-side so sessions can be revoked centrally.
- Web sessions use Secure, HttpOnly, SameSite cookies and a CSRF token.
- Mobile sessions use the Authorization Bearer header and do not use cookies.
- Expire sessions and revoke them on logout, password reset, or account
  suspension.

## One-time tokens

Email verification and password recovery use separate, purpose-bound,
single-use tokens. Persist only token digests. Enforce expiry and atomic
consumption in the API layer.

## Throttling

Use database-backed fixed-window counters so limits apply across API workers.
Bucket keys must be generated from server-side keyed digests; do not store raw
email addresses or IP addresses in the rate-limit table.

## Authorisation

Authentication establishes identity; it does not grant access to every
resource. Enforce role, facility scope, resource ownership, and action
permissions in backend dependencies and queries. Platform administration
does not imply clinical-record access.

## Delivery and deployment

Email verification and password recovery require a configured email delivery
adapter before production registration is enabled. Development may use a
local-only delivery adapter. Never return verification or reset tokens from
production endpoints.

## Security and privacy boundaries

- Do not include passwords, raw tokens, or secrets in logs or audit metadata.
- Use generic responses for login, registration, and password recovery where
  account enumeration is possible.
- Revoke active sessions after password reset and account suspension.
- Apply request-size limits, TLS, origin checks, CSRF protection, and
  appropriate CORS configuration at the API boundary.
- Keep clinical authorisation separate from platform administration.
