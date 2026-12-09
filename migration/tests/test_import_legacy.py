import gzip
from datetime import date

import pytest
from django.core.management import CommandError, call_command

from events.models import Event, EventVisibility, Registration, RegistrationStatus, Reglist
from groups.models import Group, GroupKind, Role
from groups.services import resolve_group_members
from members.models import ContactMethod, Member, MembershipStatus, VoicePart

SYNTHETIC_LEGACY_DUMP = """\
-- Synthetic legacyweb MySQL dump (zero real PII)
INSERT INTO `user` VALUES
(1,'freli','abcd$1234567890abcdef1234567890abcdef12345678','tok-freja-123456',
'Freja','Lindström','Frey','','Storgatan 1','','','582 22 Linköping','Sverige',
'013-111111','','070-111 22 33','','','2022h','2022-09-01','0000-00-00','T2',
101,'19990101-1234','freja@lkss.test','','email','https://example.test','','LiU',
'0000-00-00','Gillar körsång','Gluten','Python'),
(2,'jonte','efgh$aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','tok-jonte-123456',
'Johan','Ek','','','Lillgatan 2','','','582 23 Linköping','','','','070-222 33 44',
'','','2021h','2021-09-01','0000-00-00','B1',88,'','jonte@lkss.test','','email',
'','','','0000-00-00','','',''),
(3,'alumn','','tok-alumn-123456','Henrik','Alumn','','','','','','','','','','','',
'','2014h','2014-09-01','2019-06-01','T1',42,'','henrik@lkss.test','','email',
'','','','0000-00-00','','',''),
(4,'dead1','','','Gösta','Heders','','','','','','','','','','','','','1975h',
'1975-09-01','0000-00-00','B2',5,'','','','none','','','','2021-05-14','','',''),
(5,'dupmail','ijkl$bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb','','Klon','Test','','',
'','','','','','','','','','','2023h','2023-09-01','0000-00-00','T1',105,'',
'freja@lkss.test','','email','','','','0000-00-00','','','');

INSERT INTO `groups` VALUES
(10,'Kören','koren@lkss.test','group','Aktiva sångare','yes'),
(11,'Stämma T1',NULL,'role','','no'),
(12,'Tjänstlediga',NULL,'group','','no'),
(13,'Gamlingar','gamlingar@lkss.test','group','','no'),
(14,'Hedersmedlemmar',NULL,'group','','no'),
(15,'Fracktuellt-vägrare',NULL,'group','','no'),
(16,'Saknar avtalskör',NULL,'group','','yes'),
(17,'Stämledare T2',NULL,'role','','no'),
(18,'Stämledare','stamledare@lkss.test','group','','yes'),
(19,'Musikutskott','mu@lkss.test','group','','yes'),
(20,'Wales 2019',NULL,'group','','no'),
(21,'Avtalskör 1','avtal1@lkss.test','group','','no'),
(22,'Styrelse','styrelse@lkss.test','group','','yes');

INSERT INTO `group_member` VALUES
(12,2),
(13,3),
(14,4),
(15,3),
(17,1),
(20,1),
(20,3),
(21,1);

INSERT INTO `derived_group_definition` VALUES
(10,1,'add',11),
(10,2,'subtract',12),
(18,1,'add',17),
(19,1,'add',18),
(19,2,'subtract',15);

INSERT INTO `event_type` VALUES
(1,'Rep'),
(2,'Konsert');

INSERT INTO `event` VALUES
(100,'Tisdagsrep','Övning i Musicum\\nTa med noter','2027-03-09 18:30:00',
'2027-03-09 21:00:00','Musicum',1,1,1,'logged_in',0,0,2),
(101,'Styrelsemöte','Internt möte','2027-03-12 18:00:00',
'2027-03-12 17:00:00','Rum A',0,1,1,'groups',0,0,0);

INSERT INTO `additional_info` VALUES
(1,'Klädsel','Valfri klädsel',1,100);

INSERT INTO `can_view` VALUES
(101,22);

INSERT INTO `reglist` VALUES
(200,'Anmälan: Tisdagsrep','2027-03-08',100,'Svara i tid','Kommentar',22,'2027-03-01');

INSERT INTO `reglist_participant` VALUES
(10,200,'yes');

INSERT INTO `reglist_registration` VALUES
(200,1,'yes','Kommer i tid','2027-03-02 12:00:00'),
(200,3,'unknown','Eventuellt','2027-03-02 13:00:00');
"""


@pytest.mark.django_db
def test_import_legacy_mysql_dry_run_and_full_idempotent(tmp_path):
    sql_path = tmp_path / "legacy.sql"
    sql_path.write_text(SYNTHETIC_LEGACY_DUMP, encoding="utf-8")

    # Missing file -> CommandError
    with pytest.raises(CommandError):
        call_command("import_legacy_mysql", str(tmp_path / "missing.sql"))

    # --dry-run rolls back cleanly
    call_command("import_legacy_mysql", str(sql_path), dry_run=True)
    assert Member.objects.count() == 0
    assert Event.objects.count() == 0

    # Real import from .sql.gz
    gz_path = tmp_path / "legacy.sql.gz"
    with gzip.open(gz_path, "wt", encoding="utf-8") as fh:
        fh.write(SYNTHETIC_LEGACY_DUMP)

    call_command("import_legacy_mysql", str(gz_path))

    assert Member.objects.count() == 5
    freja = Member.objects.get(legacy_id=1)
    assert freja.email == "freja@lkss.test"
    assert freja.calendar_token == "tok-freja-123456"
    assert freja.is_active is True
    assert freja.has_usable_password() is False  # SHA1 password never imported
    assert freja.voice_part == VoicePart.T2

    jonte = Member.objects.get(legacy_id=2)
    assert jonte.membership_status == MembershipStatus.ON_LEAVE

    alumn = Member.objects.get(legacy_id=3)
    assert alumn.membership_status == MembershipStatus.ALUMNUS
    assert alumn.receives_fracktuellt is False
    assert alumn.is_active is False  # empty password in legacyweb -> blocked

    dead = Member.objects.get(legacy_id=4)
    assert dead.membership_status == MembershipStatus.HONORARY
    assert dead.deceased_date == date(2021, 5, 14)
    assert dead.is_active is False
    assert dead.contact_method == ContactMethod.NONE

    dup = Member.objects.get(legacy_id=5)
    assert dup.email is None  # duplicate email cleared cleanly

    # Groups & roles
    assert not Group.objects.filter(name__in=["Fracktuellt-vägrare", "Saknar avtalskör"]).exists()
    assert Role.objects.filter(name="Stämledare T2").exists()
    wales = Group.objects.get(name="Wales 2019")
    assert wales.kind == GroupKind.TOUR
    assert wales.year == 2019
    avtal = Group.objects.get(name="Avtalskör 1")
    assert avtal.kind == GroupKind.CONTRACT_CHOIR

    koren = Group.objects.get(name="Kören")
    assert set(resolve_group_members(koren)) == {freja, dup}  # jonte is ON_LEAVE, excluded

    mu = Group.objects.get(name="Musikutskott")
    assert list(resolve_group_members(mu)) == [freja]  # freja -> Stämledare T2 -> Stämledare -> MU

    # Events & reglists
    rep = Event.objects.get(legacy_id=100)
    assert "Klädsel: Valfri klädsel" in rep.description
    assert rep.ical_sequence == 2

    board_ev = Event.objects.get(legacy_id=101)
    assert board_ev.visibility == EventVisibility.GROUPS
    assert board_ev.end_at == board_ev.start_at  # clamped from bad end_date < start_date

    rl = Reglist.objects.get(legacy_id=200)
    assert Registration.objects.get(reglist=rl, member=freja).status == RegistrationStatus.YES
    assert Registration.objects.get(reglist=rl, member=alumn).status == RegistrationStatus.MAYBE

    # Idempotency check: set a real password on Freja, re-run import, password stays intact!
    freja.set_password("new-argon2-password")
    freja.save(update_fields=["password"])
    call_command("import_legacy_mysql", str(gz_path))

    assert Member.objects.count() == 5
    freja.refresh_from_db()
    assert freja.check_password("new-argon2-password") is True
