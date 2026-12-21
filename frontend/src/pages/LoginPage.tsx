import React, { useState } from "react";
import { Login as LoginIcon } from "@mui/icons-material";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  Link,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { useLocation, useNavigate } from "react-router";

import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useNotification } from "../context/NotificationContext";

export const LoginPage: React.FC = () => {
  const { login, demo } = useAuth();
  const { notify } = useNotification();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const [resetOpen, setResetOpen] = useState(false);
  const [resetEmail, setResetEmail] = useState("");
  const [resetSending, setResetSending] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(email, password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Inloggningen misslyckades.");
    } finally {
      setLoading(false);
    }
  };

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setResetSending(true);
    try {
      const res = await apiRequest<{ detail: string }>("/api/auth/password-reset", {
        method: "POST",
        body: JSON.stringify({ email: resetEmail }),
      });
      notify(res.detail, "info");
      setResetOpen(false);
      setResetEmail("");
    } catch (err) {
      notify(err instanceof ApiError ? err.message : "Kunde inte skicka länk.", "error");
    } finally {
      setResetSending(false);
    }
  };

  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        p: 2,
        bgcolor: "background.default",
      }}
    >
      <Card sx={{ maxWidth: 420, width: "100%", overflow: "hidden" }} elevation={3}>
        <Box
          sx={{
            bgcolor: "#132238",
            color: "#fdfcf9",
            py: 3,
            px: 3,
            textAlign: "center",
            borderBottom: "2px solid #b88c2e",
          }}
        >
          <Box
            component="img"
            src="/static/images/lkss_logo_white.png"
            alt="LKSS"
            sx={{ height: 48, width: "auto", mx: "auto", mb: 1 }}
          />
          <Typography variant="h5" component="h1">
            LKSS Internwebb
          </Typography>
          <Typography variant="caption" sx={{ color: "#e3bf66" }}>
            Linköpings Studentsångares medlemsportal
          </Typography>
        </Box>

        <CardContent sx={{ p: 3 }}>
          <form onSubmit={handleSubmit}>
            <Stack spacing={2.5}>
              {error && <Alert severity="error">{error}</Alert>}
              <TextField
                label="E-postadress"
                type="email"
                required
                fullWidth
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
              <TextField
                label="Lösenord"
                type="password"
                required
                fullWidth
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <Button
                type="submit"
                variant="contained"
                size="large"
                fullWidth
                disabled={loading}
                startIcon={<LoginIcon />}
              >
                {loading ? "Loggar in..." : "Logga in"}
              </Button>
              <Box sx={{ textAlign: "center" }}>
                <Link
                  component="button"
                  type="button"
                  variant="body2"
                  onClick={() => setResetOpen(true)}
                >
                  Glömt / nytt lösenord?
                </Link>
              </Box>
              {demo?.enabled && demo.accounts.length > 0 && (
                <>
                  <Divider />
                  <Stack spacing={1.25}>
                    <Typography variant="subtitle2">Testkonton (demoläge)</Typography>
                    <Typography variant="caption" color="text.secondary">
                      {demo.banner_text}
                      {demo.password_hint ? ` Lösenord: ${demo.password_hint}` : ""}
                    </Typography>
                    <Stack spacing={1}>
                      {demo.accounts.map((acc) => (
                        <Button
                          key={acc.email}
                          type="button"
                          variant="outlined"
                          size="small"
                          onClick={() => {
                            setEmail(acc.email);
                            if (demo.password_hint) {
                              setPassword(demo.password_hint);
                            }
                          }}
                          sx={{
                            justifyContent: "flex-start",
                            textAlign: "left",
                            textTransform: "none",
                          }}
                        >
                          <Box>
                            <Typography variant="body2" sx={{ fontWeight: 600 }}>
                              {acc.label} — {acc.email}
                            </Typography>
                            <Typography variant="caption" color="text.secondary">
                              {acc.role_summary}
                            </Typography>
                          </Box>
                        </Button>
                      ))}
                    </Stack>
                  </Stack>
                </>
              )}
            </Stack>
          </form>
        </CardContent>
      </Card>

      <Dialog open={resetOpen} onClose={() => setResetOpen(false)} maxWidth="xs" fullWidth>
        <form onSubmit={handleReset}>
          <DialogTitle>Återställ lösenord</DialogTitle>
          <DialogContent>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              Fyll i din registrerade e-postadress så skickar vi en länk för att välja ett nytt
              lösenord.
            </Typography>
            <TextField
              label="E-postadress"
              type="email"
              required
              fullWidth
              value={resetEmail}
              onChange={(e) => setResetEmail(e.target.value)}
            />
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setResetOpen(false)}>Avbryt</Button>
            <Button type="submit" variant="contained" disabled={resetSending}>
              Skicka länk
            </Button>
          </DialogActions>
        </form>
      </Dialog>
    </Box>
  );
};
