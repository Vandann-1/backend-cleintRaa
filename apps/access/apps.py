from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _seed_permissions(sender, **kwargs):
    from .services import ensure_permissions_seeded

    ensure_permissions_seeded()


class AccessConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.access"
    verbose_name = "Access"

    def ready(self):
        post_migrate.connect(_seed_permissions, sender=self)
