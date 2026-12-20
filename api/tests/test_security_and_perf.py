from __future__ import annotations

import io
import json
from datetime import timedelta

import pytest
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, RequestFactory
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from config.csv_utils import csv_download_response, sanitize_csv_cell
from config.security import axes_client_ip
from events.models import Event, EventType, EventVisibility, Reglist, SignupMode
from gallery.models import PhotoAlbum
from groups.models import Group, GroupKind, GroupMembership
from members.models import Member, MembershipStatus, VoicePart


def _jpeg_with_gps_bytes() -> bytes:
    """Create a JPEG containing a synthetic EXIF GPS IFD (tag 0x8825) to verify stripping."""
    img = Image.new("RGB", (80, 60), (40, 90, 150))
    exif = Image.Exif()
    exif[0x010F] = "TestCamera"
    exif[0x8825] = {1: "N", 2: (58.0, 24.0, 0.0)}
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    return buf.getvalue()


@pytest.mark.django_db
class TestSecurityHardening:
    def test_login_and_password_reset_enforce_csrf(self):
        Member.objects.create_user(
            email="csrf.user@lkss.test",
            password="devpass123",
            first_name="Test",
            last_name="Csrf",
        )
        csrf_client = Client(enforce_csrf_checks=True)

        login_blocked = csrf_client.post(
            "/api/auth/login",
            data=json.dumps({"email": "csrf.user@lkss.test", "password": "devpass123"}),
            content_type="application/json",
        )
        assert login_blocked.status_code == 403

        reset_blocked = csrf_client.post(
            "/api/auth/password-reset",
            data=json.dumps({"email": "csrf.user@lkss.test"}),
            content_type="application/json",
        )
        assert reset_blocked.status_code == 403

    def test_password_reset_supports_unusable_password_and_rate_limits(self, settings):
        cache.clear()
        unusable = Member.objects.create_user(
            email="migrated.user@lkss.test",
            password=None,
            first_name="Migrerad",
            last_name="Medlem",
        )
        assert not unusable.has_usable_password()

        c = Client()
        for _ in range(5):
            resp = c.post(
                "/api/auth/password-reset",
                data=json.dumps({"email": "migrated.user@lkss.test"}),
                content_type="application/json",
            )
            assert resp.status_code == 200

        # Email was sent even though user had an unusable password (legacyweb onboarding!)
        assert len(mail.outbox) == 5
        assert "migrated.user@lkss.test" in mail.outbox[0].to

        # 6th request from same IP triggers 429 rate limit
        limited = c.post(
            "/api/auth/password-reset",
            data=json.dumps({"email": "migrated.user@lkss.test"}),
            content_type="application/json",
        )
        assert limited.status_code == 429

    def test_axes_hop_counted_ip_and_json_lockout(self, settings):
        settings.TRUSTED_PROXY_COUNT = 1
        rf = RequestFactory()
        # Attacker spoofs left-most IP; right-most hop is trusted proxy's appended real client IP
        req = rf.post(
            "/api/auth/login",
            HTTP_X_FORWARDED_FOR="1.2.3.4, 198.51.100.77",
            REMOTE_ADDR="127.0.0.1",
        )
        assert axes_client_ip(req) == "198.51.100.77"

        Member.objects.create_user(
            email="locked@lkss.test",
            password="devpass123",
            first_name="Låst",
            last_name="Sångare",
        )
        c = Client()
        for _ in range(4):
            r = c.post(
                "/api/auth/login",
                data=json.dumps({"email": "locked@lkss.test", "password": "wrong"}),
                content_type="application/json",
                REMOTE_ADDR="203.0.113.10",
            )
            assert r.status_code == 401
        locked = c.post(
            "/api/auth/login",
            data=json.dumps({"email": "locked@lkss.test", "password": "wrong"}),
            content_type="application/json",
            REMOTE_ADDR="203.0.113.10",
        )
        assert locked.status_code == 429
        assert locked["Content-Type"].startswith("application/json")
        assert "låst" in locked.json()["detail"].lower()

    def test_non_superuser_matrikel_admin_cannot_edit_superuser_or_wipe_fields(self, client):
        matrikel_adm = Member.objects.create_user(
            email="matrikel.adm@lkss.test",
            password="devpass123",
            first_name="Matrikel",
            last_name="Admin",
            voice_part=VoicePart.T1,
        )
        adm_group = Group.objects.create(
            name="Matrikeladministratörer",
            slug="matrikeladministratorer",
            kind=GroupKind.MANUAL,
        )
        GroupMembership.objects.create(group=adm_group, member=matrikel_adm)

        superuser = Member.objects.create_superuser(
            email="root.adm@lkss.test",
            password="devpass123",
            first_name="Super",
            last_name="User",
        )
        regular = Member.objects.create_user(
            email="regular.card@lkss.test",
            password="devpass123",
            first_name="Vanlig",
            last_name="Medlem",
            musicum_card_type="choir_issued",
            musicum_card_number="K-99",
            personal_number="19900101-0000",
        )

        client.force_login(matrikel_adm)
        # Blocked from editing superuser
        res = client.patch(
            f"/api/members/{superuser.pk}",
            data=json.dumps({"first_name": "Hacked", "last_name": "Admin"}),
            content_type="application/json",
        )
        assert res.status_code == 403

        # Can inspect regular member's musicum_card_* (without wiping), but NOT personal_number
        prof = client.get(f"/api/members/{regular.pk}").json()
        assert prof["private"]["musicum_card_number"] == "K-99"
        assert prof["private"]["personal_number"] == ""
        assert prof["private"]["calendar_token"] == ""

    def test_restricted_event_and_album_do_not_leak(self, client):
        board_member = Member.objects.create_user(
            email="board.sec@lkss.test", password="devpass123", first_name="Board", last_name="One"
        )
        outsider = Member.objects.create_user(
            email="outsider.sec@lkss.test",
            password="devpass123",
            first_name="Out",
            last_name="Sider",
        )
        styrelse = Group.objects.create(name="Styrelse", slug="styrelse", kind=GroupKind.MANUAL)
        GroupMembership.objects.create(group=styrelse, member=board_member)

        et = EventType.objects.create(name="Möte", slug="mote")
        now = timezone.now()
        secret_ev = Event.objects.create(
            title="Hemligt styrelsemöte",
            event_type=et,
            start_at=now + timedelta(days=2),
            end_at=now + timedelta(days=2, hours=2),
            visibility=EventVisibility.GROUPS,
            signup_mode=SignupMode.RSVP,
        )
        secret_ev.audience_groups.add(styrelse)
        rl = Reglist.objects.create(event=secret_ev, name="Anmälan")
        from events.models import Registration, RegistrationStatus

        Registration.objects.create(reglist=rl, member=board_member, status=RegistrationStatus.YES)
        album = PhotoAlbum.objects.create(
            title="Hemligt album", event=secret_ev, created_by=board_member
        )

        client.force_login(outsider)
        prof = client.get(f"/api/members/{board_member.pk}").json()
        assert prof["upcoming_events"] == []
        albums = client.get("/api/gallery/albums").json()
        assert all(a["id"] != album.pk for a in albums)
        assert client.get(f"/api/gallery/albums/{album.pk}").status_code == 404

    def test_image_upload_strips_exif_and_reencodes_webp(self, client, settings, tmp_path):
        settings.MEDIA_ROOT = tmp_path
        user = Member.objects.create_user(
            email="exif.user@lkss.test",
            password="devpass123",
            first_name="Exif",
            last_name="Test",
            membership_status=MembershipStatus.ACTIVE,
        )
        client.force_login(user)
        # Upload JPEG with GPS EXIF under deceptive filename
        bad_name = SimpleUploadedFile(
            "payload.html", _jpeg_with_gps_bytes(), content_type="image/jpeg"
        )
        resp = client.post("/api/members/me/photo", {"file": bad_name})
        assert resp.status_code == 200
        url = resp.json()["photo_url"]
        assert url.endswith(".webp")

        user.refresh_from_db()
        with Image.open(user.photo.path) as saved_img:
            assert saved_img.format == "WEBP"
            assert 0x8825 not in saved_img.getexif()

    def test_csv_formula_injection_sanitized_and_reglist_export_endpoint(self, client):
        assert sanitize_csv_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
        assert sanitize_csv_cell("@SUM(1+1)") == "'@SUM(1+1)"
        assert sanitize_csv_cell("+46 70-123 45 67") == "+46 70-123 45 67"
        assert sanitize_csv_cell("070-123 45 67") == "070-123 45 67"

        res = csv_download_response('test"\r\n.csv', ["Col"], [["=1+1"]])
        assert "\r" not in res["Content-Disposition"]
        assert "'=1+1" in res.content.decode("utf-8")

        staff = Member.objects.create_user(
            email="csv.staff@lkss.test", password="devpass123", is_staff=True
        )
        regular = Member.objects.create_user(email="csv.reg@lkss.test", password="devpass123")
        et = EventType.objects.create(name="Rep", slug="rep")
        now = timezone.now()
        ev = Event.objects.create(
            title="Rep",
            event_type=et,
            start_at=now + timedelta(days=1),
            end_at=now + timedelta(days=1, hours=2),
        )
        rl = Reglist.objects.create(event=ev, name="Anmälan: Rep")

        client.force_login(regular)
        assert client.get(reverse("export_reglist_csv", args=[rl.pk])).status_code == 403

        client.force_login(staff)
        ok = client.get(reverse("export_reglist_csv", args=[rl.pk]))
        assert ok.status_code == 200
        assert ok["Content-Type"].startswith("text/csv")


@pytest.mark.django_db
def test_api_endpoints_query_counts_bounded(client, settings, tmp_path):
    """Ensure N+1 fixes keep core API endpoints bounded in SQL queries."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    settings.DEBUG = True
    settings.MEDIA_ROOT = tmp_path
    call_command("seed_dev")

    singer = Member.objects.get(email="sangare@lkss.test")
    client.force_login(singer)

    with CaptureQueriesContext(connection) as q_me:
        assert client.get("/api/auth/me").status_code == 200
    assert len(q_me) <= 15

    with CaptureQueriesContext(connection) as q_home:
        assert client.get("/api/home/").status_code == 200
    assert len(q_home) <= 22

    with CaptureQueriesContext(connection) as q_events:
        assert client.get("/api/events/?tid=kommande").status_code == 200
    assert len(q_events) <= 22

    with CaptureQueriesContext(connection) as q_pos:
        assert client.get("/api/positions/").status_code == 200
    assert len(q_pos) <= 18

    with CaptureQueriesContext(connection) as q_dir:
        assert client.get("/api/members/").status_code == 200
    assert len(q_dir) <= 15
