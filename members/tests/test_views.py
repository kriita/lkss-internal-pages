from __future__ import annotations

import pytest
from django.core import mail
from django.urls import reverse

from members.tests.factories import MemberFactory


@pytest.mark.django_db
def test_spa_catch_all_and_healthz(client):
    assert client.get(reverse("healthz")).status_code == 200
    for path in ("/", "/kalender", "/poster", "/matrikel", "/fotogalleri"):
        res = client.get(path)
        assert res.status_code == 200


@pytest.mark.django_db
def test_allauth_password_reset_sends_email(client):
    member = MemberFactory(email="reset.test@lkss.test", is_active=True)
    res = client.post(reverse("account_reset_password"), {"email": member.email})
    assert res.status_code == 302
    assert len(mail.outbox) == 1
    assert member.email in mail.outbox[0].to


@pytest.mark.django_db
def test_csv_exports_require_permission(client):
    regular = MemberFactory(is_staff=False)
    staff = MemberFactory(is_staff=True)

    client.force_login(regular)
    assert client.get(reverse("export_members_csv")).status_code == 403
    assert client.get(reverse("export_google_groups_csv")).status_code == 403

    client.force_login(staff)
    assert client.get(reverse("export_members_csv")).status_code == 200
    assert client.get(reverse("export_google_groups_csv")).status_code == 200
