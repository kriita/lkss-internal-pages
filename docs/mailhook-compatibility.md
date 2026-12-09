# E-postlistor & `mailhook`-kompatibilitet (`@lkss.se`)

Detta dokument sammanfattar hur LKSS e-postlistor och funktionsadresser (`koren@lkss.se`, `styrelse@lkss.se`, `ordforande@lkss.se`, etc.) fungerar idag, vilket datakontrakt den gamla AWS Lambda-tjänsten (`mailhook`) kräver, samt hur vi går över till **Google Workspace for Nonprofits + Google Groups**.

---

## 1. Rekommenderad målbild: Google Workspace + Google Groups

Eftersom LKSS redan har **Google Workspace for Nonprofits** är målbilden för det nya systemet att flytta `@lkss.se`-listor och funktionsadresser till **Google Groups** (på samma sätt som VilleValla Pub):

- **Varför Google Groups?**
  - Tar bort hela den egenbyggda AWS SES + Lambda + DynamoDB + `legacyapi`-kedjan.
  - Ger inbyggt skräppostfilter, moderatorflöde, sökbara arkiv och möjlighet att svara *som* t.ex. `ordforande@lkss.se`.
  - Kräver minimal kunskap för framtida student-*Webbmästare*.
- **Hur Django-datamodellen stöder detta:**
  - `groups/services.py` innehåller `list_mailing_lists()`, `resolve_mailing_list_recipients(address_or_local_part)`, och `is_known_sender(email)`.
  - I v1 är `Role.email_address`, `Group.email_address` och `Group.email_aliases` källan till sanning för vilka adresser som finns och vilka medlemmar som ska ta emot dem.
  - I Django Admin (`/admin/groups/group/`) finns åtgärden **"Exportera för Google Groups-import (CSV)"** som direkt genererar Google Workspace-kompatibel CSV (`Group Email [Required],Member Email,Member Type,Member Role`) för valda grupper.
  - I v2 (se `BACKLOG.md`) kan en liten synkfunktion använda Google Admin SDK för att trycka medlemslistorna från `resolve_mailing_list_recipients()` direkt till Google Groups med ett klick.

---

## 2. Befintligt `mailhook`-kontrakt (för säker övergång)

Om ni väljer att behålla den gamla AWS Lambda-funktionen `mailhook` under en övergångsperiod (innan DNS/MX flyttas till Google Workspace) får ni **inte** stänga av `legacyapi` utan att ersätta dess kontrakt.

Från `../internwebb/mailhook/mailhook/users.py` och `handlers/mailhook_handler.py`:

1. **Initiering & Auth:**
   - `mailhook` använder Python `gql` med `fetch_schema_from_transport=True` (kräver GraphQL-introspektion).
   - Autentiserar via `mutation getToken($username: String!, $password: String!)` och sätter `Authorization: Basic <token>`.
2. **Listuppslag (`get_users_for_email`):**
   - Hämtar alla grupper via `query getGroups { groups(orderBy: {field: "email_address", dir: ASC}) { id email_address } }`.
   - Matchar **endast på lokaldelen före `@` i gemener** (första träffen vinner).
   - Hämtar mottagare via `query getUsers($groupId: ID!) { group(id: $groupId) { users { email_address } } }`.
3. **Moderering / Känd avsändare (`known_sender`):**
   - Om antalet mottagare > `RECIPIENT_HOLD_LIMIT` (`2`) hålls mailet för granskning såvida inte avsändaren känns igen via:
     `query getUsersByEmail($email: String!) { users(filters: [{field: "email_address", substring: $email}]) { firstname lastname email_address } }`.

### Nödvändiga invarianter i Django
- **Unika lokalnamn:** Inga två `Role` eller `Group` får dela samma skiftlägesokänsliga lokalnamn (valideras i `clean()`).
- **Inga avlidna eller tomma adresser:** `resolve_mailing_list_recipients()` filtrerar bort `deceased_date__isnull=False` och tomma/null `email`, samt returnerar sorterade unika adresser.
- **Känd avsändare:** `is_known_sender(email)` matchar alla levande medlemmar (aktiva, tjänstlediga, gamlingar, hedersmedlemmar).

### Övergångsalternativ om `mailhook` ska leva vidare tillfälligt
- **Alternativ A (enklast om `mailhook` uppdateras):** Exponera 2 bearer-skyddade JSON-endpoints i Django (`/api/mailhook/recipients/?address=...` och `/api/mailhook/known-sender/?email=...`) och uppdatera ~30 rader i `mailhook/users.py`.
- **Alternativ B (noll ändring i Lambda):** Exponera ett minimalt GraphQL-lager i Django som implementerar `getToken`, `groups`, `group(id)` och `users(filters)` ovan.

---

## 3. Checklista före skarpt byte (Cutover)

1. Bestäm om e-postlistor ska skötas via **Google Groups** (rekommenderat) eller `mailhook`.
2. Jämför mottagarlistan för varje `@lkss.se`-adress från `legacyapi` mot `resolve_mailing_list_recipients()` i Django (verifiera att `Kören`, `Aktiva`, `Styrelse`, `Fracktuelltmottagare` och `ordforande@lkss.se` matchar).
3. Verifiera att transaktionsmail från webbplatsen (lösenordsåterställning via **Resend**) har korrekt SPF/DKIM för `lkss.se` oavsett om inkommande e-post går via Google Workspace eller SES.
