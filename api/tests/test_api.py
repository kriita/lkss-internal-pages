from __future__ import annotations

import io
import json
from datetime import date, timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone
from PIL import Image

from events.models import (
    Announcement,
    EventType,
    Registration,
    RegistrationStatus,
    SignupMode,
)
from gallery.models import Photo, PhotoAlbum
from groups.models import Group, GroupKind, GroupMembership, Organ, Role, RoleAssignment
from members.models import Member, MembershipStatus, VoicePart


def _png_bytes(
    color: tuple[int, int, int] = (30, 60, 120), size: tuple[int, int] = (40, 40)
) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def api_members(db):
    """Create a set of synthetic choir members across voice parts and permission levels."""
    t1 = Member.objects.create_user(
        email="t1.api@lkss.test",
        password="devpass123",
        first_name="Kalle",
        last_name="Tenor",
        voice_part=VoicePart.T1,
        membership_status=MembershipStatus.ACTIVE,
        personal_number="19950101-1234",
        wont_eat="Inga nötter",
        binder_number=42,
    )
    t2 = Member.objects.create_user(
        email="t2.api@lkss.test",
        password="devpass123",
        first_name="Oskar",
        last_name="Andra",
        voice_part=VoicePart.T2,
        membership_status=MembershipStatus.ACTIVE,
    )
    b1 = Member.objects.create_user(
        email="b1.api@lkss.test",
        password="devpass123",
        first_name="Nils",
        last_name="Bas",
        voice_part=VoicePart.B1,
        membership_status=MembershipStatus.ACTIVE,
    )
    staff = Member.objects.create_user(
        email="staff.api@lkss.test",
        password="devpass123",
        first_name="Erik",
        last_name="Funktionar",
        voice_part=VoicePart.B2,
        membership_status=MembershipStatus.ACTIVE,
        is_staff=True,
    )
    deceased = Member.objects.create_user(
        email="deceased.api@lkss.test",
        password="devpass123",
        first_name="Gunnar",
        last_name="Heders",
        voice_part=VoicePart.B2,
        membership_status=MembershipStatus.HONORARY,
        deceased_date=date(2020, 5, 1),
        is_active=True,
    )
    return {
        "t1": t1,
        "t2": t2,
        "b1": b1,
        "staff": staff,
        "deceased": deceased,
    }


@pytest.mark.django_db
class TestAuthAndCsrf:
    def test_unauthenticated_api_returns_401_json_not_redirect(self, client: Client):
        resp = client.get("/api/home/")
        assert resp.status_code == 401
        assert resp["Content-Type"].startswith("application/json")

    def test_csrf_enforced_on_api_login_and_mutations(self, api_members):
        csrf_client = Client(enforce_csrf_checks=True)
        # Fetch CSRF cookie, then log in
        csrf_resp = csrf_client.get("/api/auth/csrf")
        assert csrf_resp.status_code == 200
        token = csrf_client.cookies["csrftoken"].value

        ok = csrf_client.post(
            "/api/auth/login",
            data=json.dumps({"email": "t1.api@lkss.test", "password": "devpass123"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
        )
        assert ok.status_code == 200
        assert ok.json()["email"] == "t1.api@lkss.test"

        # Authenticated /me succeeds
        me = csrf_client.get("/api/auth/me")
        assert me.status_code == 200
        assert me.json()["voice_part"] == VoicePart.T1

        # Authenticated state-changing request WITHOUT X-CSRFToken must be blocked (403)
        blocked_patch = csrf_client.patch(
            "/api/members/me",
            data=json.dumps({"first_name": "Kalle", "last_name": "Tenor"}),
            content_type="application/json",
        )
        assert blocked_patch.status_code == 403

        # Logout with fresh CSRF token invalidates session
        new_token = csrf_client.cookies["csrftoken"].value
        out = csrf_client.post("/api/auth/logout", HTTP_X_CSRFTOKEN=new_token)
        assert out.status_code == 200
        assert csrf_client.get("/api/auth/me").status_code == 401

    def test_deceased_or_inactive_member_cannot_login(self, client: Client, api_members):
        resp = client.post(
            "/api/auth/login",
            data=json.dumps({"email": "deceased.api@lkss.test", "password": "devpass123"}),
            content_type="application/json",
        )
        assert resp.status_code in (401, 403)

    def test_password_change(self, client: Client, api_members):
        client.force_login(api_members["t1"])
        resp = client.post(
            "/api/auth/password-change",
            data=json.dumps(
                {
                    "old_password": "devpass123",
                    "new_password1": "nytt-starkare-losen-99",
                    "new_password2": "nytt-starkare-losen-99",
                }
            ),
            content_type="application/json",
        )
        assert resp.status_code == 200
        api_members["t1"].refresh_from_db()
        assert api_members["t1"].check_password("nytt-starkare-losen-99")

    def test_demo_config_endpoint_respects_demo_mode(self, client: Client, settings):
        settings.DEMO_MODE = False
        disabled = client.get("/api/auth/demo")
        assert disabled.status_code == 200
        assert disabled.json() == {
            "enabled": False,
            "banner_text": "",
            "password_hint": "",
            "accounts": [],
        }

        settings.DEMO_MODE = True
        settings.DEMO_BANNER_TEXT = "VPS Demo"
        settings.DEMO_LOGIN_PASSWORD = "secret-demo-pw"
        enabled = client.get("/api/auth/demo")
        assert enabled.status_code == 200
        data = enabled.json()
        assert data["enabled"] is True
        assert data["banner_text"] == "VPS Demo"
        assert data["password_hint"] == "secret-demo-pw"
        assert [a["email"] for a in data["accounts"]] == [
            "webbmaster@lkss.test",
            "sangare@lkss.test",
            "gamling@lkss.test",
        ]


@pytest.mark.django_db
class TestMembersAndGdpr:
    def test_private_fields_stripped_for_other_non_staff_members(self, client: Client, api_members):
        t1 = api_members["t1"]
        t2 = api_members["t2"]
        staff = api_members["staff"]

        # T2 viewing T1 -> private is None
        client.force_login(t2)
        resp = client.get(f"/api/members/{t1.pk}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["private"] is None
        assert data["full_name"] == "Kalle Tenor"

        # T1 viewing self -> private is populated, and public/semi-public fields are present
        client.force_login(t1)
        own = client.get(f"/api/members/{t1.pk}").json()
        assert own["private"]["personal_number"] == "19950101-1234"
        assert own["wont_eat"] == "Inga nötter"
        assert own["binder_number"] == "42"

        # Staff viewing T1 -> private is populated
        client.force_login(staff)
        staff_view = client.get(f"/api/members/{t1.pk}").json()
        assert staff_view["private"]["personal_number"] == "19950101-1234"

    def test_self_update_and_portrait_upload(self, client: Client, api_members, settings, tmp_path):
        settings.MEDIA_ROOT = tmp_path
        t1 = api_members["t1"]
        client.force_login(t1)

        patch_resp = client.patch(
            "/api/members/me",
            data=json.dumps(
                {
                    "first_name": "Kalle",
                    "last_name": "Tenor",
                    "nickname": "Kallen",
                    "wont_eat": "Skaldjur",
                    "personal_number": "19950101-1234",
                }
            ),
            content_type="application/json",
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["nickname"] == "Kallen"
        assert patch_resp.json()["wont_eat"] == "Skaldjur"

        # Valid portrait upload
        img = SimpleUploadedFile("portrait.png", _png_bytes(), content_type="image/png")
        upload_resp = client.post("/api/members/me/photo", {"file": img})
        assert upload_resp.status_code == 200
        assert upload_resp.json()["photo_url"]

        # Corrupt image upload -> 400
        bad = SimpleUploadedFile("bad.png", b"not-an-image", content_type="image/png")
        bad_resp = client.post("/api/members/me/photo", {"file": bad})
        assert bad_resp.status_code == 400

    def test_admin_member_crud_permissions(self, client: Client, api_members):
        t1 = api_members["t1"]
        staff = api_members["staff"]

        client.force_login(t1)
        forbidden = client.post(
            "/api/members/",
            data=json.dumps({"first_name": "Ny", "last_name": "Medlem"}),
            content_type="application/json",
        )
        assert forbidden.status_code == 403

        client.force_login(staff)
        created = client.post(
            "/api/members/",
            data=json.dumps(
                {
                    "first_name": "Ny",
                    "last_name": "Medlem",
                    "email": "ny.medlem@lkss.test",
                    "voice_part": VoicePart.T2,
                    "membership_status": MembershipStatus.ON_LEAVE,
                }
            ),
            content_type="application/json",
        )
        assert created.status_code == 200
        assert created.json()["full_name"] == "Ny Medlem"


@pytest.mark.django_db
class TestEventsSlotsAndSubstitutes:
    def test_event_creation_snapshotting_rsvp_and_substitutes(self, client: Client, api_members):
        t1 = api_members["t1"]
        t2 = api_members["t2"]
        staff = api_members["staff"]

        et = EventType.objects.create(slug="sjungning", name="Sjungning", color="#b45309")
        aktiva = Group.objects.create(
            slug="aktiva-test",
            name="Aktiva test",
            kind=GroupKind.MANUAL,
        )
        GroupMembership.objects.create(group=aktiva, member=t1)

        client.force_login(staff)
        start = timezone.now() + timedelta(days=5)
        end = start + timedelta(hours=2)
        ev_resp = client.post(
            "/api/events/",
            data=json.dumps(
                {
                    "title": "Brödsjungning",
                    "event_type_id": et.pk,
                    "start_at": start.isoformat(),
                    "end_at": end.isoformat(),
                    "signup_mode": SignupMode.RSVP,
                    "signup_target_group_ids": [aktiva.pk],
                }
            ),
            content_type="application/json",
        )
        assert ev_resp.status_code == 200
        ev_data = ev_resp.json()
        reglist_id = ev_data["reglists"][0]["id"]

        # Only t1 was snapshotted into Registration (expected=True, status=PENDING)
        assert Registration.objects.filter(
            reglist_id=reglist_id, member=t1, expected=True, status=RegistrationStatus.PENDING
        ).exists()
        assert not Registration.objects.filter(reglist_id=reglist_id, member=t2).exists()

        # Adding t2 to aktiva later does NOT retroactively create a pending Registration
        GroupMembership.objects.create(group=aktiva, member=t2)
        assert not Registration.objects.filter(reglist_id=reglist_id, member=t2).exists()

        # t1 responds NO -> t2 (different voice part) gets 403, another T1 member can substitute
        client.force_login(t1)
        rsvp_no = client.post(
            f"/api/events/reglists/{reglist_id}/rsvp",
            data=json.dumps({"status": RegistrationStatus.NO, "comment": "Bortrest"}),
            content_type="application/json",
        )
        assert rsvp_no.status_code == 200
        assert rsvp_no.json()["my_registration"]["status"] == RegistrationStatus.NO

        client.force_login(t2)
        assert (
            client.post(f"/api/events/reglists/{reglist_id}/substitute/{t1.pk}").status_code == 403
        )

        t1_sub = Member.objects.create_user(
            email="t1.sub@lkss.test",
            password="devpass123",
            first_name="Viktor",
            last_name="Tenor",
            voice_part=VoicePart.T1,
            membership_status=MembershipStatus.ACTIVE,
        )
        client.force_login(t1_sub)
        sub_resp = client.post(f"/api/events/reglists/{reglist_id}/substitute/{t1.pk}")
        assert sub_resp.status_code == 200
        yes_rows = sub_resp.json()["yes_regs"]
        assert len(yes_rows) == 1
        assert yes_rows[0]["member"]["id"] == t1_sub.pk
        assert yes_rows[0]["replacing_member"]["id"] == t1.pk

    def test_slot_claiming_strict_voice_part_and_substitute(self, client: Client, api_members):
        t1 = api_members["t1"]
        t2 = api_members["t2"]
        b1 = api_members["b1"]
        staff = api_members["staff"]

        et = EventType.objects.create(slug="sjungning", name="Sjungning", color="#b45309")
        start = timezone.now() + timedelta(days=3)
        end = start + timedelta(hours=1)

        client.force_login(staff)
        ev_resp = client.post(
            "/api/events/",
            data=json.dumps(
                {
                    "title": "Kvällssjungning",
                    "event_type_id": et.pk,
                    "start_at": start.isoformat(),
                    "end_at": end.isoformat(),
                    "signup_mode": SignupMode.SLOTS,
                    "slots_t1": 1,
                    "slots_t2": 1,
                    "slots_b1": 0,
                    "slots_b2": 0,
                    "slots_dir": 0,
                }
            ),
            content_type="application/json",
        )
        assert ev_resp.status_code == 200
        slots = ev_resp.json()["slots"]
        t1_slot = next(s for s in slots if s["voice_part"] == VoicePart.T1)
        t2_slot = next(s for s in slots if s["voice_part"] == VoicePart.T2)

        # B1 cannot claim T1 slot
        client.force_login(b1)
        wrong_voice = client.post(f"/api/events/slots/{t1_slot['id']}/claim")
        assert wrong_voice.status_code == 403

        # T1 claims T1 slot
        client.force_login(t1)
        claim_ok = client.post(f"/api/events/slots/{t1_slot['id']}/claim")
        assert claim_ok.status_code == 200
        assert next(s for s in claim_ok.json() if s["id"] == t1_slot["id"])["member"]["id"] == t1.pk

        # T1 unclaims -> clears member
        unclaim_ok = client.post(f"/api/events/slots/{t1_slot['id']}/unclaim")
        assert unclaim_ok.status_code == 200
        slot_after = next(s for s in unclaim_ok.json() if s["id"] == t1_slot["id"])
        assert slot_after["member"] is None

        # T2 claims T2 slot cleanly
        client.force_login(t2)
        t2_claim = client.post(f"/api/events/slots/{t2_slot['id']}/claim")
        assert t2_claim.status_code == 200

    def test_external_signup_link_validation_serialization_and_ical(
        self, client: Client, api_members
    ):
        staff = api_members["staff"]
        t1 = api_members["t1"]
        et = EventType.objects.create(slug="fest", name="Fest", color="#be123c")
        start = timezone.now() + timedelta(days=4)
        end = start + timedelta(hours=5)
        forms_url = "https://docs.google.com/forms/d/e/test-gemensam-fest/viewform"

        client.force_login(staff)

        # Missing or unsafe external URL is rejected
        for bad_url in ["", "javascript:alert(1)"]:
            bad_resp = client.post(
                "/api/events/",
                data=json.dumps(
                    {
                        "title": "Gemensam fest",
                        "event_type_id": et.pk,
                        "start_at": start.isoformat(),
                        "end_at": end.isoformat(),
                        "signup_mode": SignupMode.EXTERNAL,
                        "external_signup_url": bad_url,
                    }
                ),
                content_type="application/json",
            )
            assert bad_resp.status_code == 400

        # Valid Google Forms URL succeeds and appears across detail, list, home, and .ics
        ok_resp = client.post(
            "/api/events/",
            data=json.dumps(
                {
                    "title": "Gemensam vårfest",
                    "event_type_id": et.pk,
                    "start_at": start.isoformat(),
                    "end_at": end.isoformat(),
                    "location": "Nationernas Hus",
                    "description": "Fest med annan förening",
                    "signup_mode": SignupMode.EXTERNAL,
                    "external_signup_url": forms_url,
                }
            ),
            content_type="application/json",
        )
        assert ok_resp.status_code == 200
        created = ok_resp.json()
        assert created["signup_mode"] == SignupMode.EXTERNAL
        assert created["external_signup_url"] == forms_url

        client.force_login(t1)
        assert client.get(f"/api/events/{created['id']}").json()["external_signup_url"] == forms_url
        list_rows = client.get("/api/events/?tid=kommande").json()["events"]
        assert any(
            r["id"] == created["id"] and r["external_signup_url"] == forms_url for r in list_rows
        )
        home_rows = client.get("/api/home/").json()["upcoming_events"]
        assert any(
            r["id"] == created["id"] and r["external_signup_url"] == forms_url for r in home_rows
        )
        ics = client.get(f"/kalender/prenumerera/{t1.calendar_token}/lkss.ics").content.decode(
            "utf-8"
        )
        assert forms_url in ics.replace("\r\n ", "")

        # Switching signup_mode back to none clears external_signup_url
        client.force_login(staff)
        patch_resp = client.patch(
            f"/api/events/{created['id']}",
            data=json.dumps(
                {
                    "title": "Gemensam vårfest",
                    "event_type_id": et.pk,
                    "start_at": start.isoformat(),
                    "end_at": end.isoformat(),
                    "signup_mode": SignupMode.NONE,
                    "external_signup_url": forms_url,
                }
            ),
            content_type="application/json",
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["external_signup_url"] == ""


@pytest.mark.django_db
class TestPositionsAnnouncementsAndGallery:
    def test_positions_assign_and_end(self, client: Client, api_members):
        t1 = api_members["t1"]
        staff = api_members["staff"]
        role = Role.objects.create(
            slug="ordforande",
            name="Ordförande",
            short_code="O",
            primary_organ=Organ.STYRELSE,
            expected_seats=1,
        )

        client.force_login(t1)
        assert (
            client.post(
                f"/api/positions/{role.pk}/assign",
                data=json.dumps({"member_id": t1.pk}),
                content_type="application/json",
            ).status_code
            == 403
        )

        client.force_login(staff)
        assign = client.post(
            f"/api/positions/{role.pk}/assign",
            data=json.dumps({"member_id": t1.pk}),
            content_type="application/json",
        )
        assert assign.status_code == 200

        overview = client.get("/api/positions/").json()
        assert overview["filled_role_count"] >= 1
        ra = RoleAssignment.objects.get(role=role, member=t1)

        end_resp = client.post(f"/api/positions/assignments/{ra.pk}/end")
        assert end_resp.status_code == 200
        assert not RoleAssignment.objects.filter(pk=ra.pk).exists()

    def test_announcements_crud(self, client: Client, api_members):
        t1 = api_members["t1"]
        staff = api_members["staff"]

        client.force_login(t1)
        assert (
            client.post(
                "/api/announcements/",
                data=json.dumps({"title": "Hej", "body": "Text", "is_pinned": False}),
                content_type="application/json",
            ).status_code
            == 403
        )

        client.force_login(staff)
        created = client.post(
            "/api/announcements/",
            data=json.dumps({"title": "Repetition", "body": "Klockan 18:30", "is_pinned": True}),
            content_type="application/json",
        )
        assert created.status_code == 200
        ann_id = created.json()["id"]

        patched = client.patch(
            f"/api/announcements/{ann_id}",
            data=json.dumps({"title": "Repetition ändrad", "body": "19:00", "is_pinned": False}),
            content_type="application/json",
        )
        assert patched.status_code == 200
        assert patched.json()["title"] == "Repetition ändrad"
        assert Announcement.objects.filter(pk=ann_id).exists()

        deleted = client.delete(f"/api/announcements/{ann_id}")
        assert deleted.status_code == 200
        assert not Announcement.objects.filter(pk=ann_id).exists()

    def test_gallery_album_multi_upload_cover_and_delete(
        self, client: Client, api_members, settings, tmp_path
    ):
        settings.MEDIA_ROOT = tmp_path
        t1 = api_members["t1"]
        t2 = api_members["t2"]
        staff = api_members["staff"]

        # Non-staff cannot create album
        client.force_login(t1)
        assert (
            client.post(
                "/api/gallery/albums",
                data=json.dumps({"title": "Vårkonsert"}),
                content_type="application/json",
            ).status_code
            == 403
        )

        # Staff creates album
        client.force_login(staff)
        album_resp = client.post(
            "/api/gallery/albums",
            data=json.dumps({"title": "Vårkonsert 2027", "description": "Bilder från konserten"}),
            content_type="application/json",
        )
        assert album_resp.status_code == 200
        album_id = album_resp.json()["id"]

        # Regular member (t1) can upload multiple photos to album
        client.force_login(t1)
        f1 = SimpleUploadedFile("one.png", _png_bytes((200, 30, 30)), content_type="image/png")
        f2 = SimpleUploadedFile("two.png", _png_bytes((30, 200, 30)), content_type="image/png")
        up_resp = client.post(
            f"/api/gallery/albums/{album_id}/photos",
            {"files": [f1, f2], "caption": "Konsertbild"},
        )
        assert up_resp.status_code == 200
        photos = up_resp.json()["photos"]
        assert len(photos) == 2
        p1_id, p2_id = photos[0]["id"], photos[1]["id"]

        # First photo becomes cover automatically
        assert up_resp.json()["cover_photo_id"] == p1_id

        # t2 cannot delete t1's photo
        client.force_login(t2)
        assert client.delete(f"/api/gallery/photos/{p2_id}").status_code == 403

        # staff can change cover to p2
        client.force_login(staff)
        cov_resp = client.post(f"/api/gallery/albums/{album_id}/cover/{p2_id}")
        assert cov_resp.status_code == 200
        assert cov_resp.json()["cover_photo_id"] == p2_id

        # t1 can delete their own photo (p2)
        client.force_login(t1)
        assert client.delete(f"/api/gallery/photos/{p2_id}").status_code == 200
        assert not Photo.objects.filter(pk=p2_id).exists()
        assert PhotoAlbum.objects.filter(pk=album_id).exists()
