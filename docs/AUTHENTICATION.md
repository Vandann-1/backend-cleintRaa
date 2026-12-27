# Authentication Architecture (Identity Service)

Authentication is owned exclusively by **`services/identity-service`** (`apps/accounts`) using Django 5.2 LTS, Argon2 password hashing, and `djangorestframework-simplejwt`.

## Endpoints (`/api/v1/`)

| Method | Endpoint | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register/` | Public | Create user, dispatch verification email, return JWT pair |
| `POST` | `/api/v1/auth/login/` | Public | Authenticate normalized email + Argon2 password, return JWT pair |
| `POST` | `/api/v1/auth/logout/` | Bearer | Blacklist refresh token |
| `POST` | `/api/v1/auth/token/refresh/` | Public | Rotate refresh token and blacklist old token |
| `POST` | `/api/v1/auth/verify-email/` | Public | Confirm email using single-use verification token |
| `POST` | `/api/v1/auth/resend-verification/` | Public | Resend verification link (non-enumerating) |
| `POST` | `/api/v1/auth/forgot-password/` | Public | Send password reset link (non-enumerating) |
| `POST` | `/api/v1/auth/reset-password/` | Public | Reset password and revoke all outstanding refresh tokens |
| `POST` | `/api/v1/auth/change-password/` | Bearer | Update password and revoke all outstanding refresh tokens |
| `GET` / `PATCH` | `/api/v1/users/me/` | Bearer | Read or update safe profile fields |
| `POST` | `/api/v1/users/me/deactivate/` | Bearer | Deactivate account and revoke all outstanding refresh tokens |

## Security Controls

1. **Password Hashing**: `Argon2PasswordHasher` is primary, enforcing `MinimumLengthValidator(min_length=10)` plus similarity, common, and numeric checks.
2. **Token Storage**: Email verification and password reset tokens are generated with `secrets.token_urlsafe(32)` and stored in `accounts_token` **only as SHA-256 hashes** (`token_hash`).
3. **Refresh Token Rotation & Revocation**: `ROTATE_REFRESH_TOKENS=True` and `BLACKLIST_AFTER_ROTATION=True`. Password reset, password change, and account deactivation blacklist every outstanding refresh token for the user.
4. **Anti-Enumeration**: `resend-verification` and `forgot-password` always return HTTP `200`, and failed logins return a uniform `401 Invalid email or password.`
5. **Cross-Service Verification**: Downstream services (`workspace-service`, `authorization-service`) verify JWTs statelessly via `JWTStatelessUserAuthentication` using the shared signing key without querying `identity_db`.
