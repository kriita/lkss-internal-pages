---
name: lkss-testing
description: >-
  Testing conventions and best practices for LKSS Internwebb using pytest,
  pytest-django, factory_boy, and Vitest + Testing Library without test bloat.
---

# LKSS Internwebb Testing Conventions

Backend uses **`pytest`** + **`pytest-django`** + **`factory_boy`**. Frontend uses **`vitest`** (v5) + **`@testing-library/react`** + **`jsdom`** (v31).

## Core Rules
1. **Zero real PII:** All test emails use `@lkss.test` and synthetic data via `members.tests.factories.MemberFactory` (backend) or `frontend/src/__tests__/testUtils.tsx` (frontend).
2. **Shared helpers, no duplication:** Import `MemberFactory` from `members.tests.factories` in Python and `renderWithProviders` / `mockUser` from `frontend/src/__tests__/testUtils.tsx` in TypeScript.
3. **High-signal, non-bloaty tests:** Group cohesive assertions per flow (e.g. one test per permission boundary or workflow) instead of trivial getter tests.
4. **Always test on the backend (`api/tests/`, `*/tests/`):**
   - **API auth & CSRF:** Verify unauthenticated `/api/` calls return `401` JSON (not `302`), `Client(enforce_csrf_checks=True)` blocks missing `X-CSRFToken` with `403`, and inactive/deceased members cannot log in.
   - **GDPR boundaries:** Verify `private` (`personal_number`, `musicum_card_*`, `calendar_token`) is `None` for non-staff peers on `GET /api/members/{id}` and populated for self/`is_staff`.
   - **Image uploads:** Validate Pillow image checks (`gallery` album multi-upload & member portraits) with real in-memory PNGs and corrupt byte payloads (`400`).
   - **DB constraints:** Wrap `pytest.raises(IntegrityError)` in `with transaction.atomic():` so subsequent queries in the same test don't hit `TransactionManagementError`.
   - **`conftest.py`:** `StaticFilesStorage` is enabled automatically in pytest so manifest `collectstatic` is not needed.
5. **Always test on the frontend (`frontend/src/__tests__/`):**
   - Mock `apiRequest` (from `../api/client`) and `useAuth` cleanly; wrap components with `renderWithProviders` (QueryClient + `ThemeModeProvider` + `NotificationProvider` + `MemoryRouter` from `"react-router"`).
   - Keep `frontend/src/setupTests.ts` shims intact (`localStorage` for Node 26 + `window.matchMedia` for MUI v9 `useColorScheme` / `defaultMode="system"`).
