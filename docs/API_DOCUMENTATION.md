# ClientEra API Documentation

Base URL (Local `runserver` without Docker):
- **Identity Service**: `http://127.0.0.1:8001/api/v1/` (Swagger UI: `http://127.0.0.1:8001/api/v1/docs/`)
- **Workspace Service**: `http://127.0.0.1:8002/api/v1/` (Swagger UI: `http://127.0.0.1:8002/api/v1/docs/`)
- **Authorization Service**: `http://127.0.0.1:8003/api/v1/` (Swagger UI: `http://127.0.0.1:8003/api/v1/docs/`)

*(When running behind Traefik in Docker Compose, all routes share `http://localhost/api/v1/`.)*

---

## Standard Error Format

All errors follow this JSON structure:
```json
{
  "success": false,
  "error": {
    "code": "validation_error",
    "message": "Validation failed.",
    "details": {}
  }
}
```

---

## 1. Register (`POST /api/v1/auth/register/`)

**Auth:** Public  
**Request:**
```json
{
  "email": "founder@acme.io",
  "full_name": "Vandan Patel",
  "password": "V!ctor#9821!Sky",
  "phone": "+91-9876543210",
  "job_title": "Founder",
  "timezone": "Asia/Kolkata"
}
```
*(Only `email`, `full_name`, and `password` are required. Password must be at least 10 characters and not similar to your email or name.)*

**Response (`201 Created`):**
```json
{
  "user": {
    "id": "uuid",
    "email": "founder@acme.io",
    "full_name": "Vandan Patel",
    "phone": "+91-9876543210",
    "job_title": "Founder",
    "timezone": "Asia/Kolkata",
    "is_email_verified": false,
    "is_active": true,
    "created_at": "2026-12-27T05:00:00Z"
  },
  "tokens": {
    "access": "<jwt-access-token>",
    "refresh": "<jwt-refresh-token>"
  }
}
```

---

## 2. Login (`POST /api/v1/auth/login/`)

**Auth:** Public  
**Request:**
```json
{
  "email": "founder@acme.io",
  "password": "V!ctor#9821!Sky"
}
```
**Response (`200 OK`):** Same `{ "user": {...}, "tokens": { "access": "...", "refresh": "..." } }` structure. Invalid credentials return `401 Unauthorized`.

---

## 3. Refresh Token (`POST /api/v1/auth/token/refresh/`)

**Auth:** Public  
**Request:**
```json
{
  "refresh": "<jwt-refresh-token>"
}
```
**Response (`200 OK`):** Returns a new `access` token and rotated `refresh` token (old `refresh` token is blacklisted automatically).

---

## 4. Logout (`POST /api/v1/auth/logout/`)

**Auth:** `Authorization: Bearer <access>`  
**Request:**
```json
{
  "refresh": "<jwt-refresh-token>"
}
```
**Response (`200 OK`):** `{ "detail": "Successfully logged out." }`

---

## 5. Email Verification & Password Management

| Endpoint | Method | Auth | Request Body |
| :--- | :--- | :--- | :--- |
| `/api/v1/auth/verify-email/` | `POST` | Public | `{ "token": "..." }` |
| `/api/v1/auth/resend-verification/` | `POST` | Public | `{ "email": "..." }` |
| `/api/v1/auth/forgot-password/` | `POST` | Public | `{ "email": "..." }` |
| `/api/v1/auth/reset-password/` | `POST` | Public | `{ "token": "...", "new_password": "..." }` |
| `/api/v1/auth/change-password/` | `POST` | Bearer | `{ "current_password": "...", "new_password": "..." }` |

---

## 6. User Profile (`GET / PATCH /api/v1/users/me/`) & Deactivate (`POST /api/v1/users/me/deactivate/`)

- `GET /api/v1/users/me/` (Bearer) → returns current user object.
- `PATCH /api/v1/users/me/` (Bearer) → updates `full_name`, `phone`, `job_title`, or `timezone`.
- `POST /api/v1/users/me/deactivate/` (Bearer) → `{ "password": "..." }` deactivates account and revokes all refresh tokens.

---

## React (`fetch`) Quick Example

```javascript
const API = "http://127.0.0.1:8001/api/v1";

export async function loginUser(email, password) {
  const res = await fetch(`${API}/auth/login/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error?.message || "Login failed");

  localStorage.setItem("accessToken", data.tokens.access);
  localStorage.setItem("refreshToken", data.tokens.refresh);
  return data.user;
}
```
