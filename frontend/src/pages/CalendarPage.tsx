import React, { useMemo, useState } from "react";
import {
  Add,
  CalendarMonth,
  ChevronLeft,
  ChevronRight,
  Close,
  ContentCopy,
  OpenInNew,
  Refresh,
  RssFeed,
  ViewList,
} from "@mui/icons-material";
import {
  Box,
  Button,
  Card,
  CardContent,
  Checkbox,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  FormControlLabel,
  InputLabel,
  LinearProgress,
  MenuItem,
  Select,
  Stack,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link as RouterLink, useNavigate, useSearchParams } from "react-router";

import { apiRequest, ApiError } from "../api/client";
import type { CalendarPageData, EventDetail, EventListRow } from "../api/types";
import { EventTypeChip } from "../components/EventTypeChip";
import { useAuth } from "../context/AuthContext";
import { useNotification } from "../context/NotificationContext";

const SV_MONTHS = [
  "Januari",
  "Februari",
  "Mars",
  "April",
  "Maj",
  "Juni",
  "Juli",
  "Augusti",
  "September",
  "Oktober",
  "November",
  "December",
];
const SV_WEEKDAYS = ["Mån", "Tis", "Ons", "Tor", "Fre", "Lör", "Sön"];

function getIsoWeek(d: Date): number {
  const date = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
  const dayNum = date.getUTCDay() || 7;
  date.setUTCDate(date.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(date.getUTCFullYear(), 0, 1));
  return Math.ceil(((date.getTime() - yearStart.getTime()) / 86400000 + 1) / 7);
}

function toLocalInputValue(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export const CalendarPage: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const { notify } = useNotification();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();

  const today = new Date();
  const defaultYm = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}`;

  const viewMode = searchParams.get("vy") === "manad" ? "manad" : "lista";
  const period = searchParams.get("tid") === "tidigare" ? "tidigare" : "kommande";
  const typeSlug = searchParams.get("typ") ?? "";
  const onlyExpected = searchParams.get("forvantade") === "1";
  const onlyUnanswered = searchParams.get("obesvarade") === "1";
  const currentYm = searchParams.get("manad") || defaultYm;

  const [icalOpen, setIcalOpen] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [newForm, setNewForm] = useState({
    title: "",
    event_type_id: 0,
    start_at: toLocalInputValue(new Date(Date.now() + 86400000)),
    end_at: toLocalInputValue(new Date(Date.now() + 86400000 + 7200000)),
    is_all_day: false,
    location: "",
    description: "",
    visibility: "all_members",
    audience_group_ids: [] as number[],
    tour_group_id: "" as string | number,
    signup_mode: "none" as "none" | "rsvp" | "slots" | "external",
    external_signup_url: "",
    signup_deadline: "",
    signup_comment_label: "Kommentar",
    signup_target_group_ids: [] as number[],
    slots_t1: 2,
    slots_t2: 2,
    slots_b1: 2,
    slots_b2: 2,
    slots_dir: 0,
    slots_contract_group_id: "" as string | number,
  });

  const queryStr = useMemo(() => {
    const p = new URLSearchParams();
    p.set("tid", period);
    if (typeSlug) p.set("typ", typeSlug);
    if (onlyExpected) p.set("forvantade", "1");
    if (onlyUnanswered) p.set("obesvarade", "1");
    if (viewMode === "manad") p.set("manad", currentYm);
    return p.toString();
  }, [period, typeSlug, onlyExpected, onlyUnanswered, viewMode, currentYm]);

  const { data, isLoading } = useQuery<CalendarPageData>({
    queryKey: ["events", queryStr],
    queryFn: () => apiRequest<CalendarPageData>(`/api/events/?${queryStr}`),
  });

  const rsvpMutation = useMutation({
    mutationFn: ({ reglistId, status }: { reglistId: number; status: "yes" | "no" }) =>
      apiRequest(`/api/events/reglists/${reglistId}/rsvp`, {
        method: "POST",
        body: JSON.stringify({ status, comment: "" }),
      }),
    onSuccess: async () => {
      notify("Ditt svar är sparat.");
      await queryClient.invalidateQueries({ queryKey: ["events"] });
      await queryClient.invalidateQueries({ queryKey: ["home"] });
      await refreshUser();
    },
    onError: (err) => notify(err instanceof ApiError ? err.message : "Fel vid svar.", "error"),
  });

  const slotMutation = useMutation({
    mutationFn: ({ slotId, action }: { slotId: number; action: "claim" | "unclaim" }) =>
      apiRequest(`/api/events/slots/${slotId}/${action}`, { method: "POST" }),
    onSuccess: async (_, vars) => {
      notify(vars.action === "claim" ? "Anmäld på stämplats." : "Avanmäld från stämplats.");
      await queryClient.invalidateQueries({ queryKey: ["events"] });
      await queryClient.invalidateQueries({ queryKey: ["home"] });
    },
    onError: (err) => notify(err instanceof ApiError ? err.message : "Kunde inte uppdatera.", "error"),
  });

  const rotateTokenMutation = useMutation({
    mutationFn: () => apiRequest<{ ical_url: string }>("/api/events/ical-token/rotate", { method: "POST" }),
    onSuccess: async () => {
      notify("En ny kalenderlänk har genererats.");
      await queryClient.invalidateQueries({ queryKey: ["events"] });
    },
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<EventDetail>("/api/events/", {
        method: "POST",
        body: JSON.stringify({
          ...newForm,
          event_type_id: newForm.event_type_id || data?.event_types[0]?.id,
          tour_group_id: newForm.tour_group_id ? Number(newForm.tour_group_id) : null,
          signup_deadline: newForm.signup_deadline || null,
          slots_contract_group_id: newForm.slots_contract_group_id
            ? Number(newForm.slots_contract_group_id)
            : null,
        }),
      }),
    onSuccess: async (created) => {
      notify("Händelsen har skapats.");
      setCreateOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["events"] });
      navigate(`/kalender/${created.id}`);
    },
    onError: (err) => notify(err instanceof ApiError ? err.message : "Kunde inte skapa händelse.", "error"),
  });

  const updateParam = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(searchParams);
    Object.entries(patch).forEach(([k, v]) => {
      if (v === null || v === "") next.delete(k);
      else next.set(k, v);
    });
    setSearchParams(next);
  };

  // Group events by Month -> ISO Week for list mode
  const groupedMonths = useMemo(() => {
    if (!data) return [];
    const months: {
      label: string;
      weeks: { label: string; rows: EventListRow[] }[];
    }[] = [];
    const mMap = new Map<string, number>();

    data.events.forEach((ev) => {
      const dt = new Date(ev.start_at);
      const mKey = `${dt.getFullYear()}-${dt.getMonth()}`;
      const mLabel = `${SV_MONTHS[dt.getMonth()]} ${dt.getFullYear()}`;
      if (!mMap.has(mKey)) {
        mMap.set(mKey, months.length);
        months.push({ label: mLabel, weeks: [] });
      }
      const mBucket = months[mMap.get(mKey)!];
      const wLabel = `Vecka ${getIsoWeek(dt)}`;
      let wBucket = mBucket.weeks.find((w) => w.label === wLabel);
      if (!wBucket) {
        wBucket = { label: wLabel, rows: [] };
        mBucket.weeks.push(wBucket);
      }
      wBucket.rows.push(ev);
    });
    return months;
  }, [data]);

  // Build Mon-Sun calendar grid when viewMode === "manad"
  const monthGrid = useMemo(() => {
    if (viewMode !== "manad" || !data) return null;
    const [yStr, mStr] = currentYm.split("-");
    const year = Number(yStr) || today.getFullYear();
    const monthIdx = (Number(mStr) || today.getMonth() + 1) - 1;
    const firstDay = new Date(year, monthIdx, 1);
    const startOffset = (firstDay.getDay() + 6) % 7; // Monday = 0
    const gridStart = new Date(year, monthIdx, 1 - startOffset);

    const eventsByDay = new Map<string, EventListRow[]>();
    data.events.forEach((ev) => {
      const d = new Date(ev.start_at);
      const key = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
      const list = eventsByDay.get(key) ?? [];
      list.push(ev);
      eventsByDay.set(key, list);
    });

    const cells: {
      date: Date;
      inMonth: boolean;
      isToday: boolean;
      rows: EventListRow[];
    }[] = [];
    for (let i = 0; i < 42; i++) {
      const cellDate = new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + i);
      if (i >= 35 && cellDate.getMonth() !== monthIdx && i % 7 === 0) break;
      const key = `${cellDate.getFullYear()}-${cellDate.getMonth()}-${cellDate.getDate()}`;
      cells.push({
        date: cellDate,
        inMonth: cellDate.getMonth() === monthIdx,
        isToday:
          cellDate.getFullYear() === today.getFullYear() &&
          cellDate.getMonth() === today.getMonth() &&
          cellDate.getDate() === today.getDate(),
        rows: eventsByDay.get(key) ?? [],
      });
    }

    const prevDate = new Date(year, monthIdx - 1, 1);
    const nextDate = new Date(year, monthIdx + 1, 1);
    const fmtYm = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;

    return {
      title: `${SV_MONTHS[monthIdx]} ${year}`,
      cells,
      prevYm: fmtYm(prevDate),
      nextYm: fmtYm(nextDate),
    };
  }, [viewMode, currentYm, data]);

  if (isLoading || !data) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 8 }}>
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Stack spacing={3}>
      <Card>
        <CardContent>
          <Stack sx={{ alignItems: { xs: "flex-start", sm: "center" }, justifyContent: "space-between" }}
            direction={{ xs: "column", sm: "row" }}

            spacing={2}
          >
            <Box>
              <Typography variant="h4">Kalendarium</Typography>
              <Typography variant="body2" color="text.secondary">
                Rep, sjungningar, fester, resor och övriga körhändelser.
              </Typography>
            </Box>
            <Stack useFlexGap sx={{ flexWrap: "wrap" }} direction="row" spacing={1.5}>
              <ToggleButtonGroup
                size="small"
                exclusive
                value={viewMode}
                onChange={(_, val) => {
                  if (val) updateParam({ vy: val });
                }}
              >
                <ToggleButton value="lista">
                  <ViewList fontSize="small" sx={{ mr: 0.75 }} />
                  Lista
                </ToggleButton>
                <ToggleButton value="manad">
                  <CalendarMonth fontSize="small" sx={{ mr: 0.75 }} />
                  Månadskalender
                </ToggleButton>
              </ToggleButtonGroup>

              <Button
                variant="outlined"
                size="small"
                startIcon={<RssFeed />}
                onClick={() => setIcalOpen(true)}
              >
                .ics
              </Button>

              {user?.permissions.can_manage_events && (
                <Button
                  variant="contained"
                  startIcon={<Add />}
                  onClick={() => {
                    const koren = data.groups.find((g) => g.slug === "koren");
                    setNewForm((f) => ({
                      ...f,
                      event_type_id: data.event_types[0]?.id ?? 0,
                      external_signup_url: "",
                      signup_target_group_ids: koren ? [koren.id] : [],
                    }));
                    setCreateOpen(true);
                  }}
                >
                  Ny händelse
                </Button>
              )}
            </Stack>
          </Stack>

          <Stack useFlexGap
            direction="row"


            sx={{ mt: 2.5, pt: 2, borderTop: 1, borderColor: "divider", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 1.5 }}
          >
            <Stack useFlexGap sx={{ flexWrap: "wrap" }} direction="row" spacing={1}>
              {viewMode === "lista" && (
                <>
                  <Chip
                    clickable
                    label="Kommande"
                    color={period === "kommande" ? "primary" : "default"}
                    onClick={() => updateParam({ tid: "kommande" })}
                  />
                  <Chip
                    clickable
                    label="Tidigare"
                    color={period === "tidigare" ? "primary" : "default"}
                    onClick={() => updateParam({ tid: "tidigare" })}
                  />
                </>
              )}
              <Chip
                clickable
                label="Endast förväntade"
                color={onlyExpected ? "secondary" : "default"}
                variant={onlyExpected ? "filled" : "outlined"}
                onClick={() => updateParam({ forvantade: onlyExpected ? null : "1" })}
              />
              <Chip
                clickable
                label="Obesvarade"
                color={onlyUnanswered ? "secondary" : "default"}
                variant={onlyUnanswered ? "filled" : "outlined"}
                onClick={() => updateParam({ obesvarade: onlyUnanswered ? null : "1" })}
              />
            </Stack>

            <Stack useFlexGap sx={{ flexWrap: "wrap" }} direction="row" spacing={0.75}>
              <Chip
                clickable
                size="small"
                label="Alla typer"
                color={!typeSlug ? "primary" : "default"}
                onClick={() => updateParam({ typ: null })}
              />
              {data.event_types.map((et) => (
                <Chip
                  key={et.id}
                  clickable
                  size="small"
                  label={et.name}
                  color={typeSlug === et.slug ? "primary" : "default"}
                  onClick={() => updateParam({ typ: et.slug })}
                />
              ))}
            </Stack>
          </Stack>
        </CardContent>
      </Card>

      {viewMode === "manad" && monthGrid ? (
        <Card>
          <CardContent>
            <Stack
              useFlexGap
              direction="row"
              sx={{ mb: 2, alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 1 }}
            >
              <Typography variant="h5">{monthGrid.title}</Typography>
              <Stack useFlexGap direction="row" spacing={1} sx={{ flexWrap: "wrap" }}>
                <Button
                  size="small"
                  variant="outlined"
                  startIcon={<ChevronLeft />}
                  onClick={() => updateParam({ manad: monthGrid.prevYm })}
                >
                  Föregående
                </Button>
                <Button
                  size="small"
                  variant="outlined"
                  onClick={() => updateParam({ manad: defaultYm })}
                >
                  Idag
                </Button>
                <Button
                  size="small"
                  variant="outlined"
                  endIcon={<ChevronRight />}
                  onClick={() => updateParam({ manad: monthGrid.nextYm })}
                >
                  Nästa
                </Button>
              </Stack>
            </Stack>

            <Box sx={{ overflowX: "auto" }}>
              <Box
                sx={{
                  minWidth: 560,
                  display: "grid",
                  gridTemplateColumns: "repeat(7, minmax(0, 1fr))",
                  gap: "1px",
                  bgcolor: "divider",
                  border: 1,
                  borderColor: "divider",
                  borderRadius: 2,
                  overflow: "hidden",
                }}
              >
                {SV_WEEKDAYS.map((wd) => (
                  <Box key={wd} sx={{ bgcolor: "action.hover", p: 1, textAlign: "center" }}>
                    <Typography sx={{ fontWeight: 700 }} variant="caption">
                      {wd}
                    </Typography>
                  </Box>
                ))}
                {monthGrid.cells.map((cell, idx) => (
                  <Box
                  key={idx}
                  sx={{
                    minHeight: 105,
                    p: 1,
                    bgcolor: cell.inMonth ? "background.paper" : "background.default",
                    opacity: cell.inMonth ? 1 : 0.65,
                    outline: cell.isToday ? "2px solid #b88c2e" : undefined,
                  }}
                >
                  <Typography sx={{ fontWeight: cell.isToday ? 800 : 600 }} variant="caption">
                    {cell.date.getDate()}
                  </Typography>
                  <Stack spacing={0.5} sx={{ mt: 0.5 }}>
                    {cell.rows.map((row) => (
                      <Chip
                        key={row.id}
                        size="small"
                        component={RouterLink}
                        to={`/kalender/${row.id}`}
                        clickable
                        label={row.title}
                        sx={{ justifyContent: "flex-start", height: 22, fontSize: 11 }}
                      />
                    ))}
                  </Stack>
                </Box>
              ))}
            </Box>
            </Box>
          </CardContent>
        </Card>
      ) : groupedMonths.length === 0 ? (
        <Card>
          <CardContent sx={{ textAlign: "center", py: 6 }}>
            <Typography color="text.secondary">
              Inga händelser hittades för detta filter.
            </Typography>
          </CardContent>
        </Card>
      ) : (
        groupedMonths.map((mg) => (
          <Stack key={mg.label} spacing={2}>
            <Typography variant="h5" sx={{ borderBottom: 1, borderColor: "divider", pb: 0.5 }}>
              {mg.label}
            </Typography>
            {mg.weeks.map((wg) => (
              <Stack key={wg.label} spacing={1.25}>
                <Typography variant="overline" color="text.secondary" sx={{ fontWeight: 700 }}>
                  {wg.label}
                </Typography>
                {wg.rows.map((ev) => (
                  <Card
                    key={ev.id}
                    sx={{ borderLeft: ev.is_expected ? "4px solid #b88c2e" : undefined }}
                  >
                    <CardContent sx={{ py: 1.75, "&:last-child": { pb: 1.75 } }}>
                      <Stack sx={{ alignItems: { xs: "flex-start", sm: "center" }, justifyContent: "space-between" }}
                        direction={{ xs: "column", sm: "row" }}

                        spacing={1.5}
                      >
                        <Box sx={{ flex: 1, minWidth: 0 }}>
                          <Stack useFlexGap sx={{ alignItems: "center", flexWrap: "wrap" }} direction="row" spacing={1}>
                            <EventTypeChip name={ev.event_type.name} slug={ev.event_type.slug} />
                            {ev.is_expected && (
                              <Chip size="small" label="Förväntad" variant="outlined" />
                            )}
                            <Typography
                              component={RouterLink}
                              to={`/kalender/${ev.id}`}
                              variant="subtitle1"
                              sx={{ color: "text.primary", textDecoration: "none", fontWeight: 600 }}
                            >
                              {ev.title}
                            </Typography>
                          </Stack>
                          <Typography variant="caption" color="text.secondary">
                            {new Date(ev.start_at).toLocaleString("sv-SE", {
                              weekday: "short",
                              day: "numeric",
                              month: "short",
                              hour: "2-digit",
                              minute: "2-digit",
                            })}
                            {ev.location ? ` · ${ev.location}` : ""}
                          </Typography>
                          {ev.slots_total > 0 && (
                            <Stack direction="row" spacing={1} sx={{ mt: 1, maxWidth: 260, alignItems: "center" }}>
                              <LinearProgress
                                variant="determinate"
                                value={(ev.slots_filled / ev.slots_total) * 100}
                                sx={{ flex: 1, height: 6, borderRadius: 3 }}
                              />
                              <Typography variant="caption">
                                {ev.slots_filled}/{ev.slots_total}
                              </Typography>
                            </Stack>
                          )}
                        </Box>

                        <Stack useFlexGap sx={{ alignItems: "center", flexWrap: "wrap" }} direction="row" spacing={1}>
                          {ev.signup_mode === "slots" || ev.slots_total > 0 ? (
                            ev.my_slot_id ? (
                              <>
                                <Chip
                                  size="small"
                                  color="success"
                                  label={`Anmäld (${ev.my_slot_voice_part})`}
                                />
                                <Button
                                  size="small"
                                  variant="outlined"
                                  onClick={() =>
                                    slotMutation.mutate({ slotId: ev.my_slot_id!, action: "unclaim" })
                                  }
                                >
                                  Avanmäl
                                </Button>
                              </>
                            ) : ev.claimable_slot_id ? (
                              <Button
                                size="small"
                                variant="contained"
                                color="secondary"
                                onClick={() =>
                                  slotMutation.mutate({
                                    slotId: ev.claimable_slot_id!,
                                    action: "claim",
                                  })
                                }
                              >
                                Anmäl ({ev.claimable_slot_voice_part})
                              </Button>
                            ) : null
                          ) : ev.reglist_id ? (
                            <>
                              {ev.my_rsvp_label && (
                                <Chip
                                  size="small"
                                  label={ev.my_rsvp_label}
                                  color={
                                    ev.my_rsvp_status === "yes"
                                      ? "success"
                                      : ev.my_rsvp_status === "no"
                                        ? "error"
                                        : "default"
                                  }
                                />
                              )}
                              {!ev.deadline_passed && (
                                <>
                                  {ev.my_rsvp_status !== "yes" && (
                                    <Button
                                      size="small"
                                      variant="contained"
                                      onClick={() =>
                                        rsvpMutation.mutate({
                                          reglistId: ev.reglist_id!,
                                          status: "yes",
                                        })
                                      }
                                    >
                                      Anmäl
                                    </Button>
                                  )}
                                  {ev.my_rsvp_status !== "no" && (
                                    <Button
                                      size="small"
                                      variant="outlined"
                                      startIcon={<Close />}
                                      onClick={() =>
                                        rsvpMutation.mutate({
                                          reglistId: ev.reglist_id!,
                                          status: "no",
                                        })
                                      }
                                    >
                                      Avanmäl
                                    </Button>
                                  )}
                                </>
                              )}
                            </>
                          ) : ev.signup_mode === "external" &&
                            /^https?:\/\//i.test(ev.external_signup_url) ? (
                            <Button
                              size="small"
                              variant="contained"
                              color="secondary"
                              component="a"
                              href={ev.external_signup_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              endIcon={<OpenInNew />}
                            >
                              Anmälningslänk
                            </Button>
                          ) : null}
                          <Button component={RouterLink} to={`/kalender/${ev.id}`} size="small">
                            Visa →
                          </Button>
                        </Stack>
                      </Stack>
                    </CardContent>
                  </Card>
                ))}
              </Stack>
            ))}
          </Stack>
        ))
      )}

      {/* .ics Dialog */}
      <Dialog open={icalOpen} onClose={() => setIcalOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Prenumerera i din kalender (.ics)</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Klistra in din personliga kalenderlänk i Google Calendar, Apple Calendar eller Outlook.
          </Typography>
          <TextField slotProps={{ input: { readOnly: true } }} fullWidth value={data.ical_url} size="small" />
        </DialogContent>
        <DialogActions>
          <Button
            startIcon={<Refresh />}
            onClick={() => rotateTokenMutation.mutate()}
            disabled={rotateTokenMutation.isPending}
          >
            Ny länk
          </Button>
          <Button
            variant="contained"
            startIcon={<ContentCopy />}
            onClick={() => {
              navigator.clipboard?.writeText(data.ical_url);
              notify("Kalenderlänken har kopierats.");
            }}
          >
            Kopiera
          </Button>
        </DialogActions>
      </Dialog>

      {/* Create Event Dialog */}
      <Dialog open={createOpen} onClose={() => setCreateOpen(false)} maxWidth="md" fullWidth>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate();
          }}
        >
          <DialogTitle>Ny händelse</DialogTitle>
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <TextField
                label="Titel"
                required
                fullWidth
                value={newForm.title}
                onChange={(e) => setNewForm({ ...newForm, title: e.target.value })}
              />
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <FormControl fullWidth>
                  <InputLabel>Typ</InputLabel>
                  <Select
                    label="Typ"
                    value={newForm.event_type_id || data.event_types[0]?.id || ""}
                    onChange={(e) => setNewForm({ ...newForm, event_type_id: Number(e.target.value) })}
                  >
                    {data.event_types.map((et) => (
                      <MenuItem key={et.id} value={et.id}>
                        {et.name}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
                <TextField
                  label="Plats"
                  fullWidth
                  value={newForm.location}
                  onChange={(e) => setNewForm({ ...newForm, location: e.target.value })}
                />
              </Stack>
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <TextField slotProps={{ inputLabel: { shrink: true } }}
                  label="Starttid"
                  type="datetime-local"
                  required
                  fullWidth
                  value={newForm.start_at}
                  onChange={(e) => setNewForm({ ...newForm, start_at: e.target.value })}
                />
                <TextField slotProps={{ inputLabel: { shrink: true } }}
                  label="Sluttid"
                  type="datetime-local"
                  required
                  fullWidth
                  value={newForm.end_at}
                  onChange={(e) => setNewForm({ ...newForm, end_at: e.target.value })}
                />
              </Stack>
              <FormControlLabel
                control={
                  <Checkbox
                    checked={newForm.is_all_day}
                    onChange={(e) => setNewForm({ ...newForm, is_all_day: e.target.checked })}
                  />
                }
                label="Heldag"
              />
              <TextField
                label="Beskrivning"
                multiline
                rows={3}
                fullWidth
                value={newForm.description}
                onChange={(e) => setNewForm({ ...newForm, description: e.target.value })}
              />

              <Divider />
              <FormControl fullWidth>
                <InputLabel>Anmälningsform</InputLabel>
                <Select
                  label="Anmälningsform"
                  value={newForm.signup_mode}
                  onChange={(e) =>
                    setNewForm({
                      ...newForm,
                      signup_mode: e.target.value as "none" | "rsvp" | "slots" | "external",
                    })
                  }
                >
                  <MenuItem value="none">Ingen anmälan</MenuItem>
                  <MenuItem value="rsvp">Närvaroanmälan (RSVP)</MenuItem>
                  <MenuItem value="slots">Stämplatser (sjungning)</MenuItem>
                  <MenuItem value="external">Extern anmälningslänk (t.ex. Google Forms)</MenuItem>
                </Select>
              </FormControl>

              {newForm.signup_mode === "external" && (
                <TextField
                  label="Extern anmälningslänk"
                  type="url"
                  required
                  fullWidth
                  placeholder="https://docs.google.com/forms/..."
                  helperText="T.ex. Google Forms vid gemensam fest med en annan kör eller förening."
                  value={newForm.external_signup_url}
                  onChange={(e) =>
                    setNewForm({ ...newForm, external_signup_url: e.target.value })
                  }
                />
              )}

              {newForm.signup_mode === "rsvp" && (
                <Stack spacing={2}>
                  <TextField slotProps={{ inputLabel: { shrink: true } }}
                    label="Sista anmälningsdag"
                    type="datetime-local"
                    value={newForm.signup_deadline}
                    onChange={(e) => setNewForm({ ...newForm, signup_deadline: e.target.value })}
                  />
                  <FormControl fullWidth>
                    <InputLabel>Grupper som förväntas svara</InputLabel>
                    <Select
                      multiple
                      label="Grupper som förväntas svara"
                      value={newForm.signup_target_group_ids}
                      onChange={(e) =>
                        setNewForm({
                          ...newForm,
                          signup_target_group_ids: e.target.value as number[],
                        })
                      }
                    >
                      {data.groups.map((g) => (
                        <MenuItem key={g.id} value={g.id}>
                          {g.name}
                        </MenuItem>
                      ))}
                    </Select>
                  </FormControl>
                </Stack>
              )}

              {newForm.signup_mode === "slots" && (
                <Stack spacing={2}>
                  <Stack direction="row" spacing={1}>
                    <Button
                      size="small"
                      variant="outlined"
                      onClick={() =>
                        setNewForm({
                          ...newForm,
                          slots_t1: 1,
                          slots_t2: 1,
                          slots_b1: 1,
                          slots_b2: 1,
                          slots_dir: 0,
                        })
                      }
                    >
                      Kvartett (1-1-1-1)
                    </Button>
                    <Button
                      size="small"
                      variant="outlined"
                      onClick={() =>
                        setNewForm({
                          ...newForm,
                          slots_t1: 2,
                          slots_t2: 2,
                          slots_b1: 2,
                          slots_b2: 2,
                          slots_dir: 0,
                        })
                      }
                    >
                      Dubbelkvartett (2-2-2-2)
                    </Button>
                    <Button
                      size="small"
                      variant="outlined"
                      onClick={() =>
                        setNewForm({
                          ...newForm,
                          slots_t1: 3,
                          slots_t2: 3,
                          slots_b1: 3,
                          slots_b2: 3,
                          slots_dir: 0,
                        })
                      }
                    >
                      12-manna (3-3-3-3)
                    </Button>
                  </Stack>
                  <Stack direction="row" spacing={1.5}>
                    {(["slots_t1", "slots_t2", "slots_b1", "slots_b2", "slots_dir"] as const).map(
                      (field) => (
                        <TextField
                          key={field}
                          label={field.replace("slots_", "").toUpperCase()}
                          type="number"
                          size="small"
                          value={newForm[field]}
                          onChange={(e) =>
                            setNewForm({ ...newForm, [field]: Number(e.target.value) })
                          }
                        />
                      ),
                    )}
                  </Stack>
                </Stack>
              )}
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setCreateOpen(false)}>Avbryt</Button>
            <Button type="submit" variant="contained" disabled={createMutation.isPending}>
              Skapa händelse
            </Button>
          </DialogActions>
        </form>
      </Dialog>
    </Stack>
  );
};
