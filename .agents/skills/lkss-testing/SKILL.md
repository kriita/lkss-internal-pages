---
name: lkss-testing
description: >-
  Testing conventions and best practices for LKSS Internwebb using pytest,
  pytest-django, and factory_boy without test bloat.
---

# LKSS Internwebb Testing Conventions

We use **`pytest`** + **`pytest-django`** + **`factory_boy`** (Python/Django's standard equivalent to C++'s `gtest`).

## Core Rules
1. **Zero real PII:** All test emails use `@lkss.test` and synthetic data via `members.tests.factories.MemberFactory`.
2. **Shared factories, no duplication:** Import `MemberFactory` from `members.tests.factories` rather than redefining factories across apps.
3. **High-signal, non-bloaty tests:** Group cohesive assertions per flow (e.g. one test per permission boundary or workflow) instead of dozens of trivial 3-line getter tests.
4. **Always test:**
   - **Login wall & auth flows:** Real `POST /accounts/login/` (never rely solely on `force_login` for auth config), inactive/deceased login rejection, password reset emails.
   - **GDPR boundaries:** Verify `personal_number`, `musicum_card_number`, and `calendar_token` are absent for non-staff peers and present for self/staff.
   - **HTMX endpoints:** Send `HTTP_HX_REQUEST="true"` and assert `<html` is absent from the partial response.
   - **DB constraints:** Wrap `pytest.raises(IntegrityError)` in `with transaction.atomic():` so subsequent queries in the same test don't hit `TransactionManagementError`.
   - **Check `conftest.py`:** `StaticFilesStorage` is enabled automatically in pytest so manifest `collectstatic` is not needed.
