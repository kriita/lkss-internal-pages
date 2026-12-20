import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as client from "../api/client";
import { EventDetailPage } from "../pages/EventDetailPage";
import { mockUser, renderWithProviders } from "./testUtils";

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: mockUser,
    isLoading: false,
    login: vi.fn(),
    logout: vi.fn(),
    refreshUser: vi.fn(),
  }),
}));

describe("EventDetailPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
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
});
