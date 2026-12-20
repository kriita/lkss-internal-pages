import React from "react";
import { Box, CircularProgress } from "@mui/material";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";

import { AuthProvider, useAuth } from "./context/AuthContext";
import { NotificationProvider } from "./context/NotificationContext";
import { ThemeModeProvider } from "./context/ThemeModeContext";
import { AppShell } from "./layout/AppShell";
import { AlbumDetailPage } from "./pages/AlbumDetailPage";
import { CalendarPage } from "./pages/CalendarPage";
import { DirectoryPage } from "./pages/DirectoryPage";
import { EventDetailPage } from "./pages/EventDetailPage";
import { GalleryPage } from "./pages/GalleryPage";
import { HomePage } from "./pages/HomePage";
import { LoginPage } from "./pages/LoginPage";
import { PositionsPage } from "./pages/PositionsPage";
import { ProfilePage } from "./pages/ProfilePage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

const RequireAuth: React.FC<{ children: React.ReactElement }> = ({ children }) => {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <Box sx={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center" }}>
        <CircularProgress />
      </Box>
    );
  }
  if (!user) {
    return <Navigate to="/logga-in" state={{ from: location.pathname }} replace />;
  }
  return children;
};

export const App: React.FC = () => (
  <QueryClientProvider client={queryClient}>
    <ThemeModeProvider>
      <NotificationProvider>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/logga-in" element={<LoginPage />} />
              <Route
                element={
                  <RequireAuth>
                    <AppShell />
                  </RequireAuth>
                }
              >
                <Route path="/" element={<HomePage />} />
                <Route path="/kalender" element={<CalendarPage />} />
                <Route path="/kalender/:id" element={<EventDetailPage />} />
                <Route path="/matrikel" element={<DirectoryPage />} />
                <Route path="/medlemmar/:id" element={<ProfilePage />} />
                <Route path="/poster" element={<PositionsPage />} />
                <Route path="/fotogalleri" element={<GalleryPage />} />
                <Route path="/fotogalleri/:id" element={<AlbumDetailPage />} />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </NotificationProvider>
    </ThemeModeProvider>
  </QueryClientProvider>
);
