import React, { useState } from "react";
import {
  AdminPanelSettings,
  Badge as BadgeIcon,
  CalendarMonth,
  DarkMode,
  Groups,
  Home,
  Key,
  LightMode,
  Logout,
  Menu as MenuIcon,
  Person,
  PhotoLibrary,
  SettingsBrightness,
} from "@mui/icons-material";
import {
  Alert,
  AppBar,
  Avatar,
  Badge,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  Drawer,
  IconButton,
  List,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Menu,
  MenuItem,
  Stack,
  TextField,
  Toolbar,
  Tooltip,
  Typography,
} from "@mui/material";
import { NavLink, Outlet, useNavigate } from "react-router";

import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useNotification } from "../context/NotificationContext";
import { useThemeMode } from "../context/ThemeModeContext";

const DRAWER_WIDTH = 248;

export const AppShell: React.FC = () => {
  const { user, demo, logout } = useAuth();
  const { mode, resolvedMode, setMode } = useThemeMode();
  const { notify } = useNotification();
  const navigate = useNavigate();

  const [mobileOpen, setMobileOpen] = useState(false);
  const [menuAnchor, setMenuAnchor] = useState<HTMLElement | null>(null);
  const [themeAnchor, setThemeAnchor] = useState<HTMLElement | null>(null);
  const [pwOpen, setPwOpen] = useState(false);
  const [pwForm, setPwForm] = useState({ old_password: "", new_password1: "", new_password2: "" });
  const [pwSaving, setPwSaving] = useState(false);

  const navItems = [
    {
      label: "Startsida",
      to: "/",
      icon: (
        <Badge badgeContent={user?.pending_count ?? 0} color="secondary" max={99}>
          <Home />
        </Badge>
      ),
      end: true,
    },
    { label: "Kalendarium", to: "/kalender", icon: <CalendarMonth /> },
    { label: "Matrikel", to: "/matrikel", icon: <Groups /> },
    { label: "Poster", to: "/poster", icon: <BadgeIcon /> },
    { label: "Fotogalleri", to: "/fotogalleri", icon: <PhotoLibrary /> },
    { label: "Min profil", to: `/medlemmar/${user?.id ?? ""}`, icon: <Person /> },
  ];

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwSaving(true);
    try {
      await apiRequest("/api/auth/password-change", {
        method: "POST",
        body: JSON.stringify(pwForm),
      });
      notify("Lösenordet har uppdaterats.");
      setPwOpen(false);
      setPwForm({ old_password: "", new_password1: "", new_password2: "" });
    } catch (err) {
      notify(err instanceof ApiError ? err.message : "Kunde inte byta lösenord.", "error");
    } finally {
      setPwSaving(false);
    }
  };

  const drawerContent = (
    <Box sx={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <Box
        sx={{
          px: 2.5,
          py: 2,
          bgcolor: "#132238",
          color: "#fdfcf9",
          borderBottom: "2px solid #b88c2e",
          display: "flex",
          alignItems: "center",
          gap: 1.5,
        }}
      >
        <Box
          component="img"
          src="/static/images/lkss_logo_white.png"
          alt="LKSS"
          sx={{ height: 32, width: "auto" }}
        />
        <Box>
          <Typography
            variant="subtitle1"
            sx={{ fontFamily: '"Fraunces", Georgia, serif', fontWeight: 700, lineHeight: 1.1 }}
          >
            LKSS Internwebb
          </Typography>
          <Typography variant="caption" sx={{ color: "#e3bf66" }}>
            internt.lkss.se
          </Typography>
        </Box>
      </Box>

      <List sx={{ px: 1.5, py: 2, flex: 1 }}>
        {navItems.map((item) => (
          <ListItemButton
            key={item.to}
            component={NavLink}
            to={item.to}
            end={item.end}
            onClick={() => setMobileOpen(false)}
            sx={{
              borderRadius: 2.5,
              mb: 0.5,
              "&.active": {
                bgcolor: "primary.main",
                color: "primary.contrastText",
                "& .MuiListItemIcon-root": { color: "primary.contrastText" },
              },
            }}
          >
            <ListItemIcon sx={{ minWidth: 40 }}>{item.icon}</ListItemIcon>
            <ListItemText
              primary={item.label}
              slotProps={{ primary: { sx: { fontSize: 14, fontWeight: 600 } } }}
            />
          </ListItemButton>
        ))}
      </List>

      {user?.permissions.is_superuser && (
        <>
          <Divider />
          <List sx={{ px: 1.5, py: 1 }}>
            <ListItemButton
              component="a"
              href="/admin/"
              sx={{ borderRadius: 2.5 }}
            >
              <ListItemIcon sx={{ minWidth: 40 }}>
                <AdminPanelSettings fontSize="small" />
              </ListItemIcon>
              <ListItemText
                primary="Django Admin"
                slotProps={{ primary: { sx: { fontSize: 13, fontWeight: 500 } } }}
              />
            </ListItemButton>
          </List>
        </>
      )}
    </Box>
  );

  return (
    <Box sx={{ display: "flex", minHeight: "100vh", bgcolor: "background.default" }}>
      <AppBar
        position="fixed"
        elevation={1}
        sx={{
          width: { md: `calc(100% - ${DRAWER_WIDTH}px)` },
          ml: { md: `${DRAWER_WIDTH}px` },
          bgcolor: "#132238",
          color: "#fdfcf9",
          borderBottom: "2px solid #b88c2e",
        }}
      >
        <Toolbar sx={{ justifyContent: "space-between" }}>
          <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
            <IconButton
              color="inherit"
              edge="start"
              onClick={() => setMobileOpen(true)}
              sx={{ display: { md: "none" } }}
              aria-label="Öppna meny"
            >
              <MenuIcon />
            </IconButton>
            <Typography
              variant="subtitle1"
              sx={{
                display: { md: "none" },
                fontFamily: '"Fraunces", Georgia, serif',
                fontWeight: 700,
              }}
            >
              LKSS Internwebb
            </Typography>
          </Stack>

          <Stack direction="row" spacing={1.5} sx={{ alignItems: "center" }}>
            <Tooltip title="Färgtema (Ljust / Mörkt / System)">
              <IconButton
                color="inherit"
                onClick={(e) => setThemeAnchor(e.currentTarget)}
                aria-label="Växla tema"
              >
                {mode === "system" ? (
                  <SettingsBrightness />
                ) : resolvedMode === "dark" ? (
                  <LightMode sx={{ color: "#e3bf66" }} />
                ) : (
                  <DarkMode />
                )}
              </IconButton>
            </Tooltip>

            <Menu
              anchorEl={themeAnchor}
              open={Boolean(themeAnchor)}
              onClose={() => setThemeAnchor(null)}
            >
              <MenuItem
                selected={mode === "light"}
                onClick={() => {
                  setMode("light");
                  setThemeAnchor(null);
                }}
              >
                <ListItemIcon>
                  <LightMode fontSize="small" />
                </ListItemIcon>
                Ljust läge
              </MenuItem>
              <MenuItem
                selected={mode === "dark"}
                onClick={() => {
                  setMode("dark");
                  setThemeAnchor(null);
                }}
              >
                <ListItemIcon>
                  <DarkMode fontSize="small" />
                </ListItemIcon>
                Mörkt läge
              </MenuItem>
              <MenuItem
                selected={mode === "system"}
                onClick={() => {
                  setMode("system");
                  setThemeAnchor(null);
                }}
              >
                <ListItemIcon>
                  <SettingsBrightness fontSize="small" />
                </ListItemIcon>
                Följ systemet
              </MenuItem>
            </Menu>

            <Button
              color="inherit"
              onClick={(e) => setMenuAnchor(e.currentTarget)}
              startIcon={
                <Avatar
                  src={user?.photo_url || undefined}
                  alt=""
                  sx={{
                    width: 28,
                    height: 28,
                    fontSize: 12,
                    bgcolor: "#d4aa48",
                    color: "#0e121a",
                  }}
                >
                  {user?.first_name?.[0]}
                  {user?.last_name?.[0]}
                </Avatar>
              }
              sx={{ borderRadius: 9999, px: 1.5 }}
            >
              <Box component="span" sx={{ display: { xs: "none", sm: "inline" } }}>
                {user?.full_name}
              </Box>
            </Button>

            <Menu
              anchorEl={menuAnchor}
              open={Boolean(menuAnchor)}
              onClose={() => setMenuAnchor(null)}
            >
              <MenuItem
                onClick={() => {
                  setMenuAnchor(null);
                  navigate(`/medlemmar/${user?.id}`);
                }}
              >
                <ListItemIcon>
                  <Person fontSize="small" />
                </ListItemIcon>
                Min profil
              </MenuItem>
              <MenuItem
                onClick={() => {
                  setMenuAnchor(null);
                  setPwOpen(true);
                }}
              >
                <ListItemIcon>
                  <Key fontSize="small" />
                </ListItemIcon>
                Byt lösenord
              </MenuItem>
              <Divider />
              <MenuItem
                onClick={async () => {
                  setMenuAnchor(null);
                  await logout();
                  navigate("/logga-in");
                }}
              >
                <ListItemIcon>
                  <Logout fontSize="small" />
                </ListItemIcon>
                Logga ut
              </MenuItem>
            </Menu>
          </Stack>
        </Toolbar>
      </AppBar>

      <Box component="nav" sx={{ width: { md: DRAWER_WIDTH }, flexShrink: { md: 0 } }}>
        <Drawer
          variant="temporary"
          open={mobileOpen}
          onClose={() => setMobileOpen(false)}
          sx={{
            display: { xs: "block", md: "none" },
            "& .MuiDrawer-paper": { width: DRAWER_WIDTH, boxSizing: "border-box" },
          }}
        >
          {drawerContent}
        </Drawer>
        <Drawer
          variant="permanent"
          open
          sx={{
            display: { xs: "none", md: "block" },
            "& .MuiDrawer-paper": { width: DRAWER_WIDTH, boxSizing: "border-box" },
          }}
        >
          {drawerContent}
        </Drawer>
      </Box>

      <Box
        component="main"
        sx={{
          flexGrow: 1,
          minWidth: 0,
          overflowX: "hidden",
          p: { xs: 2, sm: 3 },
          width: { xs: "100%", md: `calc(100% - ${DRAWER_WIDTH}px)` },
          mt: 8,
        }}
      >
        <Box sx={{ maxWidth: 1160, mx: "auto" }}>
          {demo?.enabled && (
            <Alert severity="info" variant="outlined" sx={{ mb: 2 }}>
              {demo.banner_text}
            </Alert>
          )}
          <Outlet />
        </Box>
      </Box>

      <Dialog open={pwOpen} onClose={() => setPwOpen(false)} maxWidth="xs" fullWidth>
        <form onSubmit={handlePasswordChange}>
          <DialogTitle>Byt lösenord</DialogTitle>
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <TextField
                label="Nuvarande lösenord"
                type="password"
                required
                fullWidth
                value={pwForm.old_password}
                onChange={(e) => setPwForm({ ...pwForm, old_password: e.target.value })}
              />
              <TextField
                label="Nytt lösenord"
                type="password"
                required
                fullWidth
                value={pwForm.new_password1}
                onChange={(e) => setPwForm({ ...pwForm, new_password1: e.target.value })}
              />
              <TextField
                label="Upprepa nytt lösenord"
                type="password"
                required
                fullWidth
                value={pwForm.new_password2}
                onChange={(e) => setPwForm({ ...pwForm, new_password2: e.target.value })}
              />
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setPwOpen(false)}>Avbryt</Button>
            <Button type="submit" variant="contained" disabled={pwSaving}>
              Spara
            </Button>
          </DialogActions>
        </form>
      </Dialog>
    </Box>
  );
};
