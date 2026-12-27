# SMARTCARE authentication and identity

## Implemented API

All endpoints are under `/api/v1`.

- `POST /auth/register`: creates a pending patient account and issues an
  email-verification token through the configured delivery adapter.
- `POST /auth/verify-email`: atomically consumes a valid, unexpired
  verification token and activates the pending account.
- `POST /auth/login`: checks email/IP rate limits and creates a server-side
  session for a verified, active account.
- `POST /auth/logout`: revokes the current session.
- `GET /users/me`: returns the authenticated user's basic profile.

Registration is deliberately enabled only in development/test until a real
email delivery provider and operational controls are configured.

## Passwords

- Hash passwords with Argon2id.
- Use a 12-character minimum and a 128-character maximum.
- Never log, return, or persist plaintext passwords.
- Rehash passwords when Argon2 parameters change.

## Sessions

- Generate opaque, cryptographically random session tokens.
- Persist only SHA-256 token digests; never persist raw bearer or cookie tokens.
- Web sessions use Secure (outside local development), HttpOnly, SameSite=Lax
  cookies and a double-submit CSRF check.
- Mobile sessions use the Authorization Bearer header and do not use cookies.
- Web sessions expire after 12 hours; mobile sessions expire after 30 days.
- Logout revokes the server-side session.
- Suspended accounts cannot use existing sessions.

The web client must send the `smartcare_csrf` cookie value in the
`X-CSRF-Token` header on state-changing requests authenticated by the
`smartcare_session` cookie. The session cookie is HttpOnly.

## One-time tokens

Email verification uses purpose-bound, single-use tokens. Only SHA-256 token
digests are persisted. Consumption is atomic and checks expiry. Password
recovery remains a subsequent milestone.

## Throttling

Login attempts consume separate email and client-IP buckets in the database.
Bucket keys are HMAC-SHA-256 digests, never raw email addresses or IP
addresses. The fixed window is 15 minutes with a maximum of 10 attempts per
bucket. Configure `AUTH_RATE_LIMIT_SECRET` with at least 32 random bytes
outside development/test.

## Development email adapter

The console adapter is restricted to `APP_ENV=development` or `test`.
It writes the verification token and local API endpoint to the API log.
Complete verification with a POST request containing the token in JSON. This
is not a production email service and must not be used with real patient
accounts. Production registration remains disabled until a provider adapter,
delivery monitoring, resend flow and appropriate abuse controls are
implemented.

## Authorisation

Authentication establishes identity; it does not grant access to every
resource. New registrations receive only the public `patient` role. Clinical
roles must be provisioned through a controlled administrative process, never
by public registration.

## Security and privacy boundaries

- Do not include passwords, raw tokens, or secrets in audit metadata.
- Login and registration responses avoid disclosing whether an account exists.
- Apply request-size limits, TLS, explicit origin/CORS validation, CSRF
  protection, and appropriate deployment proxy settings before production.
  Origin validation and CORS policy are deployment prerequisites, not yet
  implemented by this API milestone.
- Trust client IP headers only when configured behind a trusted proxy.
- Keep clinical authorisation separate from platform administration.
- All demonstration accounts and records must be synthetic.
