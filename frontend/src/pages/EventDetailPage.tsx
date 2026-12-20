import React, { useState } from "react";
import {
  Add,
  ArrowBack,
  CheckCircle,
  Delete,
  Download,
  FlightTakeoff,
  LocationOn,
  MusicNote,
  Schedule,
} from "@mui/icons-material";
import {
  Alert,
  Avatar,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Divider,
  FormControl,
  Grid,
  IconButton,
  InputLabel,
  LinearProgress,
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
import { Link as RouterLink, useNavigate, useParams } from "react-router";

import { apiRequest, ApiError } from "../api/client";
import type { EventDetail } from "../api/types";
import { EventTypeChip } from "../components/EventTypeChip";
import { useAuth } from "../context/AuthContext";
import { useNotification } from "../context/NotificationContext";

export const EventDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const { user, refreshUser } = useAuth();
  const { notify } = useNotification();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [rsvpStatus, setRsvpStatus] = useState<string>("");
  const [rsvpComment, setRsvpComment] = useState<string>("");
  const [newSlotPart, setNewSlotPart] = useState("T1");
  const [newSlotNote, setNewSlotNote] = useState("");

  const { data: event, isLoading } = useQuery<EventDetail>({
    queryKey: ["event", id],
    queryFn: () => apiRequest<EventDetail>(`/api/events/${id}`),
  });

  const claimMutation = useMutation({
    mutationFn: (slotId: number) =>
      apiRequest(`/api/events/slots/${slotId}/claim`, { method: "POST" }),
    onSuccess: async () => {
      notify("Du är nu anmäld på stämplatsen.");
      await queryClient.invalidateQueries({ queryKey: ["event", id] });
      await queryClient.invalidateQueries({ queryKey: ["events"] });
      await queryClient.invalidateQueries({ queryKey: ["home"] });
    },
    onError: (err) => notify(err instanceof ApiError ? err.message : "Kunde inte anmäla.", "error"),
  });

  const unclaimMutation = useMutation({
    mutationFn: (slotId: number) =>
      apiRequest(`/api/events/slots/${slotId}/unclaim`, { method: "POST" }),
    onSuccess: async () => {
      notify("Platsen har avanmälts.");
      await queryClient.invalidateQueries({ queryKey: ["event", id] });
      await queryClient.invalidateQueries({ queryKey: ["events"] });
    },
  });

  const addSlotMutation = useMutation({
    mutationFn: () =>
      apiRequest(`/api/events/${id}/slots`, {
        method: "POST",
        body: JSON.stringify({ voice_part: newSlotPart, note: newSlotNote }),
      }),
    onSuccess: async () => {
      notify("Ny stämplats tillagd.");
      setNewSlotNote("");
      await queryClient.invalidateQueries({ queryKey: ["event", id] });
    },
  });

  const deleteSlotMutation = useMutation({
    mutationFn: (slotId: number) =>
      apiRequest(`/api/events/slots/${slotId}`, { method: "DELETE" }),
    onSuccess: async () => {
      notify("Stämplatsen togs bort.");
      await queryClient.invalidateQueries({ queryKey: ["event", id] });
    },
  });

  const rsvpMutation = useMutation({
    mutationFn: ({ reglistId, status, comment }: { reglistId: number; status: string; comment: string }) =>
      apiRequest(`/api/events/reglists/${reglistId}/rsvp`, {
        method: "POST",
        body: JSON.stringify({ status, comment }),
      }),
    onSuccess: async () => {
      notify("Ditt svar är sparat.");
      await queryClient.invalidateQueries({ queryKey: ["event", id] });
      await queryClient.invalidateQueries({ queryKey: ["home"] });
      await refreshUser();
    },
    onError: (err) => notify(err instanceof ApiError ? err.message : "Fel vid svar.", "error"),
  });

  const subMutation = useMutation({
    mutationFn: ({ reglistId, memberId }: { reglistId: number; memberId: number }) =>
      apiRequest(`/api/events/reglists/${reglistId}/substitute/${memberId}`, { method: "POST" }),
    onSuccess: async () => {
      notify("Du har anmält dig som ersättare.");
      await queryClient.invalidateQueries({ queryKey: ["event", id] });
    },
    onError: (err) => notify(err instanceof ApiError ? err.message : "Fel.", "error"),
  });

  const deleteEventMutation = useMutation({
    mutationFn: () => apiRequest(`/api/events/${id}`, { method: "DELETE" }),
    onSuccess: async () => {
      notify("Händelsen har tagits bort.");
      await queryClient.invalidateQueries({ queryKey: ["events"] });
      navigate("/kalender");
    },
  });

  if (isLoading || !event) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 8 }}>
        <CircularProgress />
      </Box>
    );
  }

  const filledSlots = event.slots.filter((s) => s.member !== null).length;

  return (
    <Stack spacing={3}>
      <Stack sx={{ alignItems: "center", justifyContent: "space-between" }} direction="row">
        <Button component={RouterLink} to="/kalender" startIcon={<ArrowBack />} variant="outlined">
          Tillbaka till Kalendarium
        </Button>
        {user?.permissions.can_manage_events && (
          <Button
            variant="outlined"
            color="error"
            startIcon={<Delete />}
            onClick={() => {
              if (window.confirm("Vill du ta bort händelsen?")) {
                deleteEventMutation.mutate();
              }
            }}
          >
            Ta bort
          </Button>
        )}
      </Stack>

      <Card>
        <CardContent>
          <Stack useFlexGap direction="row" spacing={1} sx={{ mb: 1.5, flexWrap: "wrap" }}>
            <EventTypeChip name={event.event_type.name} slug={event.event_type.slug} />
            {event.visibility === "groups" && (
              <Chip
                size="small"
                color="warning"
                label={`Begränsad: ${event.audience_group_names.join(", ")}`}
              />
            )}
            {event.tour_group && (
              <Chip
                size="small"
                color="success"
                icon={<FlightTakeoff />}
                label={`Resa/turné: ${event.tour_group.name}`}
              />
            )}
          </Stack>
          <Typography variant="h4" gutterBottom>
            {event.title}
          </Typography>
          <Stack useFlexGap direction="row" spacing={2} sx={{ color: "text.secondary", flexWrap: "wrap" }}>
            <Stack sx={{ alignItems: "center" }} direction="row" spacing={0.75}>
              <Schedule fontSize="small" color="secondary" />
              <Typography variant="body2">
                {new Date(event.start_at).toLocaleString("sv-SE", {
                  year: "numeric",
                  month: "2-digit",
                  day: "2-digit",
                  hour: "2-digit",
                  minute: "2-digit",
                })}{" "}
                –{" "}
                {new Date(event.end_at).toLocaleTimeString("sv-SE", {
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </Typography>
            </Stack>
            <Stack sx={{ alignItems: "center" }} direction="row" spacing={0.75}>
              <LocationOn fontSize="small" color="secondary" />
              <Typography variant="body2">{event.location || "—"}</Typography>
            </Stack>
          </Stack>
          {event.description && (
            <Typography variant="body1" sx={{ mt: 2, pt: 2, borderTop: 1, borderColor: "divider", whiteSpace: "pre-line" }}>
              {event.description}
            </Typography>
          )}
        </CardContent>
      </Card>

      {/* VVP-style Voice Slots */}
      {(event.signup_mode === "slots" || event.slots.length > 0) && (
        <Card>
          <CardContent>
            <Stack useFlexGap sx={{ alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 1 }} direction="row">
              <Stack sx={{ alignItems: "center" }} direction="row" spacing={1}>
                <MusicNote color="secondary" />
                <Typography variant="h6">Stämplatser</Typography>
                <Chip size="small" label={`${filledSlots}/${event.slots.length}`} />
              </Stack>
              <Typography variant="caption" color="text.secondary">
                Du kan anmäla dig i din egen stämma ({user?.voice_part || "okänd"}).
              </Typography>
            </Stack>
            {event.slots.length > 0 && (
              <LinearProgress
                variant="determinate"
                value={(filledSlots / event.slots.length) * 100}
                sx={{ mt: 1.5, mb: 2.5, height: 6, borderRadius: 3 }}
              />
            )}

            <Grid container spacing={1.5}>
              {event.slots.map((slot) => (
                <Grid key={slot.id} size={{ xs: 12, sm: 6, md: 4 }}>
                  <Box
                    sx={{
                      p: 1.5,
                      borderRadius: 2,
                      border: 1,
                      borderStyle: slot.member ? "solid" : "dashed",
                      borderColor: slot.member ? "divider" : "secondary.main",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 1,
                    }}
                  >
                    <Box sx={{ minWidth: 0 }}>
                      <Stack sx={{ alignItems: "center" }} direction="row" spacing={1}>
                        <Avatar
                          sx={{
                            width: 30,
                            height: 30,
                            fontSize: 11,
                            bgcolor: "primary.main",
                            color: "primary.contrastText",
                          }}
                        >
                          {slot.voice_part}
                        </Avatar>
                        {slot.member ? (
                          <Typography
                            component={RouterLink}
                            to={`/medlemmar/${slot.member.id}`}
                            variant="subtitle2"
                            noWrap
                            sx={{ color: "text.primary", textDecoration: "none" }}
                          >
                            {slot.member.full_name}
                          </Typography>
                        ) : (
                          <Typography variant="subtitle2" color="secondary.main">
                            Ledig plats
                          </Typography>
                        )}
                      </Stack>
                      {slot.is_substitute && slot.expected_member && (
                        <Chip
                          size="small"
                          color="secondary"
                          label={`(ersätter ${slot.expected_member.first_name})`}
                          sx={{ mt: 0.75, height: 20, fontSize: 11 }}
                        />
                      )}
                    </Box>

                    <Stack sx={{ alignItems: "center" }} direction="row" spacing={0.5}>
                      {slot.can_claim ? (
                        <Button
                          size="small"
                          variant="contained"
                          color="secondary"
                          onClick={() => claimMutation.mutate(slot.id)}
                        >
                          Anmäl
                        </Button>
                      ) : slot.can_unclaim ? (
                        <Button
                          size="small"
                          variant="outlined"
                          onClick={() => unclaimMutation.mutate(slot.id)}
                        >
                          Avanmäl
                        </Button>
                      ) : null}
                      {user?.permissions.can_manage_events && (
                        <IconButton
                          size="small"
                          color="error"
                          onClick={() => deleteSlotMutation.mutate(slot.id)}
                        >
                          <Delete fontSize="small" />
                        </IconButton>
                      )}
                    </Stack>
                  </Box>
                </Grid>
              ))}
            </Grid>

            {user?.permissions.can_manage_events && (
              <Stack
                direction={{ xs: "column", sm: "row" }}
                spacing={1.5}
                sx={{ mt: 2.5, pt: 2, borderTop: 1, borderColor: "divider", alignItems: { sm: "center" } }}
              >
                <FormControl size="small" sx={{ minWidth: 120 }}>
                  <InputLabel>Stämma</InputLabel>
                  <Select
                    label="Stämma"
                    value={newSlotPart}
                    onChange={(e) => setNewSlotPart(e.target.value)}
                  >
                    {["T1", "T2", "B1", "B2", "DIR"].map((p) => (
                      <MenuItem key={p} value={p}>
                        {p}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
                <TextField
                  size="small"
                  label="Notering (valfritt)"
                  value={newSlotNote}
                  onChange={(e) => setNewSlotNote(e.target.value)}
                />
                <Button
                  variant="outlined"
                  startIcon={<Add />}
                  onClick={() => addSlotMutation.mutate()}
                >
                  Lägg till plats
                </Button>
              </Stack>
            )}
          </CardContent>
        </Card>
      )}

      {/* Reglists (RSVP) */}
      {event.reglists.map((rl) => {
        const activeStatus = rsvpStatus || rl.my_registration?.status || "";
        const activeComment = rsvpComment || rl.my_registration?.comment || "";
        return (
          <Card key={rl.id}>
            <CardContent>
              <Stack useFlexGap sx={{ alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 1 }} direction="row">
                <Box>
                  <Typography variant="h6">{rl.name}</Typography>
                  {rl.deadline && (
                    <Typography variant="caption" color={rl.deadline_passed ? "error" : "text.secondary"}>
                      Sista anmälningsdag:{" "}
                      {new Date(rl.deadline).toLocaleString("sv-SE", {
                        year: "numeric",
                        month: "2-digit",
                        day: "2-digit",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </Typography>
                  )}
                </Box>
                <Stack useFlexGap direction="row" spacing={1} sx={{ alignItems: "center", flexWrap: "wrap" }}>
                  {rl.can_manage && (
                    <Button
                      component="a"
                      href={`/kalender/reglist/${rl.id}/export/csv/`}
                      size="small"
                      variant="outlined"
                      startIcon={<Download />}
                    >
                      Exportera CSV
                    </Button>
                  )}
                  {rl.my_registration && rl.my_registration.status !== "pending" && (
                    <Chip
                      icon={<CheckCircle />}
                      label={`Ditt svar: ${rl.my_registration.status_display}`}
                      color={
                        rl.my_registration.status === "yes"
                          ? "success"
                          : rl.my_registration.status === "no"
                            ? "error"
                            : "warning"
                      }
                    />
                  )}
                </Stack>
              </Stack>

              {rl.can_rsvp ? (
                <Box sx={{ mt: 2, p: 2, borderRadius: 2, bgcolor: "action.hover" }}>
                  <Stack spacing={2}>
                    <ToggleButtonGroup
                      exclusive
                      size="small"
                      value={activeStatus === "pending" ? "" : activeStatus}
                      onChange={(_, val) => {
                        if (val) setRsvpStatus(val);
                      }}
                    >
                      <ToggleButton value="yes" color="success">
                        Anmäl (Kommer)
                      </ToggleButton>
                      <ToggleButton value="maybe" color="warning">
                        Kanske
                      </ToggleButton>
                      <ToggleButton value="no" color="error">
                        Avanmäl (Kan inte)
                      </ToggleButton>
                    </ToggleButtonGroup>
                    <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5}>
                      <TextField
                        size="small"
                        fullWidth
                        placeholder={`${rl.comment_label} (valfritt)`}
                        value={activeComment}
                        onChange={(e) => setRsvpComment(e.target.value)}
                      />
                      <Button
                        variant="contained"
                        disabled={!activeStatus || activeStatus === "pending" || rsvpMutation.isPending}
                        onClick={() =>
                          rsvpMutation.mutate({
                            reglistId: rl.id,
                            status: activeStatus,
                            comment: activeComment,
                          })
                        }
                      >
                        Spara svar
                      </Button>
                    </Stack>
                  </Stack>
                </Box>
              ) : (
                <Alert severity="warning" sx={{ mt: 2 }}>
                  Sista anmälningsdag har passerat.
                </Alert>
              )}

              <TableContainer sx={{ mt: 3, overflowX: "auto" }}>
                <Table size="small">
                  <TableHead>
                  <TableRow>
                    <TableCell>Stämma</TableCell>
                    <TableCell align="right">Anmäld</TableCell>
                    <TableCell align="right">Kanske</TableCell>
                    <TableCell align="right">Avanmäld</TableCell>
                    <TableCell align="right">Ej svarat</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {rl.voice_rows.map((vr) => (
                    <TableRow key={vr.code}>
                      <TableCell>{vr.label}</TableCell>
                      <TableCell align="right">{vr.yes}</TableCell>
                      <TableCell align="right">{vr.maybe}</TableCell>
                      <TableCell align="right">{vr.no}</TableCell>
                      <TableCell align="right">{vr.unanswered}</TableCell>
                    </TableRow>
                  ))}
                  <TableRow sx={{ fontWeight: 700, bgcolor: "action.hover" }}>
                    <TableCell>
                      <strong>Totalt</strong>
                    </TableCell>
                    <TableCell align="right">
                      <strong>{rl.totals.yes}</strong>
                    </TableCell>
                    <TableCell align="right">
                      <strong>{rl.totals.maybe}</strong>
                    </TableCell>
                    <TableCell align="right">
                      <strong>{rl.totals.no}</strong>
                    </TableCell>
                    <TableCell align="right">
                      <strong>{rl.totals.unanswered}</strong>
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
              </TableContainer>

              <Divider sx={{ my: 2.5 }} />

              <Grid container spacing={2}>
                <Grid size={{ xs: 12, md: 4 }}>
                  <Typography sx={{ fontWeight: 700 }} variant="overline" color="success.main">
                    Anmälda ({rl.yes_regs.length})
                  </Typography>
                  <Stack spacing={0.75} sx={{ mt: 1 }}>
                    {rl.yes_regs.map((r) => (
                      <Box key={r.id}>
                        <Typography
                          component={RouterLink}
                          to={`/medlemmar/${r.member.id}`}
                          variant="body2"
                          sx={{ color: "text.primary", textDecoration: "none", fontWeight: 500 }}
                        >
                          {r.member.full_name} ({r.voice_part_snapshot || r.member.voice_part})
                        </Typography>
                        {r.replacing_member && (
                          <Chip
                            size="small"
                            color="secondary"
                            label={`ersätter ${r.replacing_member.first_name}`}
                            sx={{ ml: 1, height: 18, fontSize: 10 }}
                          />
                        )}
                      </Box>
                    ))}
                  </Stack>
                </Grid>

                <Grid size={{ xs: 12, md: 4 }}>
                  <Typography sx={{ fontWeight: 700 }} variant="overline" color="warning.main">
                    Kanske ({rl.maybe_regs.length})
                  </Typography>
                  <Stack spacing={0.75} sx={{ mt: 1 }}>
                    {rl.maybe_regs.map((r) => (
                      <Typography key={r.id} variant="body2">
                        {r.member.full_name} ({r.voice_part_snapshot || r.member.voice_part})
                      </Typography>
                    ))}
                  </Stack>
                </Grid>

                <Grid size={{ xs: 12, md: 4 }}>
                  <Typography sx={{ fontWeight: 700 }} variant="overline" color="error.main">
                    Avanmälda ({rl.no_regs.length})
                  </Typography>
                  <Stack spacing={1} sx={{ mt: 1 }}>
                    {rl.no_regs.map((r) => (
                      <Stack useFlexGap sx={{ alignItems: "center", flexWrap: "wrap" }} key={r.id} direction="row" spacing={1}>
                        <Typography variant="body2">
                          {r.member.full_name} ({r.voice_part_snapshot || r.member.voice_part})
                        </Typography>
                        {user?.voice_part &&
                          user.voice_part === r.member.voice_part &&
                          r.member.id !== user.id &&
                          !rl.replaced_ids.includes(r.member.id) && (
                            <Button
                              size="small"
                              variant="outlined"
                              color="secondary"
                              onClick={() =>
                                subMutation.mutate({ reglistId: rl.id, memberId: r.member.id })
                              }
                            >
                              Hoppa in (ersätter {r.member.first_name})
                            </Button>
                          )}
                      </Stack>
                    ))}
                  </Stack>
                </Grid>
              </Grid>
            </CardContent>
          </Card>
        );
      })}
    </Stack>
  );
};
