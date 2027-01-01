import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.services import login_user


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def make_user(db):
    def _make_user(
        *,
        email: str = "user@example.com",
        name: str = "Test User",
        password: str = "StrongPass!123",
        is_verified: bool = True,
    ) -> User:
        return User.objects.create_user(
            email=email,
            name=name,
            password=password,
            is_verified=is_verified,
        )

    return _make_user


@pytest.fixture
def auth_client(make_user):
    def _auth_client(user: User | None = None):
        target = user or make_user()
        tokens = login_user(user=target, device="pytest", ip="127.0.0.1")
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        return client, target, tokens

    return _auth_client
