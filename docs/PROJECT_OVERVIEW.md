# ClientEra — Project Overview

**ClientEra** is a subscription-based, multi-tenant business management SaaS platform built using **Django 5.2 LTS**, **Django REST Framework**, **PostgreSQL**, **Celery**, **RabbitMQ**, **Redis**, and **Traefik API Gateway**.

## Core Platform Capabilities

A registered user can create multiple independent workspaces (e.g., *Company A* and *Freelance Business*) and join other workspaces as a team member. Every workspace isolates its own business records:

- **Phase 1 Core Services**:
  - **Identity Service** (`identity_db`): Registration, login/logout, JWT authentication, refresh token rotation/revocation, Argon2 password hashing, email verification, password reset, user profiles, account status.
  - **Workspace Service** (`workspace_db`): Workspace creation/editing, ownership, memberships, invitations, member management, workspace switching.
  - **Authorization Service** (`authorization_db`): Roles, permissions, role-permission mappings, membership authorization, resource access rules.
- **Future Services**:
  - CRM Service, Project Service, Task Service, Billing Service, Notification Service, Integration Service.
