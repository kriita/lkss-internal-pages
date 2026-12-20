# Arkitekturella beslut (`docs/decisions.md`)

Detta dokument loggar centrala teknik- och designbeslut för LKSS Internwebb så att framtida *Webbmästare* snabbt förstår *varför* systemet ser ut som det gör.

## ADR-001: Python 3.15 + Django 6.1 → 6.2 LTS
- **Beslut:** Bygg med Python 3.15 (Herokus standardversion, säkerhetsstöd till 2031) och Django 6.1, med planerad uppgradering till **Django 6.2 LTS** när den släpps i april 2027 (stöd till april 2030).
- **Varför:** Python 3.15 stöds fullt ut från Django 6.1, och att gå från 6.1 → 6.2 LTS inför driftsättning är en liten, smärtfri uppgradering som ger tre års långtidsstöd.

## ADR-002: En gemensam `members.Member`-modell som `AUTH_USER_MODEL`
- **Beslut:** `members.Member` är både användarkonto (`AbstractBaseUser`) och körmedlem, med `email = EmailField(unique=True, null=True, blank=True)`.
- **Varför:** Undviker en extra 1-till-1-tabell, ger ett enda gränssnitt i Django Admin och gör att alla relationer (`RoleAssignment`, `Registration`, framtida `Quote`/`Achievement`) pekar direkt på `Member`. Nullbara e-postadresser gör att äldre/avlidna medlemmar utan e-post kan lagras utan fejkadresser.

## ADR-003: Ortogonalt `deceased_date` i stället för status "Avliden"
- **Beslut:** `MembershipStatus` innehåller `ACTIVE`, `ON_LEAVE`, `ALUMNUS`, `HONORARY`, `FRIEND`. Avlidna medlemmar markeras via `deceased_date` (och `is_deceased`-egenskapen), vilket automatiskt spärrar inloggning (`is_active=False`) och exkluderar dem från operativa listor.
- **Varför:** Gör det möjligt att bevara att en avliden medlem t.ex. var *Hedersmedlem* eller *Gamling*.

## ADR-004: Rena additiva härledda grupper (ingen subtraktion)
- **Beslut:** Avskaffar `legacyweb`:s ordnade `add`/`subtract`-regler i databasen.
- **Varför:** De gamla subtraktionsgrupperna behövdes bara för att status och opt-out hanterades som grupper:
  - `Kören - Tjänstlediga` → löses av `Member.membership_status` (`ACTIVE` vs `ON_LEAVE`).
  - `Fracktuellt - vägrare` → löses av `Member.receives_fracktuellt`.
  - `Larmlista - utan kort` → löses av `Member.musicum_card_type` (`NONE` / `PERSONAL` / `CHOIR_ISSUED`) + `musicum_card_number`.
  - `Saknar avtalskör` / `Inaktiva i avtalskörer` → löses av hjälpfunktioner i `groups/services.py`.
  Alla övriga härledda grupper (`Styrelse`, `Stämledare`, `Webbgrupp`, `Musikutskott`, etc.) blir enkla additiva unioner utan risk för buggiga regelordningar.

## ADR-005: `django-tailwind-cli` i stället för Node.js/npm *(Ersatt av ADR-009)*
- **Beslut:** Använd `django-tailwind-cli` (officiell fristående Tailwind v4-binär).
- **Varför:** Ingen `node_modules` eller `package.json` att underhålla. Om man ändå vill byta till npm senare krävs inga malländringar eftersom HTML-mallarna bara använder vanliga Tailwind-klasser.

## ADR-006: Google Groups för `@lkss.se`-listor & S3/R2 för porträttbilder
- **Beslut:** Sikta på Google Workspace for Nonprofits (Google Groups) för `@lkss.se`-adresser (med dokumenterat `mailhook`-kontrakt för säker övergång), och behåll S3/R2 (`django-storages`) för medlemmars porträttbilder i appen. Google Shared Drives kan däremot användas direkt för notarkiv/protokoll via länkar.

## ADR-007: Ögonblicksbilder för anmälningar & VVP-inspirerade `EventSlot` för sjungningar
- **Beslut:**
  1. För `SignupMode.RSVP` skapas individuella `Registration(status=PENDING, expected=True, voice_part_snapshot=...)`-rader när en händelse/anmälningslista sparas (`snapshot_reglist_invitees`), i stället för att dynamiskt slå upp `Kören` i efterhand.
  2. För `SignupMode.SLOTS` (främst *Sjungningar* som Nolle-P och brödsjungningar) används `EventSlot(event, voice_part, member, expected_member)`, inspirerat av VilleValla Pubs `Shift`-modell. Till att börja med tillåts bara anmälan till sin egen `voice_part`.
- **Varför:** Löser den gamla sidans bugg där nya sångare dyker upp som "ej svarat" på tio år gamla anmälningslistor, och ger exakt stäm-för-stämma-bokning och ersättarstöd (`ersätter <Namn>`).

## ADR-008: Direktredigering (`✎`) på sidorna & tema "Konserthus & Frack"
- **Beslut:** Administratörer och behöriga funktionärer redigerar innehåll direkt via `✎`- och `+ Ny ...`-knappar på Startsidan, Kalendariet, Poster och Matrikel/Profil i stället för en separat `/hantera`-vy; Django `/admin/` reserveras för superusers. Designen använder temat *Konserthus & Frack* (varmt pergament/elfenben i ljust läge, konserthussvart i mörkt läge, Deep Frack Navy & mässingsguld).

### ADR-009: React + TypeScript + MUI SPA med Django Ninja API & Same-Origin Session Security
- **Kontext:** Django-serverrenderade vyer med HTMX och Tailwind CSS kändes visuellt platta och begränsade för interaktiva flöden (månadskalender, stämplatser, direktsökning, fotogalleri med lightbox och formulärdialoger), särskilt jämfört med VVP:s React + MUI-gränssnitt.
- **Beslut:** Behåll **en enda Django 6.1-backend** (samma ursprung/domän i produktion) och bygg ett modernt **React 19 + TypeScript + Material UI (MUI v6)**-gränssnitt med Vite och `pnpm`. Backend exponerar ett typat JSON-API under `/api/` via **Django Ninja** (`django-ninja`), och Django serverar den byggda SPA-applikationen (`static/spa/index.html`) via WhiteNoise. `django-tailwind-cli` och `django-htmx` tas bort.
- **Säkerhetsmodell (Single-Origin Auth & CSRF):**
  - Autentisering använder vanliga **Django-sessionscookies** (`HttpOnly`, `SameSite=Lax`, `Secure` i produktion) — inga JWT-tokens i `localStorage`.
  - Alla skrivande anrop (`POST`/`PATCH`/`DELETE`) skyddas av Djangos CSRF-token (`csrftoken`-cookie läses av SPA:n och skickas i `X-CSRFToken`), samt `django-axes` mot brute-force.
  - `ApiAwareLoginRequiredMiddleware` gör att oinloggade anrop mot `/api/` returnerar `401` JSON i stället för `302`-omdirigering till HTML-inloggning.
  - Känsliga fält (t.ex. `personal_number`, `musicum_card_*`, `calendar_token`) strippas alltid på serversidan i `/api/members/{id}` om betraktaren inte är medlemmen själv eller `is_staff`.
  - Uppladdade porträtt och galleribilder valideras med Pillow (`validate_uploaded_image`) och storleksgränser innan lagring.

### ADR-010: Uppgradering till MUI v9, React 19, React Router v8, Vite 8 & TypeScript 7
- **Kontext:** För att undvika teknisk skuld och dra nytta av moderna prestanda- och UX-mönster migreras frontendstacken till aktuella huvudversioner (`@mui/material` 9.6, `react` 19.3, `react-router` 8.5, `vite` 8.4/Rolldown, `vitest` 5.1, `typescript` 7.1).
- **Beslut & UX-mönster:**
  - **MUI v9 CSS Theme Variables:** `frontend/src/theme.ts` använder `cssVariables: { colorSchemeSelector: "data-mui-color-scheme" }`, `colorSchemes: { light, dark }` och `theme.applyStyles("dark", ...)`. `ThemeProvider` kör `defaultMode="system"` och `disableTransitionOnChange`, och `index.html` sätter `data-mui-color-scheme` synkront före första rendering för att eliminera ljusblixt (FOUC).
  - **Light / Dark / System-väljare:** Toppmenyn använder MUI:s `useColorScheme()` med valen *Ljust läge*, *Mörkt läge* och *Följ systemet*.
  - **MUI v9 API-standardisering:** `Grid2` är ersatt av standard-`Grid`, legacy `InputProps`/`InputLabelProps`/`primaryTypographyProps`/`ModalProps` är migrerade till `slotProps`, system-props på `Stack`/`Typography` ligger i `sx`, och `useFlexGap` används på radbrytande `Stack`-rader.
  - **React Router v8:** `react-router-dom` är borttagen; all routing importeras direkt från `react-router`.
