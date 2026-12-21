import React, { createContext, useContext } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";

import { apiRequest, ApiError } from "../api/client";
import type { CurrentUser, DemoConfig } from "../api/types";

interface AuthContextValue {
  user: CurrentUser | null;
  demo?: DemoConfig | null;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<CurrentUser>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const queryClient = useQueryClient();

  const { data: user = null, isLoading } = useQuery<CurrentUser | null>({
    queryKey: ["auth", "me"],
    queryFn: async () => {
      try {
        return await apiRequest<CurrentUser>("/api/auth/me");
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          return null;
        }
        throw err;
      }
    },
    retry: false,
    staleTime: 60_000,
  });

  const { data: demo = null } = useQuery<DemoConfig | null>({
    queryKey: ["auth", "demo"],
    queryFn: async () => {
      try {
        return await apiRequest<DemoConfig>("/api/auth/demo");
      } catch {
        return null;
      }
    },
    retry: false,
    staleTime: Infinity,
  });

  const login = async (email: string, password: string): Promise<CurrentUser> => {
    const loggedIn = await apiRequest<CurrentUser>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    queryClient.setQueryData(["auth", "me"], loggedIn);
    return loggedIn;
  };

  const logout = async (): Promise<void> => {
    await apiRequest("/api/auth/logout", { method: "POST" });
    queryClient.setQueryData(["auth", "me"], null);
    queryClient.clear();
  };

  const refreshUser = async (): Promise<void> => {
    await queryClient.invalidateQueries({ queryKey: ["auth", "me"] });
  };

  return (
    <AuthContext.Provider value={{ user, demo, isLoading, login, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
