# Django API Development Guide (Which File Is What & How to Build an API)

This guide explains **what every file does** inside a ClientEra Django microservice and shows **step-by-step how to create a new REST API** using **Django 5.2 LTS + Django REST Framework**.

---

## 1. Which File Is What (Inside Every Service)

Look inside `services/identity-service/` (or `workspace-service/` / `authorization-service/`):

```text
services/identity-service/
├── manage.py                 # Run commands: runserver, migrate, makemigrations, createsuperuser
├── db.sqlite3                # Local dev database when running without Docker
├── config/
│   ├── settings/
│   │   ├── base.py           # Shared Django, DRF, SimpleJWT, and Installed Apps settings
│   │   ├── development.py    # Local dev (SQLite fallback when DATABASE_URL is unset, CORS)
│   │   ├── testing.py        # Fast settings used by pytest
│   │   ├── staging.py        # Staging server hardening
│   │   └── production.py     # Production hardening (DEBUG=False, HTTPS, HSTS)
│   └── urls.py               # Main URL router (/api/v1/... and Swagger /api/v1/docs/)
├── common/
│   ├── models.py             # TimeStampedUUIDModel (gives every table a UUID id + timestamps)
│   ├── middleware.py         # Adds X-Request-ID header to every request/response
│   ├── exceptions.py         # Standard JSON error format (hides raw stack traces)
│   ├── pagination.py         # Standard page size & pagination envelope
│   ├── utils.py              # Token hashing (SHA-256) and email normalization
│   └── views.py              # GET /api/v1/health/ endpoint
└── apps/
    └── accounts/             # Example business domain app:
        ├── apps.py           # Registers the Django app name ("apps.accounts")
        ├── models.py         # Database tables (User, AccountToken)
        ├── serializers.py    # Input validation & JSON output fields
        ├── selectors.py      # Database read queries (SELECT / filter)
        ├── services.py       # Business logic & database writes (@transaction.atomic)
        ├── views.py          # DRF APIViews (receives HTTP request, returns Response)
        ├── urls.py           # App URL endpoints mapped to views
        ├── admin.py          # Registers models in Django Admin (/admin/)
        ├── migrations/       # Auto-generated DB schema history
        └── tests/            # Automated pytest-django tests
```

---

## 2. How an API Request Flows

```text
React / Swagger sends JSON
   ↓
1. config/urls.py → apps/<app>/urls.py    (matches URL path)
   ↓
2. views.py                               (checks auth/permissions, runs Serializer)
   ↓
3. serializers.py                         (validates incoming JSON fields)
   ↓
4. services.py / selectors.py             (runs business rules / reads or writes DB)
   ↓
5. models.py                              (saves/queries PostgreSQL or SQLite via Django ORM)
   ↓
6. views.py returns Response(...)         (DRF formats JSON + updates Swagger automatically)
```

**Golden Rule:** Keep `views.py` and `serializers.py` thin. Put database writes/transactions in `services.py` and read queries in `selectors.py`.

---

## 3. Step-by-Step Example: Create a New API (`Notes`)

Suppose you want to add `GET /api/v1/notes/` and `POST /api/v1/notes/` inside a service.

### Step 1: Create the App Folder & `apps.py`

Create `apps/notes/` and `apps/notes/apps.py`:
```python
from django.apps import AppConfig


class NotesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.notes"
    verbose_name = "Notes"
```

Register `"apps.notes"` in `config/settings/base.py` under `LOCAL_APPS`:
```python
LOCAL_APPS: list[str] = [
    "apps.accounts",
    "apps.notes",
]
```

---

### Step 2: Define the Model (`apps/notes/models.py`)

Inherit from `TimeStampedUUIDModel` (`common/models.py`) so you automatically get `id` (UUID), `created_at`, and `updated_at`:

```python
from django.db import models
from common.models import TimeStampedUUIDModel


class Note(TimeStampedUUIDModel):
    workspace_id = models.UUIDField(db_index=True)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)

    class Meta:
        db_table = "notes_note"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title
```

Create and apply migrations in PowerShell:
```powershell
.\.venv\Scripts\python.exe services\<service-name>\manage.py makemigrations notes
.\.venv\Scripts\python.exe services\<service-name>\manage.py migrate
```

---

### Step 3: Create Serializers (`apps/notes/serializers.py`)

```python
from rest_framework import serializers
from .models import Note


class NoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Note
        fields = ("id", "workspace_id", "title", "body", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")


class NoteCreateSerializer(serializers.Serializer):
    workspace_id = serializers.UUIDField()
    title = serializers.CharField(max_length=200)
    body = serializers.CharField(required=False, allow_blank=True, default="")
```

---

### Step 4: Add Read Queries (`apps/notes/selectors.py`) and Writes (`apps/notes/services.py`)

`apps/notes/selectors.py`:
```python
from uuid import UUID
from .models import Note


def list_workspace_notes(*, workspace_id: UUID):
    return Note.objects.filter(workspace_id=workspace_id)
```

`apps/notes/services.py`:
```python
from uuid import UUID
from django.db import transaction
from .models import Note


@transaction.atomic
def create_note(*, workspace_id: UUID, title: str, body: str = "") -> Note:
    return Note.objects.create(
        workspace_id=workspace_id,
        title=title.strip(),
        body=body.strip(),
    )
```

---

### Step 5: Create the Views (`apps/notes/views.py`)

```python
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .selectors import list_workspace_notes
from .serializers import NoteCreateSerializer, NoteSerializer
from .services import create_note


class NoteListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="List notes", responses={200: NoteSerializer(many=True)}, tags=["Notes"])
    def get(self, request):
        workspace_id = request.query_params.get("workspace_id")
        notes = list_workspace_notes(workspace_id=workspace_id)
        return Response(NoteSerializer(notes, many=True).data, status=status.HTTP_200_OK)

    @extend_schema(
        summary="Create note",
        request=NoteCreateSerializer,
        responses={201: NoteSerializer},
        tags=["Notes"],
    )
    def post(self, request):
        serializer = NoteCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        note = create_note(**serializer.validated_data)
        return Response(NoteSerializer(note).data, status=status.HTTP_201_CREATED)
```

---

### Step 6: Wire URLs (`apps/notes/urls.py` & `config/urls.py`)

`apps/notes/urls.py`:
```python
from django.urls import path
from .views import NoteListCreateView

urlpatterns = [
    path("", NoteListCreateView.as_view(), name="note-list-create"),
]
```

Mount it inside `api_v1_patterns` in `config/urls.py`:
```python
path("notes/", include("apps.notes.urls")),
```

---

### Step 7: Write a Test (`apps/notes/tests/test_notes.py`)

```python
import uuid
import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

User = get_user_model()


@pytest.mark.django_db
def test_create_and_list_notes():
    user = User.objects.create_user(
        email="tester@acme.io",
        password="V!ctor#9821!Sky",
        full_name="Tester",
    )
    client = APIClient()
    client.force_authenticate(user=user)

    ws_id = str(uuid.uuid4())
    resp = client.post(
        reverse("note-list-create"),
        {"workspace_id": ws_id, "title": "First Note", "body": "Hello"},
        format="json",
    )
    assert resp.status_code == 201
    assert resp.json()["title"] == "First Note"
```

Run checks and tests:
```powershell
.\.venv\Scripts\ruff.exe check .
powershell -ExecutionPolicy Bypass -File .\scripts\test-all.ps1
```
