from __future__ import annotations

from datetime import date, datetime

from ninja import Schema


class MessageOut(Schema):
    detail: str


class MemberBriefOut(Schema):
    id: int
    full_name: str
    first_name: str
    last_name: str
    nickname: str = ""
    voice_part: str = ""
    voice_part_display: str = ""
    photo_url: str | None = None
    is_deceased: bool = False


class PermissionsOut(Schema):
    can_manage_events: bool
    can_manage_announcements: bool
    can_manage_positions: bool
    can_manage_members: bool
    can_manage_gallery: bool
    is_staff: bool
    is_superuser: bool


class CurrentUserOut(Schema):
    id: int
    email: str | None = None
    full_name: str
    first_name: str
    last_name: str
    voice_part: str = ""
    voice_part_display: str = ""
    membership_status: str
    membership_status_display: str
    photo_url: str | None = None
    pending_count: int = 0
    permissions: PermissionsOut


class LoginIn(Schema):
    email: str
    password: str


class PasswordChangeIn(Schema):
    old_password: str
    new_password1: str
    new_password2: str


class PasswordResetIn(Schema):
    email: str


class DemoAccountOut(Schema):
    email: str
    label: str
    role_summary: str


class DemoConfigOut(Schema):
    enabled: bool
    banner_text: str = ""
    password_hint: str = ""
    accounts: list[DemoAccountOut] = []


# --- Announcements & Home ---


class AnnouncementOut(Schema):
    id: int
    title: str
    body: str
    is_pinned: bool
    author: MemberBriefOut | None = None
    created_at: datetime
    updated_at: datetime


class AnnouncementIn(Schema):
    title: str
    body: str
    is_pinned: bool = False


class EventTypeOut(Schema):
    id: int
    name: str
    slug: str
    color: str


class GroupOptionOut(Schema):
    id: int
    name: str
    slug: str
    kind: str


class PendingSignupOut(Schema):
    event_id: int
    event_title: str
    event_type: EventTypeOut
    start_at: datetime
    reglist_id: int
    deadline: datetime | None = None
    deadline_passed: bool


class OpenSlotSjungningOut(Schema):
    event_id: int
    event_title: str
    event_type: EventTypeOut
    start_at: datetime
    location: str
    open_slot_id: int
    voice_part: str
    open_count: int


class HomeEventRowOut(Schema):
    id: int
    title: str
    event_type: EventTypeOut
    start_at: datetime
    end_at: datetime
    is_all_day: bool
    location: str
    is_expected: bool
    status_code: str = ""
    status_label: str = ""
    external_signup_url: str = ""


class HomeOut(Schema):
    pending_signups: list[PendingSignupOut]
    open_slot_sjungningar: list[OpenSlotSjungningOut]
    upcoming_events: list[HomeEventRowOut]
    announcements: list[AnnouncementOut]


# --- Events & Kalendarium ---


class EventSlotOut(Schema):
    id: int
    voice_part: str
    voice_part_display: str
    member: MemberBriefOut | None = None
    expected_member: MemberBriefOut | None = None
    is_substitute: bool
    note: str
    can_claim: bool
    can_unclaim: bool


class EventListRowOut(Schema):
    id: int
    title: str
    event_type: EventTypeOut
    start_at: datetime
    end_at: datetime
    is_all_day: bool
    location: str
    visibility: str
    signup_mode: str
    external_signup_url: str = ""
    reglist_id: int | None = None
    my_rsvp_status: str | None = None
    my_rsvp_label: str | None = None
    my_slot_id: int | None = None
    my_slot_voice_part: str | None = None
    claimable_slot_id: int | None = None
    claimable_slot_voice_part: str | None = None
    slots_filled: int = 0
    slots_total: int = 0
    is_expected: bool = False
    is_unanswered: bool = False
    deadline_passed: bool = False


class CalendarPageOut(Schema):
    events: list[EventListRowOut]
    event_types: list[EventTypeOut]
    ical_url: str
    groups: list[GroupOptionOut]
    tour_groups: list[GroupOptionOut]
    contract_groups: list[GroupOptionOut]


class VoiceSummaryRowOut(Schema):
    code: str
    label: str
    yes: int
    maybe: int
    no: int
    unanswered: int


class RegistrationRowOut(Schema):
    id: int
    member: MemberBriefOut
    status: str
    status_display: str
    voice_part_snapshot: str
    replacing_member: MemberBriefOut | None = None
    comment: str
    responded_at: datetime


class ReglistDetailOut(Schema):
    id: int
    name: str
    deadline: datetime | None = None
    comment_label: str
    deadline_passed: bool
    can_rsvp: bool
    can_manage: bool = False
    target_group_ids: list[int]
    my_registration: RegistrationRowOut | None = None
    voice_rows: list[VoiceSummaryRowOut]
    totals: dict[str, int]
    yes_regs: list[RegistrationRowOut]
    maybe_regs: list[RegistrationRowOut]
    no_regs: list[RegistrationRowOut]
    replaced_ids: list[int]
    unanswered_members: list[MemberBriefOut]


class EventDetailOut(Schema):
    id: int
    title: str
    description: str
    event_type: EventTypeOut
    start_at: datetime
    end_at: datetime
    is_all_day: bool
    location: str
    visibility: str
    signup_mode: str
    external_signup_url: str = ""
    audience_group_ids: list[int]
    audience_group_names: list[str]
    tour_group: GroupOptionOut | None = None
    reglists: list[ReglistDetailOut]
    slots: list[EventSlotOut]


class EventUpsertIn(Schema):
    title: str
    event_type_id: int
    start_at: datetime
    end_at: datetime
    is_all_day: bool = False
    location: str = ""
    description: str = ""
    visibility: str = "all_members"
    audience_group_ids: list[int] = []
    tour_group_id: int | None = None
    signup_mode: str = "none"
    external_signup_url: str = ""
    signup_deadline: datetime | None = None
    signup_comment_label: str = "Kommentar"
    signup_target_group_ids: list[int] = []
    slots_t1: int = 2
    slots_t2: int = 2
    slots_b1: int = 2
    slots_b2: int = 2
    slots_dir: int = 0
    slots_contract_group_id: int | None = None


class RsvpIn(Schema):
    status: str
    comment: str = ""


class SlotAddIn(Schema):
    voice_part: str
    note: str = ""


# --- Positions (/poster/) ---


class RoleAssignmentOut(Schema):
    id: int
    member: MemberBriefOut
    start_date: date | None = None


class PositionRoleOut(Schema):
    id: int
    name: str
    short_code: str
    email_address: str
    description: str
    vu_contact: str
    expected_seats: int
    assignments: list[RoleAssignmentOut]
    active_count: int
    vacant_seats: int
    is_vacant: bool
    is_partially_vacant: bool


class PositionOrganOut(Schema):
    organ: str
    title: str
    short_code: str
    email_address: str
    vu_contact: str
    associated_label: str
    core_roles: list[PositionRoleOut]
    associated_roles: list[PositionRoleOut]


class PositionsOverviewOut(Schema):
    sections: list[PositionOrganOut]
    standing_role_count: int
    filled_role_count: int
    vacant_role_count: int
    active_members: list[MemberBriefOut]


class RoleAssignIn(Schema):
    member_id: int


# --- Members & Profiles ---


class DirectoryMemberOut(Schema):
    id: int
    full_name: str
    first_name: str
    last_name: str
    nickname: str
    voice_part: str
    voice_part_display: str
    membership_status: str
    membership_status_display: str
    email: str | None = None
    phone_mobile: str
    photo_url: str | None = None
    is_deceased: bool


class DirectorySectionOut(Schema):
    title: str
    email_address: str
    count: int
    default_open: bool
    members: list[DirectoryMemberOut]


class DirectoryStatsOut(Schema):
    koren_count: int
    aktiva_count: int
    on_leave_count: int
    voice_counts: dict[str, int]


class DirectoryOut(Schema):
    stats: DirectoryStatsOut
    sections: list[DirectorySectionOut]
    search_results: list[DirectoryMemberOut] | None = None
    manageable_groups: list[GroupOptionOut]


class ProfileRoleOut(Schema):
    role_name: str
    start_date: date | None = None
    end_date: date | None = None


class ProfileTourOut(Schema):
    group_id: int
    group_name: str
    event_id: int | None = None


class ProfileEventHistoryOut(Schema):
    event_id: int | None = None
    title: str
    start_at: datetime | None = None
    status_label: str


class MemberPrivateOut(Schema):
    personal_number: str
    musicum_card_type: str
    musicum_card_type_display: str
    musicum_card_number: str
    contact_method: str
    contact_method_display: str
    receives_fracktuellt: bool
    calendar_token: str


class MemberProfileOut(Schema):
    id: int
    first_name: str
    last_name: str
    full_name: str
    nickname: str
    title: str
    email: str | None = None
    voice_part: str
    voice_part_display: str
    membership_status: str
    membership_status_display: str
    deceased_date: date | None = None
    is_deceased: bool
    is_active: bool
    photo_url: str | None = None
    phone_mobile: str
    phone_home: str
    phone_work: str
    address_line1: str
    address_line2: str
    postal_address: str
    country: str
    company: str
    website: str
    start_term: str
    binder_number: str
    member_date: date | None = None
    wont_eat: str
    notable_skills: str
    bio: str
    swish_url: str
    is_own_profile: bool
    group_ids: list[int]
    private: MemberPrivateOut | None = None
    active_roles: list[ProfileRoleOut]
    historical_roles: list[ProfileRoleOut]
    tours: list[ProfileTourOut]
    other_groups: list[GroupOptionOut]
    upcoming_events: list[ProfileEventHistoryOut]
    past_events: list[ProfileEventHistoryOut]


class MemberSelfUpdateIn(Schema):
    first_name: str
    last_name: str
    nickname: str = ""
    title: str = ""
    phone_mobile: str = ""
    phone_home: str = ""
    phone_work: str = ""
    address_line1: str = ""
    address_line2: str = ""
    postal_address: str = ""
    country: str = "Sverige"
    company: str = ""
    website: str = ""
    wont_eat: str = ""
    notable_skills: str = ""
    bio: str = ""
    contact_method: str = "email"
    receives_fracktuellt: bool = True
    personal_number: str = ""


class MemberAdminUpsertIn(Schema):
    first_name: str
    last_name: str
    nickname: str = ""
    email: str | None = None
    voice_part: str = ""
    membership_status: str = "active"
    start_term: str = ""
    binder_number: str = ""
    member_date: date | None = None
    deceased_date: date | None = None
    musicum_card_type: str = "none"
    musicum_card_number: str = ""
    receives_fracktuellt: bool = True
    is_active: bool = True
    member_group_ids: list[int] = []


# --- Gallery ---


class PhotoOut(Schema):
    id: int
    album_id: int
    image_url: str
    caption: str
    taken_at: datetime | None = None
    uploaded_by: MemberBriefOut | None = None
    created_at: datetime
    can_delete: bool


class PhotoAlbumListOut(Schema):
    id: int
    title: str
    description: str
    cover_url: str | None = None
    photo_count: int
    event_id: int | None = None
    event_title: str | None = None
    tour_group_name: str | None = None
    created_at: datetime


class PhotoAlbumDetailOut(Schema):
    id: int
    title: str
    description: str
    cover_photo_id: int | None = None
    event_id: int | None = None
    event_title: str | None = None
    tour_group_id: int | None = None
    tour_group_name: str | None = None
    created_by: MemberBriefOut | None = None
    created_at: datetime
    photos: list[PhotoOut]


class PhotoAlbumIn(Schema):
    title: str
    description: str = ""
    event_id: int | None = None
    tour_group_id: int | None = None
