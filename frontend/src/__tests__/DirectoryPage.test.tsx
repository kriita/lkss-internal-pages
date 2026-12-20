import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as client from "../api/client";
import { DirectoryPage } from "../pages/DirectoryPage";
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

describe("DirectoryPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("toggles cleanly between Lista and Porträtt views", async () => {
    vi.spyOn(client, "apiRequest").mockResolvedValue({
      query: "",
      total_count: 1,
      stats: {
        koren_total: 2,
        voice_counts: { T1: 1, T2: 0, B1: 1, B2: 0, DIR: 0 },
      },
      search_results: null,
      sections: [
        {
          title: "Förstatenor (T1)",
          default_open: true,
          members: [
            {
              id: 1,
              full_name: "Kalle Tenor",
              first_name: "Kalle",
              last_name: "Tenor",
              nickname: "Kallen",
              voice_part: "T1",
              voice_part_display: "Förstatenor (T1)",
              membership_status: "active",
              membership_status_display: "Aktiv",
              email: "kalle@lkss.test",
              phone_mobile: "070-111 22 33",
              photo_url: null,
              is_deceased: false,
            },
          ],
        },
      ],
      manageable_groups: [],
    });

    renderWithProviders(<DirectoryPage />, { route: "/matrikel", path: "/matrikel" });

    await waitFor(() => {
      expect(screen.getByText("Kalle Tenor")).toBeInTheDocument();
    });

    // Switch to Porträtt grid
    fireEvent.click(screen.getByRole("button", { name: /Porträtt/i }));
    expect(screen.getByText("Kalle Tenor")).toBeInTheDocument();

    // Switch back to Lista
    fireEvent.click(screen.getByRole("button", { name: /Lista/i }));
    expect(screen.getByText("070-111 22 33")).toBeInTheDocument();
  });
});
