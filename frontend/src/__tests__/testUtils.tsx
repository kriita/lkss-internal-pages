import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

import { NotificationProvider } from "../context/NotificationContext";
import { ThemeModeProvider } from "../context/ThemeModeContext";
import type { CurrentUser } from "../api/types";

export const mockUser: CurrentUser = {
  id: 1,
  email: "sangare@lkss.test",
  full_name: "Kalle Tenor",
  first_name: "Kalle",
  last_name: "Tenor",
  voice_part: "T1",
  voice_part_display: "Förstatenor (T1)",
  membership_status: "active",
  membership_status_display: "Aktiv",
  photo_url: null,
  pending_count: 2,
  permissions: {
    can_manage_events: false,
    can_manage_announcements: false,
    can_manage_positions: false,
    can_manage_members: false,
    can_manage_gallery: false,
    is_staff: false,
    is_superuser: false,
  },
};

export function renderWithProviders(
  ui: React.ReactElement,
  {
    route = "/",
    path = "*",
  }: {
    route?: string;
    path?: string;
  } = {}
) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <ThemeModeProvider>
        <NotificationProvider>
          <MemoryRouter initialEntries={[route]}>
            <Routes>
              <Route path={path} element={ui} />
            </Routes>
          </MemoryRouter>
        </NotificationProvider>
      </ThemeModeProvider>
    </QueryClientProvider>
  );
}
