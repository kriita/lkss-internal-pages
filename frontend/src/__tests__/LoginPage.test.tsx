import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import { LoginPage } from "../pages/LoginPage";
import { renderWithProviders } from "./testUtils";

const mockLogin = vi.fn();

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: null,
    isLoading: false,
    login: mockLogin,
    logout: vi.fn(),
    refreshUser: vi.fn(),
  }),
}));

describe("LoginPage", () => {
  beforeEach(() => {
    mockLogin.mockReset();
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
});
