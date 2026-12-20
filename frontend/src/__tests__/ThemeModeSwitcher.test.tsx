import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { AppShell } from "../layout/AppShell";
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

describe("AppShell MUI v9 theme switcher", () => {
  it("switches between Light, Dark, and System color schemes via useColorScheme", () => {
    renderWithProviders(<AppShell />, { route: "/", path: "*" });

    const themeBtn = screen.getByRole("button", { name: "Växla tema" });
    fireEvent.click(themeBtn);

    fireEvent.click(screen.getByRole("menuitem", { name: /Mörkt läge/i }));
    expect(document.documentElement.getAttribute("data-mui-color-scheme")).toBe("dark");

    fireEvent.click(themeBtn);
    fireEvent.click(screen.getByRole("menuitem", { name: /Ljust läge/i }));
    expect(document.documentElement.getAttribute("data-mui-color-scheme")).toBe("light");

    fireEvent.click(themeBtn);
    fireEvent.click(screen.getByRole("menuitem", { name: /Följ systemet/i }));
    expect(document.documentElement.getAttribute("data-mui-color-scheme")).toBe("light");
  });
});
