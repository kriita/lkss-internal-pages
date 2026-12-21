export interface MemberBrief {
  id: number;
  full_name: string;
  first_name: string;
  last_name: string;
  nickname: string;
  voice_part: string;
  voice_part_display: string;
  photo_url: string | null;
  is_deceased: boolean;
}

export interface Permissions {
  can_manage_events: boolean;
  can_manage_announcements: boolean;
  can_manage_positions: boolean;
  can_manage_members: boolean;
  can_manage_gallery: boolean;
  is_staff: boolean;
  is_superuser: boolean;
}

export interface CurrentUser {
  id: number;
  email: string | null;
  full_name: string;
  first_name: string;
  last_name: string;
  voice_part: string;
  voice_part_display: string;
  membership_status: string;
  membership_status_display: string;
  photo_url: string | null;
  pending_count: number;
  permissions: Permissions;
}

export interface DemoAccount {
  email: string;
  label: string;
  role_summary: string;
}

export interface DemoConfig {
  enabled: boolean;
  banner_text: string;
  password_hint: string;
  accounts: DemoAccount[];
}

export interface EventType {
  id: number;
  name: string;
  slug: string;
  color: string;
}

export interface GroupOption {
  id: number;
  name: string;
  slug: string;
  kind: string;
}

export interface Announcement {
  id: number;
  title: string;
  body: string;
  is_pinned: boolean;
  author: MemberBrief | null;
  created_at: string;
  updated_at: string;
}

export interface PendingSignup {
  event_id: number;
  event_title: string;
  event_type: EventType;
  start_at: string;
  reglist_id: number;
  deadline: string | null;
  deadline_passed: boolean;
}

export interface OpenSlotSjungning {
  event_id: number;
  event_title: string;
  event_type: EventType;
  start_at: string;
  location: string;
  open_slot_id: number;
  voice_part: string;
  open_count: number;
}

export interface HomeEventRow {
  id: number;
  title: string;
  event_type: EventType;
  start_at: string;
  end_at: string;
  is_all_day: boolean;
  location: string;
  is_expected: boolean;
  status_code: string;
  status_label: string;
  external_signup_url: string;
}

export interface HomeData {
  pending_signups: PendingSignup[];
  open_slot_sjungningar: OpenSlotSjungning[];
  upcoming_events: HomeEventRow[];
  announcements: Announcement[];
}

export interface EventSlot {
  id: number;
  voice_part: string;
  voice_part_display: string;
  member: MemberBrief | null;
  expected_member: MemberBrief | null;
  is_substitute: boolean;
  note: string;
  can_claim: boolean;
  can_unclaim: boolean;
}

export interface EventListRow {
  id: number;
  title: string;
  event_type: EventType;
  start_at: string;
  end_at: string;
  is_all_day: boolean;
  location: string;
  visibility: string;
  signup_mode: "none" | "rsvp" | "slots" | "external";
  external_signup_url: string;
  reglist_id: number | null;
  my_rsvp_status: string | null;
  my_rsvp_label: string | null;
  my_slot_id: number | null;
  my_slot_voice_part: string | null;
  claimable_slot_id: number | null;
  claimable_slot_voice_part: string | null;
  slots_filled: number;
  slots_total: number;
  is_expected: boolean;
  is_unanswered: boolean;
  deadline_passed: boolean;
}

export interface CalendarPageData {
  events: EventListRow[];
  event_types: EventType[];
  ical_url: string;
  groups: GroupOption[];
  tour_groups: GroupOption[];
  contract_groups: GroupOption[];
}

export interface VoiceSummaryRow {
  code: string;
  label: string;
  yes: number;
  maybe: number;
  no: number;
  unanswered: number;
}

export interface RegistrationRow {
  id: number;
  member: MemberBrief;
  status: string;
  status_display: string;
  voice_part_snapshot: string;
  replacing_member: MemberBrief | null;
  comment: string;
  responded_at: string;
}

export interface ReglistDetail {
  id: number;
  name: string;
  deadline: string | null;
  comment_label: string;
  deadline_passed: boolean;
  can_rsvp: boolean;
  can_manage: boolean;
  target_group_ids: number[];
  my_registration: RegistrationRow | null;
  voice_rows: VoiceSummaryRow[];
  totals: Record<string, number>;
  yes_regs: RegistrationRow[];
  maybe_regs: RegistrationRow[];
  no_regs: RegistrationRow[];
  replaced_ids: number[];
  unanswered_members: MemberBrief[];
}

export interface EventDetail {
  id: number;
  title: string;
  description: string;
  event_type: EventType;
  start_at: string;
  end_at: string;
  is_all_day: boolean;
  location: string;
  visibility: string;
  signup_mode: "none" | "rsvp" | "slots" | "external";
  external_signup_url: string;
  audience_group_ids: number[];
  audience_group_names: string[];
  tour_group: GroupOption | null;
  reglists: ReglistDetail[];
  slots: EventSlot[];
}

export interface RoleAssignment {
  id: number;
  member: MemberBrief;
  start_date: string | null;
}

export interface PositionRole {
  id: number;
  name: string;
  short_code: string;
  email_address: string;
  description: string;
  vu_contact: string;
  expected_seats: number;
  assignments: RoleAssignment[];
  active_count: number;
  vacant_seats: number;
  is_vacant: boolean;
  is_partially_vacant: boolean;
}

export interface PositionOrgan {
  organ: string;
  title: string;
  short_code: string;
  email_address: string;
  vu_contact: string;
  associated_label: string;
  core_roles: PositionRole[];
  associated_roles: PositionRole[];
}

export interface PositionsOverview {
  sections: PositionOrgan[];
  standing_role_count: number;
  filled_role_count: number;
  vacant_role_count: number;
  active_members: MemberBrief[];
}

export interface DirectoryMember {
  id: number;
  full_name: string;
  first_name: string;
  last_name: string;
  nickname: string;
  voice_part: string;
  voice_part_display: string;
  membership_status: string;
  membership_status_display: string;
  email: string | null;
  phone_mobile: string;
  photo_url: string | null;
  is_deceased: boolean;
}

export interface DirectorySection {
  title: string;
  email_address: string;
  count: number;
  default_open: boolean;
  members: DirectoryMember[];
}

export interface DirectoryData {
  stats: {
    koren_count: number;
    aktiva_count: number;
    on_leave_count: number;
    voice_counts: Record<string, number>;
  };
  sections: DirectorySection[];
  search_results: DirectoryMember[] | null;
  manageable_groups: GroupOption[];
}

export interface MemberPrivate {
  personal_number: string;
  musicum_card_type: string;
  musicum_card_type_display: string;
  musicum_card_number: string;
  contact_method: string;
  contact_method_display: string;
  receives_fracktuellt: boolean;
  calendar_token: string;
}

export interface MemberProfile {
  id: number;
  first_name: string;
  last_name: string;
  full_name: string;
  nickname: string;
  title: string;
  email: string | null;
  voice_part: string;
  voice_part_display: string;
  membership_status: string;
  membership_status_display: string;
  deceased_date: string | null;
  is_deceased: boolean;
  is_active: boolean;
  photo_url: string | null;
  phone_mobile: string;
  phone_home: string;
  phone_work: string;
  address_line1: string;
  address_line2: string;
  postal_address: string;
  country: string;
  company: string;
  website: string;
  start_term: string;
  binder_number: string;
  member_date: string | null;
  wont_eat: string;
  notable_skills: string;
  bio: string;
  swish_url: string;
  is_own_profile: boolean;
  group_ids: number[];
  private: MemberPrivate | null;
  active_roles: { role_name: string; start_date: string | null; end_date: string | null }[];
  historical_roles: { role_name: string; start_date: string | null; end_date: string | null }[];
  tours: { group_id: number; group_name: string; event_id: number | null }[];
  other_groups: GroupOption[];
  upcoming_events: { event_id: number | null; title: string; start_at: string | null; status_label: string }[];
  past_events: { event_id: number | null; title: string; start_at: string | null; status_label: string }[];
}

export interface Photo {
  id: number;
  album_id: number;
  image_url: string;
  caption: string;
  taken_at: string | null;
  uploaded_by: MemberBrief | null;
  created_at: string;
  can_delete: boolean;
}

export interface PhotoAlbumListItem {
  id: number;
  title: string;
  description: string;
  cover_url: string | null;
  photo_count: number;
  event_id: number | null;
  event_title: string | null;
  tour_group_name: string | null;
  created_at: string;
}

export interface PhotoAlbumDetail {
  id: number;
  title: string;
  description: string;
  cover_photo_id: number | null;
  event_id: number | null;
  event_title: string | null;
  tour_group_id: number | null;
  tour_group_name: string | null;
  created_by: MemberBrief | null;
  created_at: string;
  photos: Photo[];
}
