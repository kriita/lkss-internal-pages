import React, { useState } from "react";
import {
  Add,
  Campaign,
  Check,
  Close,
  Delete,
  Edit,
  Event as EventIcon,
  ExpandLess,
  ExpandMore,
  MusicNote,
  NotificationsActive,
  OpenInNew,
  PushPin,
} from "@mui/icons-material";
import {
  Avatar,
  Box,
  Button,
  Card,
  CardContent,
  Checkbox,
  Chip,
  CircularProgress,
  Collapse,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControlLabel,
  Grid,
  IconButton,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link as RouterLink } from "react-router";

import { apiRequest, ApiError } from "../api/client";
import type { Announcement, HomeData, PendingSignup } from "../api/types";
import { EventTypeChip } from "../components/EventTypeChip";
import { useAuth } from "../context/AuthContext";
import { useNotification } from "../context/NotificationContext";

function formatSvDateTime(iso: string): string {
  return new Date(iso).toLocaleString("sv-SE", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export const HomePage: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const { notify } = useNotification();
  const queryClient = useQueryClient();

  const [showAllPending, setShowAllPending] = useState(false);
  const [postDialogOpen, setPostDialogOpen] = useState(false);
  const [editingPost, setEditingPost] = useState<Announcement | null>(null);
  const [postForm, setPostForm] = useState({ title: "", body: "", is_pinned: false });

  const { data, isLoading } = useQuery<HomeData>({
    queryKey: ["home"],
    queryFn: () => apiRequest<HomeData>("/api/home/"),
  });

  const rsvpMutation = useMutation({
    mutationFn: ({ reglistId, status }: { reglistId: number; status: "yes" | "no" }) =>
      apiRequest(`/api/events/reglists/${reglistId}/rsvp`, {
        method: "POST",
        body: JSON.stringify({ status, comment: "" }),
      }),
    onSuccess: async () => {
      notify("Ditt svar är sparat.");
      await queryClient.invalidateQueries({ queryKey: ["home"] });
      await refreshUser();
    },
    onError: (err) => {
      notify(err instanceof ApiError ? err.message : "Kunde inte spara svar.", "error");
    },
  });

  const claimSlotMutation = useMutation({
    mutationFn: (slotId: number) =>
      apiRequest(`/api/events/slots/${slotId}/claim`, { method: "POST" }),
    onSuccess: async () => {
      notify("Du är nu anmäld på stämplatsen.");
      await queryClient.invalidateQueries({ queryKey: ["home"] });
    },
    onError: (err) => {
      notify(err instanceof ApiError ? err.message : "Kunde inte ta platsen.", "error");
    },
  });

  const savePostMutation = useMutation({
    mutationFn: () =>
      editingPost
        ? apiRequest(`/api/announcements/${editingPost.id}`, {
            method: "PATCH",
            body: JSON.stringify(postForm),
          })
        : apiRequest("/api/announcements/", {
            method: "POST",
            body: JSON.stringify(postForm),
          }),
    onSuccess: async () => {
      notify(editingPost ? "Anslaget har uppdaterats." : "Anslaget har publicerats.");
      setPostDialogOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["home"] });
    },
    onError: (err) => {
      notify(err instanceof ApiError ? err.message : "Kunde inte spara anslag.", "error");
    },
  });

  const deletePostMutation = useMutation({
    mutationFn: (id: number) => apiRequest(`/api/announcements/${id}`, { method: "DELETE" }),
    onSuccess: async () => {
      notify("Anslaget har tagits bort.");
      await queryClient.invalidateQueries({ queryKey: ["home"] });
    },
  });

  if (isLoading || !data) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 8 }}>
        <CircularProgress />
      </Box>
    );
  }

  const pendingPrimary = data.pending_signups.slice(0, 5);
  const pendingOverflow = data.pending_signups.slice(5);

  const renderPendingRow = (item: PendingSignup) => (
    <Box
      key={item.reglist_id}
      sx={{
        py: 1.5,
        display: "flex",
        flexDirection: { xs: "column", sm: "row" },
        alignItems: { xs: "flex-start", sm: "center" },
        justifyContent: "space-between",
        gap: 1.5,
      }}
    >
      <Box>
        <Stack useFlexGap sx={{ alignItems: "center", flexWrap: "wrap" }} direction="row" spacing={1}>
          <EventTypeChip name={item.event_type.name} slug={item.event_type.slug} />
          <Typography
            component={RouterLink}
            to={`/kalender/${item.event_id}`}
            variant="subtitle2"
            sx={{ color: "text.primary", textDecoration: "none", "&:hover": { textDecoration: "underline" } }}
          >
            {item.event_title}
          </Typography>
        </Stack>
        <Typography variant="caption" color="text.secondary">
          {formatSvDateTime(item.start_at)}
          {item.deadline ? ` · Sista svar: ${formatSvDateTime(item.deadline)}` : ""}
        </Typography>
      </Box>

      {!item.deadline_passed ? (
        <Stack direction="row" spacing={1}>
          <Button
            size="small"
            variant="contained"
            startIcon={<Check />}
            disabled={rsvpMutation.isPending}
            onClick={() => rsvpMutation.mutate({ reglistId: item.reglist_id, status: "yes" })}
          >
            Anmäl
          </Button>
          <Button
            size="small"
            variant="outlined"
            startIcon={<Close />}
            disabled={rsvpMutation.isPending}
            onClick={() => rsvpMutation.mutate({ reglistId: item.reglist_id, status: "no" })}
          >
            Avanmäl
          </Button>
        </Stack>
      ) : (
        <Button component={RouterLink} to={`/kalender/${item.event_id}`} size="small">
          Deadline passerad
        </Button>
      )}
    </Box>
  );

  return (
    <Stack spacing={3}>
      <Box>
        <Typography variant="h4">Välkommen, {user?.first_name}!</Typography>
        <Typography variant="body2" color="text.secondary">
          Här är dina obesvarade anmälningar, kommande händelser och anslagstavlan.
        </Typography>
      </Box>

      {/* Priority 1: Unanswered signups */}
      <Card sx={{ borderLeft: "4px solid #b88c2e" }}>
        <CardContent>
          <Stack useFlexGap
            direction="row"


            sx={{ mb: 1.5, alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 1 }}
          >
            <Stack sx={{ alignItems: "center" }} direction="row" spacing={1.5}>
              <NotificationsActive color="secondary" />
              <Typography variant="h6">Obesvarade anmälningar</Typography>
              {data.pending_signups.length > 0 && (
                <Chip
                  size="small"
                  color="secondary"
                  label={`${data.pending_signups.length} att svara på`}
                />
              )}
            </Stack>
            <Button component={RouterLink} to="/kalender?obesvarade=1" size="small">
              Visa i Kalendarium →
            </Button>
          </Stack>

          {data.pending_signups.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              Du har inga obesvarade kallelser just nu.
            </Typography>
          ) : (
            <Box>
              <Stack divider={<Divider />}>{pendingPrimary.map(renderPendingRow)}</Stack>
              {pendingOverflow.length > 0 && (
                <Box sx={{ mt: 1.5 }}>
                  <Button
                    size="small"
                    onClick={() => setShowAllPending((v) => !v)}
                    endIcon={showAllPending ? <ExpandLess /> : <ExpandMore />}
                  >
                    {showAllPending
                      ? "Dölj extra"
                      : `Visa alla ${data.pending_signups.length} obesvarade (${pendingOverflow.length} till)`}
                  </Button>
                  <Collapse in={showAllPending}>
                    <Box sx={{ maxHeight: 360, overflowY: "auto", pr: 1, mt: 1 }}>
                      <Stack divider={<Divider />}>{pendingOverflow.map(renderPendingRow)}</Stack>
                    </Box>
                  </Collapse>
                </Box>
              )}
            </Box>
          )}

          {data.open_slot_sjungningar.length > 0 && (
            <Box sx={{ mt: 3, pt: 2, borderTop: 1, borderColor: "divider" }}>
              <Stack direction="row" spacing={1} sx={{ mb: 1, alignItems: "center" }}>
                <MusicNote fontSize="small" color="secondary" />
                <Typography variant="overline" color="text.secondary" sx={{ fontWeight: 700 }}>
                  Lediga stämplatser ({user?.voice_part}) i sjungningar (
                  {data.open_slot_sjungningar.length})
                </Typography>
              </Stack>
              <Stack divider={<Divider />}>
                {data.open_slot_sjungningar.slice(0, 6).map((s) => (
                  <Box
                    key={s.open_slot_id}
                    sx={{
                      py: 1.25,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      gap: 1.5,
                      flexWrap: "wrap",
                    }}
                  >
                    <Box>
                      <Stack sx={{ alignItems: "center" }} direction="row" spacing={1}>
                        <EventTypeChip name={s.event_type.name} slug={s.event_type.slug} />
                        <Typography
                          component={RouterLink}
                          to={`/kalender/${s.event_id}`}
                          variant="subtitle2"
                          sx={{ color: "text.primary", textDecoration: "none" }}
                        >
                          {s.event_title}
                        </Typography>
                        <Chip size="small" variant="outlined" label={`${s.open_count} ledig`} />
                      </Stack>
                      <Typography variant="caption" color="text.secondary">
                        {formatSvDateTime(s.start_at)}
                        {s.location ? ` · ${s.location}` : ""}
                      </Typography>
                    </Box>
                    <Button
                      size="small"
                      variant="contained"
                      color="secondary"
                      disabled={claimSlotMutation.isPending}
                      onClick={() => claimSlotMutation.mutate(s.open_slot_id)}
                    >
                      Anmäl ({s.voice_part})
                    </Button>
                  </Box>
                ))}
              </Stack>
            </Box>
          )}
        </CardContent>
      </Card>

      <Grid container spacing={3}>
        {/* Upcoming events */}
        <Grid size={{ xs: 12, md: 6 }}>
          <Card sx={{ height: "100%" }}>
            <CardContent>
              <Stack
                direction="row"

                sx={{ mb: 2, alignItems: "center", justifyContent: "space-between" }}
              >
                <Stack sx={{ alignItems: "center" }} direction="row" spacing={1}>
                  <EventIcon color="primary" />
                  <Typography variant="h6">Kommande händelser</Typography>
                </Stack>
                <Button component={RouterLink} to="/kalender" size="small">
                  Kalendarium →
                </Button>
              </Stack>
              <Stack spacing={1.5}>
                {data.upcoming_events.map((ev) => (
                  <Box
                    key={ev.id}
                    sx={{
                      p: 1.5,
                      borderRadius: 2,
                      border: 1,
                      borderColor: "divider",
                      borderLeft: ev.is_expected ? "4px solid #b88c2e" : undefined,
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "flex-start",
                      gap: 1.5,
                    }}
                  >
                    <Box>
                      <Stack useFlexGap sx={{ alignItems: "center", flexWrap: "wrap" }} direction="row" spacing={1}>
                        <EventTypeChip name={ev.event_type.name} slug={ev.event_type.slug} />
                        {ev.is_expected && (
                          <Chip size="small" label="Förväntad" variant="outlined" />
                        )}
                      </Stack>
                      <Typography
                        component={RouterLink}
                        to={`/kalender/${ev.id}`}
                        variant="subtitle2"
                        sx={{ display: "block", mt: 0.75, color: "text.primary", textDecoration: "none" }}
                      >
                        {ev.title}
                      </Typography>
                      <Typography variant="caption" color="text.secondary">
                        {formatSvDateTime(ev.start_at)}
                        {ev.location ? ` · ${ev.location}` : ""}
                      </Typography>
                    </Box>
                    {ev.status_label ? (
                      <Chip
                        size="small"
                        label={ev.status_label}
                        color={
                          ev.status_code === "yes" || ev.status_code === "slot"
                            ? "success"
                            : ev.status_code === "no"
                              ? "error"
                              : "default"
                        }
                      />
                    ) : ev.external_signup_url && /^https?:\/\//i.test(ev.external_signup_url) ? (
                      <Button
                        size="small"
                        variant="outlined"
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
                  </Box>
                ))}
              </Stack>
            </CardContent>
          </Card>
        </Grid>

        {/* Anslagstavla */}
        <Grid size={{ xs: 12, md: 6 }}>
          <Card sx={{ height: "100%" }}>
            <CardContent>
              <Stack
                direction="row"

                sx={{ mb: 2, alignItems: "center", justifyContent: "space-between" }}
              >
                <Stack sx={{ alignItems: "center" }} direction="row" spacing={1}>
                  <Campaign color="primary" />
                  <Typography variant="h6">Anslagstavla</Typography>
                </Stack>
                {user?.permissions.can_manage_announcements && (
                  <Button
                    size="small"
                    variant="outlined"
                    startIcon={<Add />}
                    onClick={() => {
                      setEditingPost(null);
                      setPostForm({ title: "", body: "", is_pinned: false });
                      setPostDialogOpen(true);
                    }}
                  >
                    Nytt anslag
                  </Button>
                )}
              </Stack>

              <Stack spacing={1.5}>
                {data.announcements.map((post) => (
                  <Box
                    key={post.id}
                    sx={{
                      p: 2,
                      borderRadius: 2,
                      border: 1,
                      borderColor: "divider",
                      borderLeft: post.is_pinned ? "4px solid #b88c2e" : undefined,
                    }}
                  >
                    <Stack sx={{ alignItems: "flex-start", justifyContent: "space-between" }} direction="row">
                      <Stack sx={{ alignItems: "center" }} direction="row" spacing={1.25}>
                        {post.author && (
                          <Avatar
                            src={post.author.photo_url || undefined}
                            alt=""
                            sx={{ width: 32, height: 32, fontSize: 12 }}
                          >
                            {post.author.first_name[0]}
                            {post.author.last_name[0]}
                          </Avatar>
                        )}
                        <Box>
                          <Stack sx={{ alignItems: "center" }} direction="row" spacing={1}>
                            {post.is_pinned && (
                              <Chip
                                size="small"
                                color="secondary"
                                icon={<PushPin sx={{ fontSize: 14 }} />}
                                label="Fäst"
                              />
                            )}
                            <Typography variant="subtitle2">{post.title}</Typography>
                          </Stack>
                          <Typography variant="caption" color="text.secondary">
                            {formatSvDateTime(post.created_at)}
                            {post.author ? ` · ${post.author.full_name}` : ""}
                          </Typography>
                        </Box>
                      </Stack>

                      {user?.permissions.can_manage_announcements && (
                        <Stack direction="row">
                          <IconButton
                            size="small"
                            aria-label="Redigera anslag"
                            onClick={() => {
                              setEditingPost(post);
                              setPostForm({
                                title: post.title,
                                body: post.body,
                                is_pinned: post.is_pinned,
                              });
                              setPostDialogOpen(true);
                            }}
                          >
                            <Edit fontSize="small" />
                          </IconButton>
                          <IconButton
                            size="small"
                            color="error"
                            aria-label="Ta bort anslag"
                            onClick={() => deletePostMutation.mutate(post.id)}
                          >
                            <Delete fontSize="small" />
                          </IconButton>
                        </Stack>
                      )}
                    </Stack>
                    <Typography variant="body2" sx={{ mt: 1, whiteSpace: "pre-line" }}>
                      {post.body}
                    </Typography>
                  </Box>
                ))}
              </Stack>
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      <Dialog
        open={postDialogOpen}
        onClose={() => setPostDialogOpen(false)}
        maxWidth="sm"
        fullWidth
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            savePostMutation.mutate();
          }}
        >
          <DialogTitle>{editingPost ? "Redigera anslag" : "Nytt anslag"}</DialogTitle>
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <TextField
                label="Rubrik"
                required
                fullWidth
                value={postForm.title}
                onChange={(e) => setPostForm({ ...postForm, title: e.target.value })}
              />
              <TextField
                label="Innehåll"
                required
                fullWidth
                multiline
                rows={4}
                value={postForm.body}
                onChange={(e) => setPostForm({ ...postForm, body: e.target.value })}
              />
              <FormControlLabel
                control={
                  <Checkbox
                    checked={postForm.is_pinned}
                    onChange={(e) => setPostForm({ ...postForm, is_pinned: e.target.checked })}
                  />
                }
                label="Fäst överst"
              />
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setPostDialogOpen(false)}>Avbryt</Button>
            <Button type="submit" variant="contained" disabled={savePostMutation.isPending}>
              {editingPost ? "Spara" : "Publicera"}
            </Button>
          </DialogActions>
        </form>
      </Dialog>
    </Stack>
  );
};
