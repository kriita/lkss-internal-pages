---
name: lkss-frontend
description: >-
  React 19, TypeScript 7, MUI v9, React Router v8, Vite 8, and Django Ninja API
  conventions and gotchas for LKSS Internwebb.
---

# LKSS Internwebb Frontend Conventions

## 1. MUI v9 Theming & Dark/Light/System Mode
- **CSS Theme Variables:** `frontend/src/theme.ts` defines a single `lkssTheme` using `cssVariables: { colorSchemeSelector: "data-mui-color-scheme" }` and `colorSchemes: { light, dark }` (*Konserthus & Frack* palette).
- **Zero-FOUC Pre-Paint Script:** `frontend/index.html` sets `data-mui-color-scheme` synchronously in `<head>` from `localStorage["mui-mode"]` / `prefers-color-scheme` before React mounts.
- **Switching Modes:** `ThemeModeProvider` (`frontend/src/context/ThemeModeContext.tsx`) wraps `<ThemeProvider theme={lkssTheme} defaultMode="system" noSsr disableTransitionOnChange>`. Use `useThemeMode()` (or MUI's `useColorScheme()`) for *Ljust läge / Mörkt läge / Följ systemet*.
- **Dynamic Styling:** Use `(theme.vars || theme).palette.*` and `theme.applyStyles("dark", ...)` rather than branching on `theme.palette.mode`. Never combine `elevation > 0` with `variant="outlined"` on `Card`/`Paper`.

## 2. MUI v9 & React Router v8 API Rules
- **Routing (`react-router` v8):** `react-router-dom` is removed. Always import `BrowserRouter`, `MemoryRouter`, `Routes`, `Route`, `NavLink`, `Link`, `useNavigate`, `useParams`, `useSearchParams`, `useLocation` from `"react-router"`.
- **Grid:** Use `Grid` from `"@mui/material"` (`size={{ xs: 12, md: 6 }}`). `Grid2` and `item` do not exist in MUI v9.
- **Slots:** Never use `InputProps`, `InputLabelProps`, `primaryTypographyProps`, or `ModalProps`. Use `slotProps` (`slotProps={{ input: ... }}`, `slotProps={{ inputLabel: ... }}`, `slotProps={{ primary: { sx: ... } }}`, `slotProps={{ root: { keepMounted: true } }}`).
- **No Legacy System Props:** `Stack`, `Typography`, `Grid`, and `Box` do not accept shorthand system props (`alignItems`, `justifyContent`, `flexWrap`, `gap`, `fontWeight`, `display`, `mt`, etc.). Put them inside `sx={{ ... }}`, and add `useFlexGap` on wrapping `Stack`s (`flexWrap: "wrap"`).

## 3. Single-Origin API Client (`frontend/src/api/client.ts`)
- Always use `apiRequest()` (or `FormData` upload via `apiRequest` without forcing `Content-Type`). It sends `credentials: "same-origin"` and attaches `X-CSRFToken` from the `csrftoken` cookie on mutations.
- Never store auth tokens or secrets in `localStorage`.
- On Windows, pass `--store-dir F:\antigravity-tmp\pnpm-store` to `pnpm install` to avoid filling `C:`.
