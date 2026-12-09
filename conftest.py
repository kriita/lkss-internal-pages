import pytest


@pytest.fixture(autouse=True)
def _use_simple_staticfiles(settings):
    """Avoid requiring collectstatic manifest during pytest runs."""
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
