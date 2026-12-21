import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as client from "../api/client";
import { EventDetailPage } from "../pages/EventDetailPage";
import { mockUser, renderWithProviders } from "./testUtils";

let currentMockUser = {
  ...mockUser,
  permissions: { ...mockUser.permissions },
};

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: currentMockUser,
    isLoading: false,
    login: vi.fn(),
    logout: vi.fn(),
    refreshUser: vi.fn(),
  }),
}));

describe("EventDetailPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    currentMockUser = {
      ...mockUser,
      permissions: { ...mockUser.permissions },
    };
  });

  it("renders substitute label and lets member claim an open slot in own voice part", async () => {
    const spy = vi.spyOn(client, "apiRequest").mockImplementation(async (path) => {
      if (path === "/api/events/10") {
        return {
          id: 10,
          title: "Brödsjungning",
          description: "Sjungning på kårhus",
          event_type: { slug: "sjungning", name: "Sjungning", color: "#b45309" },
          start_at: "2027-05-10T18:00:00+02:00",
          end_at: "2027-05-10T20:00:00+02:00",
          is_all_day: false,
          location: "Kårallen",
          visibility: "all_members",
          signup_mode: "slots",
          external_signup_url: "",
          audience_group_ids: [],
          audience_group_names: [],
          tour_group: null,
          reglists: [],
          slots: [
            {
              id: 501,
              voice_part: "T1",
              voice_part_display: "Förstatenor (T1)",
              member: {
                id: 2,
                full_name: "Viktor Tenor",
                first_name: "Viktor",
                last_name: "Tenor",
                voice_part: "T1",
                photo_url: null,
              },
              expected_member: {
                id: 3,
                full_name: "Oskar Ordinarie",
                first_name: "Oskar",
                last_name: "Ordinarie",
                voice_part: "T1",
                photo_url: null,
              },
              is_substitute: true,
              note: "",
              can_claim: false,
              can_unclaim: false,
            },
            {
              id: 502,
              voice_part: "T1",
              voice_part_display: "Förstatenor (T1)",
              member: null,
              expected_member: null,
              is_substitute: false,
              note: "",
              can_claim: true,
              can_unclaim: false,
            },
          ],
        };
      }
      return [];
    });

    renderWithProviders(<EventDetailPage />, { route: "/kalender/10", path: "/kalender/:id" });

    await waitFor(() => {
      expect(screen.getByText("Brödsjungning")).toBeInTheDocument();
    });

    expect(screen.getByText("(ersätter Oskar)")).toBeInTheDocument();

    const claimBtn = screen.getByRole("button", { name: "Anmäl" });
    fireEvent.click(claimBtn);

    await waitFor(() => {
      expect(spy).toHaveBeenCalledWith("/api/events/slots/502/claim", { method: "POST" });
    });
  });

  it("renders external signup link and lets event admins edit it", async () => {
    currentMockUser = {
      ...mockUser,
      permissions: { ...mockUser.permissions, can_manage_events: true },
    };
    const initialUrl = "https://docs.google.com/forms/d/e/initial/viewform";
    const updatedUrl = "https://docs.google.com/forms/d/e/updated/viewform";

    const spy = vi.spyOn(client, "apiRequest").mockImplementation(async (path) => {
      if (path === "/api/events/11") {
        return {
          id: 11,
          title: "Gemensam vårfest",
          description: "Fest med Linnea",
          event_type: { id: 3, slug: "fest", name: "Fest", color: "#be123c" },
          start_at: "2027-05-20T18:00:00+02:00",
          end_at: "2027-05-20T23:00:00+02:00",
          is_all_day: false,
          location: "Nationernas Hus",
          visibility: "all_members",
          signup_mode: "external",
          external_signup_url: initialUrl,
          audience_group_ids: [],
          audience_group_names: [],
          tour_group: null,
          reglists: [],
          slots: [],
        };
      }
      if (path === "/api/events/?tid=kommande") {
        return {
          events: [],
          event_types: [{ id: 3, slug: "fest", name: "Fest", color: "#be123c" }],
          ical_url: "",
          groups: [],
          tour_groups: [],
          contract_groups: [],
        };
      }
      return {};
    });

    renderWithProviders(<EventDetailPage />, { route: "/kalender/11", path: "/kalender/:id" });

    await waitFor(() => {
      expect(screen.getByText("Gemensam vårfest")).toBeInTheDocument();
    });

    const linkBtn = screen.getByRole("link", { name: /Öppna anmälningsformulär/i });
    expect(linkBtn).toHaveAttribute("href", initialUrl);
    expect(linkBtn).toHaveAttribute("target", "_blank");
    expect(linkBtn).toHaveAttribute("rel", "noopener noreferrer");

    fireEvent.click(screen.getByRole("button", { name: "Redigera" }));

    const urlInput = await screen.findByLabelText(/Extern anmälningslänk/i);
    fireEvent.change(urlInput, { target: { value: updatedUrl } });
    fireEvent.click(screen.getByRole("button", { name: "Spara ändringar" }));

    await waitFor(() => {
      expect(spy).toHaveBeenCalledWith(
        "/api/events/11",
        expect.objectContaining({
          method: "PATCH",
          body: expect.stringContaining(updatedUrl),
        })
      );
    });
  });
});
