# Backlog (v2 & framtida idéer)

Funktioner som medvetet hålls utanför v1 för att hålla första lanseringen snabb, säker och lätt att underhålla. Datamodellen i v1 är designad så att allt nedan kan läggas till utan brytande databasändringar:

- **Utmärkelser / Achievements (VVP-inspirerat):** `Achievement` + `MemberAchievement` kopplat till `members.Member`.
- **Citatbok (VVP-inspirerat):** `Quote(member, quoted_by, text, context, created_at)` på profilsidor.
- **Detaljerad närvaro- & sångstatistik:** "Kjamizfakta", närvaroprocent på rep/konserter och "Har sjungit mest med" beräknat direkt från `events.Registration`, `groups.RoleAssignment` och `groups.GroupMembership`.
- **Google Groups-synk:** Knapp/kommando i admin som synkar `groups.services.resolve_mailing_list_recipients()` till Google Workspace via Google Admin SDK.
- **Google Shared Drive / Notarkiv:** Länksamling eller integration mot LKSS delade Google Drive-mappar för noter och protokoll (ersätter gamla `lcms_filestore`).
- **Google OAuth-inloggning:** Aktivera Google-inloggning i `django-allauth` för aktiva medlemmar med `@lkss.se`-konto (med bibehållen e-post + lösenord för Gamlingar).
- **Händelsepåminnelser via Resend:** Automatiska/manuella påminnelser till medlemmar som ännu inte svarat på en `Reglist`.
- **Separat vy/flik för Sjungningar:** Överväga att bryta ut *Sjungningar* (Nolle-P-sjungningar och brödsjungningar) från övriga kalenderhändelser till en egen flik eller undersida om kalendariet blir för fullt under mottagningen.
- **Flexibel stämbehörighet på `EventSlot`:** Möjlighet för utvalda sångare (t.ex. som kan sjunga både T1 och T2) att anmäla sig till stämplatser i fler än sin ordinarie stämma.
- **Uppgradering till Django 6.2 LTS:** Planerad till april 2027 vid skarp driftsättning.
