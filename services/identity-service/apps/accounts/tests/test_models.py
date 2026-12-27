import uuid

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError

from apps.accounts.models import AccountToken
from apps.accounts.services import create_account_token
from common.utils import hash_token

User = get_user_model()


@pytest.mark.django_db
def test_create_user_normalizes_email_and_uses_uuid():
    user = User.objects.create_user(
        email="  Founder@ClientEra.IO ",
        password="StrongPassword!123",
        full_name="Test Founder",
    )

    assert isinstance(user.id, uuid.UUID)
    assert user.email == "founder@clientera.io"
    assert user.check_password("StrongPassword!123")
    assert user.is_email_verified is False
    assert user.is_active is True
    assert user.is_platform_admin is False


@pytest.mark.django_db
def test_user_email_is_case_insensitively_unique():
    User.objects.create_user(
        email="Alice@Example.com",
        password="StrongPassword!123",
        full_name="Alice One",
    )

    with pytest.raises(IntegrityError):
        User.objects.create(
            email="alice@example.com",
            full_name="Alice Two",
            password="hash",
        )


@pytest.mark.django_db
def test_account_token_stores_sha256_hash_only():
    user = User.objects.create_user(
        email="token@example.com",
        password="StrongPassword!123",
        full_name="Token User",
    )

    raw_token = create_account_token(user=user, purpose=AccountToken.Purpose.EMAIL_VERIFY)
    stored = AccountToken.objects.get(user=user)

    assert stored.token_hash != raw_token
    assert stored.token_hash == hash_token(raw_token)
    assert stored.is_used is False
    assert stored.is_expired is False
