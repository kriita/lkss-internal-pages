import React, { Suspense, lazy } from "react";
import { Box, CircularProgress } from "@mui/material";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router";

import { AuthProvider, useAuth } from "./context/AuthContext";
import { NotificationProvider } from "./context/NotificationContext";
import { ThemeModeProvider } from "./context/ThemeModeContext";
import { AppShell } from "./layout/AppShell";

const LoginPage = lazy(() =>
  import("./pages/LoginPage").then((m) => ({ default: m.LoginPage }))
);
const HomePage = lazy(() =>
  import("./pages/HomePage").then((m) => ({ default: m.HomePage }))
);
const CalendarPage = lazy(() =>
  import("./pages/CalendarPage").then((m) => ({ default: m.CalendarPage }))
);
const EventDetailPage = lazy(() =>
  import("./pages/EventDetailPage").then((m) => ({ default: m.EventDetailPage }))
);
const DirectoryPage = lazy(() =>
  import("./pages/DirectoryPage").then((m) => ({ default: m.DirectoryPage }))
);
const ProfilePage = lazy(() =>
  import("./pages/ProfilePage").then((m) => ({ default: m.ProfilePage }))
);
const PositionsPage = lazy(() =>
  import("./pages/PositionsPage").then((m) => ({ default: m.PositionsPage }))
);
const GalleryPage = lazy(() =>
  import("./pages/GalleryPage").then((m) => ({ default: m.GalleryPage }))
);
const AlbumDetailPage = lazy(() =>
  import("./pages/AlbumDetailPage").then((m) => ({ default: m.AlbumDetailPage }))
);

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

const FullPageSpinner: React.FC = () => (
  <Box sx={{ minHeight: "60vh", display: "flex", alignItems: "center", justifyContent: "center" }}>
    <CircularProgress />
  </Box>
);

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

export const App: React.FC = () => {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeModeProvider>
        <NotificationProvider>
          <AuthProvider>
            <BrowserRouter>
              <Suspense fallback={<FullPageSpinner />}>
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
              </Suspense>
            </BrowserRouter>
          </AuthProvider>
        </NotificationProvider>
      </ThemeModeProvider>
    </QueryClientProvider>
  );
};
