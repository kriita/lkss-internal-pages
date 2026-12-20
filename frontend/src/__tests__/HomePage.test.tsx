import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as client from "../api/client";
import { HomePage } from "../pages/HomePage";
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

describe("HomePage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("shows 5 pending signups by default with overflow toggle and quick Anmäl", async () => {
    const pending = Array.from({ length: 7 }, (_, idx) => ({
      reglist_id: idx + 1,
      event_id: 100 + idx,
      event_title: `Sjungning ${idx + 1}`,
      start_at: "2027-05-01T18:00:00+02:00",
      location: "Kårallen",
      event_type: { slug: "sjungning", name: "Sjungning", color: "#b45309" },
      deadline: null,
      deadline_passed: false,
    }));

    const spy = vi.spyOn(client, "apiRequest").mockImplementation(async (path) => {
      if (path === "/api/home/") {
        return {
          pending_signups: pending,
          open_slot_sjungningar: [],
          upcoming_events: [],
          announcements: [],
        };
      }
      return { ok: true };
    });

    renderWithProviders(<HomePage />);

    await waitFor(() => {
      expect(screen.getByText("Sjungning 1")).toBeInTheDocument();
    });

    expect(screen.getByText("Sjungning 5")).toBeVisible();
    expect(screen.getByText("Sjungning 6")).not.toBeVisible();

    const expandBtn = screen.getByRole("button", { name: /Visa alla 7 obesvarade \(2 till\)/i });
    fireEvent.click(expandBtn);

    expect(screen.getByText("Sjungning 6")).toBeVisible();
    expect(screen.getByText("Sjungning 7")).toBeVisible();

    const anmalButtons = screen.getAllByRole("button", { name: "Anmäl" });
    fireEvent.click(anmalButtons[0]);

    await waitFor(() => {
      expect(spy).toHaveBeenCalledWith(
        "/api/events/reglists/1/rsvp",
        expect.objectContaining({ method: "POST" })
      );
    });
  });
});
