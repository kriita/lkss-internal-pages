import pytest


@pytest.fixture(autouse=True)
def _use_simple_staticfiles(settings):
    """Avoid requiring collectstatic manifest or HTTPS redirects during pytest runs."""
    settings.SECURE_SSL_REDIRECT = False
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
