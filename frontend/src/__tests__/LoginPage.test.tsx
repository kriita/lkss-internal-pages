import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { DemoConfig } from "../api/types";
import { ApiError } from "../api/client";
import { LoginPage } from "../pages/LoginPage";
import { renderWithProviders } from "./testUtils";

const mockLogin = vi.fn();
let mockDemo: DemoConfig | null = null;

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: null,
    demo: mockDemo,
    isLoading: false,
    login: mockLogin,
    logout: vi.fn(),
    refreshUser: vi.fn(),
  }),
}));

describe("LoginPage", () => {
  beforeEach(() => {
    mockLogin.mockReset();
    mockDemo = null;
  });

  it("renders Swedish login form and displays error on failed login", async () => {
    mockLogin.mockRejectedValueOnce(new ApiError(401, "Felaktig e-postadress eller lösenord."));

    renderWithProviders(<LoginPage />, { route: "/logga-in", path: "/logga-in" });

    expect(screen.getByText("LKSS Internwebb")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/E-postadress/i), {
      target: { value: "fel@lkss.test" },
    });
    fireEvent.change(screen.getByLabelText(/Lösenord/i), {
      target: { value: "fel-losen" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Logga in/i }));

    await waitFor(() => {
      expect(screen.getByText("Felaktig e-postadress eller lösenord.")).toBeInTheDocument();
    });
    expect(mockLogin).toHaveBeenCalledWith("fel@lkss.test", "fel-losen");
  });

  it("renders clickable demo accounts when DEMO_MODE is enabled", () => {
    mockDemo = {
      enabled: true,
      banner_text: "Demomiljö med syntetisk testdata",
      password_hint: "demo123",
      accounts: [
        {
          email: "sangare@lkss.test",
          label: "Aktiv sångare (T1)",
          role_summary: "Obesvarade anmälningar",
        },
      ],
    };

    renderWithProviders(<LoginPage />, { route: "/logga-in", path: "/logga-in" });

    expect(screen.getByText("Testkonton (demoläge)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Aktiv sångare \(T1\)/i }));

    expect(screen.getByLabelText(/E-postadress/i)).toHaveValue("sangare@lkss.test");
    expect(screen.getByLabelText(/Lösenord/i)).toHaveValue("demo123");
  });
});
