import React, { useState } from "react";
import {
  Download,
  ExpandMore,
  GridView,
  Mail,
  PersonAdd,
  Search,
  ViewList,
} from "@mui/icons-material";
import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Avatar,
  Box,
  Button,
  Card,
  CardActionArea,
  CardContent,
  Checkbox,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  FormControlLabel,
  Grid,
  InputAdornment,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link as RouterLink, useNavigate } from "react-router";

import { apiRequest, ApiError } from "../api/client";
import type { DirectoryData, DirectoryMember, MemberProfile } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { useNotification } from "../context/NotificationContext";

export const DirectoryPage: React.FC = () => {
  const { user } = useAuth();
  const { notify } = useNotification();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [query, setQuery] = useState("");
  const [viewMode, setViewMode] = useState<"lista" | "portratt">("lista");
  const [createOpen, setCreateOpen] = useState(false);
  const [newMember, setNewMember] = useState({
    first_name: "",
    last_name: "",
    nickname: "",
    email: "",
    voice_part: "T1",
    membership_status: "active",
    start_term: "",
    binder_number: "",
    musicum_card_type: "none",
    musicum_card_number: "",
    receives_fracktuellt: true,
    is_active: true,
    member_group_ids: [] as number[],
  });

  const { data, isLoading } = useQuery<DirectoryData>({
    queryKey: ["members", query],
    queryFn: () => apiRequest<DirectoryData>(`/api/members/?q=${encodeURIComponent(query)}`),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<MemberProfile>("/api/members/", {
        method: "POST",
        body: JSON.stringify({
          ...newMember,
          email: newMember.email.trim() || null,
        }),
      }),
    onSuccess: async (created) => {
      notify(`${created.full_name} har lagts till i matrikeln.`);
      setCreateOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["members"] });
      navigate(`/medlemmar/${created.id}`);
    },
    onError: (err) => notify(err instanceof ApiError ? err.message : "Fel.", "error"),
  });

  const renderMemberList = (members: DirectoryMember[]) => {
    if (viewMode === "portratt") {
      return (
        <Grid container spacing={2} sx={{ p: 2 }}>
          {members.map((m) => (
            <Grid key={m.id} size={{ xs: 6, sm: 4, md: 3, lg: 2 }}>
              <Card variant="outlined" sx={{ height: "100%" }}>
                <CardActionArea
                  component={RouterLink}
                  to={`/medlemmar/${m.id}`}
                  sx={{ p: 1.5, textAlign: "center", height: "100%" }}
                >
                  <Avatar
                    src={m.photo_url || undefined}
                    alt=""
                    sx={{ width: 76, height: 76, mx: "auto", mb: 1, fontSize: 22 }}
                  >
                    {m.first_name[0]}
                    {m.last_name[0]}
                  </Avatar>
                  <Typography variant="subtitle2" noWrap>
                    {m.full_name}
                  </Typography>
                  <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
                    {m.voice_part || m.membership_status_display}
                  </Typography>
                </CardActionArea>
              </Card>
            </Grid>
          ))}
        </Grid>
      );
    }

    return (
      <TableContainer sx={{ overflowX: "auto" }}>
        <Table size="small">
          <TableHead>
          <TableRow>
            <TableCell>Namn</TableCell>
            <TableCell>Stämma</TableCell>
            <TableCell>Telefon</TableCell>
            <TableCell>E-post</TableCell>
            <TableCell align="right">Profil</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {members.map((m) => (
            <TableRow key={m.id} hover>
              <TableCell>
                <Stack useFlexGap sx={{ alignItems: "center", flexWrap: "wrap" }} direction="row" spacing={1.5}>
                  <Avatar src={m.photo_url || undefined} alt="" sx={{ width: 30, height: 30, fontSize: 12 }}>
                    {m.first_name[0]}
                    {m.last_name[0]}
                  </Avatar>
                  <Box>
                    <Typography
                      component={RouterLink}
                      to={`/medlemmar/${m.id}`}
                      variant="body2"
                      sx={{ color: "text.primary", textDecoration: "none", fontWeight: 600 }}
                    >
                      {m.full_name}
                    </Typography>
                    {m.nickname && (
                      <Typography variant="caption" color="text.secondary" sx={{ ml: 0.75 }}>
                        "{m.nickname}"
                      </Typography>
                    )}
                    {m.is_deceased && (
                      <Chip size="small" label="†" sx={{ ml: 0.75, height: 18, fontSize: 10 }} />
                    )}
                  </Box>
                </Stack>
              </TableCell>
              <TableCell>
                {m.voice_part ? <Chip size="small" label={m.voice_part} /> : "—"}
              </TableCell>
              <TableCell>{m.phone_mobile || "—"}</TableCell>
              <TableCell>{m.email || "—"}</TableCell>
              <TableCell align="right">
                <Button component={RouterLink} to={`/medlemmar/${m.id}`} size="small">
                  Visa →
                </Button>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      </TableContainer>
    );
  };

  return (
    <Stack spacing={3}>
      <Card>
        <CardContent>
          <Stack sx={{ alignItems: { xs: "flex-start", sm: "center" }, justifyContent: "space-between" }}
            direction={{ xs: "column", sm: "row" }}

            spacing={2}
          >
            <Box>
              <Typography variant="h4">Matrikel</Typography>
              <Typography variant="body2" color="text.secondary">
                Sök bland medlemmar, bläddra per stämma eller växla till porträttgalleri.
              </Typography>
            </Box>
            {data && (
              <Stack useFlexGap sx={{ flexWrap: "wrap" }} direction="row" spacing={1}>
                <Chip size="small" color="primary" label={`Kören: ${data.stats.koren_count}`} />
                <Chip size="small" label={`T1: ${data.stats.voice_counts.T1 ?? 0}`} />
                <Chip size="small" label={`T2: ${data.stats.voice_counts.T2 ?? 0}`} />
                <Chip size="small" label={`B1: ${data.stats.voice_counts.B1 ?? 0}`} />
                <Chip size="small" label={`B2: ${data.stats.voice_counts.B2 ?? 0}`} />
                <Chip size="small" color="success" label={`Aktiva: ${data.stats.aktiva_count}`} />
              </Stack>
            )}
          </Stack>

          <Stack
            direction={{ xs: "column", sm: "row" }}
            spacing={1.5}

            sx={{ mt: 2.5, alignItems: { sm: "center" }, justifyContent: "space-between" }}
          >
            <TextField slotProps={{ input: {
                startAdornment: (
                  <InputAdornment position="start">
                    <Search fontSize="small" />
                  </InputAdornment>
                ),
              } }}
              fullWidth
              size="small"
              placeholder="Sök namn, smeknamn, e-post, stämma eller färdighet..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />

            <ToggleButtonGroup
              size="small"
              exclusive
              value={viewMode}
              onChange={(_, val) => {
                if (val) setViewMode(val);
              }}
              sx={{ flexShrink: 0 }}
            >
              <ToggleButton value="lista">
                <ViewList fontSize="small" sx={{ mr: 0.5 }} />
                Lista
              </ToggleButton>
              <ToggleButton value="portratt">
                <GridView fontSize="small" sx={{ mr: 0.5 }} />
                Porträtt
              </ToggleButton>
            </ToggleButtonGroup>
          </Stack>

          {user?.permissions.can_manage_members && (
            <Stack useFlexGap
              direction="row"
              spacing={1}
              sx={{ mt: 2, pt: 2, borderTop: 1, borderColor: "divider", flexWrap: "wrap" }}
            >
              <Button
                size="small"
                variant="contained"
                startIcon={<PersonAdd />}
                onClick={() => setCreateOpen(true)}
              >
                Ny medlem
              </Button>
              <Button
                size="small"
                variant="outlined"
                component="a"
                href="/matrikel/export/csv/"
                startIcon={<Download />}
              >
                Exportera CSV
              </Button>
              <Button
                size="small"
                variant="outlined"
                component="a"
                href="/matrikel/export/google-groups/"
                startIcon={<Mail />}
              >
                Google Groups-CSV
              </Button>
            </Stack>
          )}
        </CardContent>
      </Card>

      {isLoading || !data ? (
        <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
          <CircularProgress />
        </Box>
      ) : data.search_results !== null ? (
        <Card>
          <Box sx={{ px: 2.5, py: 1.5, borderBottom: 1, borderColor: "divider" }}>
            <Typography variant="subtitle2">
              Sökresultat för "{query}" ({data.search_results.length})
            </Typography>
          </Box>
          {renderMemberList(data.search_results)}
        </Card>
      ) : (
        <Stack spacing={1.5}>
          {data.sections.map((section) => (
            <Accordion
              key={section.title}
              defaultExpanded={section.default_open}
              slotProps={{ transition: { unmountOnExit: true } }}
            >
              <AccordionSummary expandIcon={<ExpandMore />}>
                <Stack useFlexGap sx={{ alignItems: "center", flexWrap: "wrap" }} direction="row" spacing={1.5}>
                  <Typography sx={{ fontWeight: 600 }}>{section.title}</Typography>
                  <Chip size="small" label={section.count} />
                  {section.email_address && (
                    <Chip size="small" variant="outlined" label={section.email_address} />
                  )}
                </Stack>
              </AccordionSummary>
              <AccordionDetails sx={{ p: 0 }}>{renderMemberList(section.members)}</AccordionDetails>
            </Accordion>
          ))}
        </Stack>
      )}

      {/* + Ny medlem Dialog */}
      <Dialog open={createOpen} onClose={() => setCreateOpen(false)} maxWidth="sm" fullWidth>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate();
          }}
        >
          <DialogTitle>Lägg till ny medlem</DialogTitle>
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <TextField
                  label="Förnamn"
                  required
                  fullWidth
                  value={newMember.first_name}
                  onChange={(e) => setNewMember({ ...newMember, first_name: e.target.value })}
                />
                <TextField
                  label="Efternamn"
                  required
                  fullWidth
                  value={newMember.last_name}
                  onChange={(e) => setNewMember({ ...newMember, last_name: e.target.value })}
                />
              </Stack>
              <TextField
                label="E-postadress"
                type="email"
                fullWidth
                value={newMember.email}
                onChange={(e) => setNewMember({ ...newMember, email: e.target.value })}
              />
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <FormControl fullWidth>
                  <InputLabel>Stämma</InputLabel>
                  <Select
                    label="Stämma"
                    value={newMember.voice_part}
                    onChange={(e) => setNewMember({ ...newMember, voice_part: e.target.value })}
                  >
                    {["T1", "T2", "B1", "B2", "DIR", ""].map((vp) => (
                      <MenuItem key={vp || "none"} value={vp}>
                        {vp || "Ingen"}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
                <FormControl fullWidth>
                  <InputLabel>Körstatus</InputLabel>
                  <Select
                    label="Körstatus"
                    value={newMember.membership_status}
                    onChange={(e) =>
                      setNewMember({ ...newMember, membership_status: e.target.value })
                    }
                  >
                    <MenuItem value="active">Aktiv</MenuItem>
                    <MenuItem value="on_leave">Tjänstledig</MenuItem>
                    <MenuItem value="alumnus">Gamling</MenuItem>
                    <MenuItem value="honorary">Hedersmedlem</MenuItem>
                    <MenuItem value="friend">Vän / Ej medlem</MenuItem>
                  </Select>
                </FormControl>
              </Stack>
              <FormControlLabel
                control={
                  <Checkbox
                    checked={newMember.is_active}
                    onChange={(e) => setNewMember({ ...newMember, is_active: e.target.checked })}
                  />
                }
                label="Aktivt inloggningskonto"
              />
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setCreateOpen(false)}>Avbryt</Button>
            <Button type="submit" variant="contained" disabled={createMutation.isPending}>
              Skapa medlem
            </Button>
          </DialogActions>
        </form>
      </Dialog>
    </Stack>
  );
};
