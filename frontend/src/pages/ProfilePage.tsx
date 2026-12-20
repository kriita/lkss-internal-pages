import React, { useState } from "react";
import {
  ArrowBack,
  CloudUpload,
  Edit,
  FlightTakeoff,
  Lock,
  ManageAccounts,
  Payments,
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
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControl,
  FormControlLabel,
  Grid,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link as RouterLink, useParams } from "react-router";

import { apiRequest, ApiError } from "../api/client";
import type { DirectoryData, MemberProfile } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { useNotification } from "../context/NotificationContext";

export const ProfilePage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const { user, refreshUser } = useAuth();
  const { notify } = useNotification();
  const queryClient = useQueryClient();

  const [selfEditOpen, setSelfEditOpen] = useState(false);
  const [adminEditOpen, setAdminEditOpen] = useState(false);
  const [selfForm, setSelfForm] = useState({
    first_name: "",
    last_name: "",
    nickname: "",
    title: "",
    phone_mobile: "",
    phone_home: "",
    phone_work: "",
    address_line1: "",
    address_line2: "",
    postal_address: "",
    country: "Sverige",
    company: "",
    website: "",
    wont_eat: "",
    notable_skills: "",
    bio: "",
    contact_method: "email",
    receives_fracktuellt: true,
    personal_number: "",
  });
  const [adminForm, setAdminForm] = useState({
    first_name: "",
    last_name: "",
    nickname: "",
    email: "",
    voice_part: "",
    membership_status: "active",
    start_term: "",
    binder_number: "",
    member_date: "",
    deceased_date: "",
    musicum_card_type: "none",
    musicum_card_number: "",
    receives_fracktuellt: true,
    is_active: true,
    member_group_ids: [] as number[],
  });

  const { data: member, isLoading } = useQuery<MemberProfile>({
    queryKey: ["member", id],
    queryFn: () => apiRequest<MemberProfile>(`/api/members/${id}`),
  });

  const { data: dirData } = useQuery<DirectoryData>({
    queryKey: ["members", ""],
    queryFn: () => apiRequest<DirectoryData>("/api/members/"),
    enabled: Boolean(user?.permissions.can_manage_members),
  });

  const selfSaveMutation = useMutation({
    mutationFn: () =>
      apiRequest<MemberProfile>("/api/members/me", {
        method: "PATCH",
        body: JSON.stringify(selfForm),
      }),
    onSuccess: async () => {
      notify("Din profil har uppdaterats.");
      setSelfEditOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["member", id] });
      await refreshUser();
    },
    onError: (err) => notify(err instanceof ApiError ? err.message : "Fel.", "error"),
  });

  const adminSaveMutation = useMutation({
    mutationFn: () =>
      apiRequest<MemberProfile>(`/api/members/${id}`, {
        method: "PATCH",
        body: JSON.stringify({
          ...adminForm,
          email: adminForm.email.trim() || null,
          member_date: adminForm.member_date || null,
          deceased_date: adminForm.deceased_date || null,
        }),
      }),
    onSuccess: async () => {
      notify("Medlemsuppgifterna har sparats.");
      setAdminEditOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["member", id] });
      await queryClient.invalidateQueries({ queryKey: ["members"] });
    },
    onError: (err) => notify(err instanceof ApiError ? err.message : "Fel.", "error"),
  });

  const photoMutation = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      const endpoint = member?.is_own_profile
        ? "/api/members/me/photo"
        : `/api/members/${id}/photo`;
      return apiRequest<MemberProfile>(endpoint, { method: "POST", body: fd });
    },
    onSuccess: async () => {
      notify("Porträttbilden har uppdaterats.");
      await queryClient.invalidateQueries({ queryKey: ["member", id] });
      await refreshUser();
    },
    onError: (err) => notify(err instanceof ApiError ? err.message : "Kunde inte ladda upp.", "error"),
  });

  if (isLoading || !member) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 8 }}>
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Stack spacing={3}>
      <Stack useFlexGap sx={{ alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 1 }} direction="row">
        <Button component={RouterLink} to="/matrikel" startIcon={<ArrowBack />} variant="outlined">
          Tillbaka till Matrikeln
        </Button>
        <Stack useFlexGap sx={{ flexWrap: "wrap" }} direction="row" spacing={1}>
          {!member.is_own_profile && !member.is_deceased && member.swish_url && (
            <Button
              component="a"
              href={member.swish_url}
              variant="contained"
              color="success"
              startIcon={<Payments />}
            >
              Swisha {member.first_name}
            </Button>
          )}
          {member.is_own_profile && (
            <Button
              variant="contained"
              startIcon={<Edit />}
              onClick={() => {
                setSelfForm({
                  first_name: member.first_name,
                  last_name: member.last_name,
                  nickname: member.nickname,
                  title: member.title,
                  phone_mobile: member.phone_mobile,
                  phone_home: member.phone_home,
                  phone_work: member.phone_work,
                  address_line1: member.address_line1,
                  address_line2: member.address_line2,
                  postal_address: member.postal_address,
                  country: member.country,
                  company: member.company,
                  website: member.website,
                  wont_eat: member.wont_eat,
                  notable_skills: member.notable_skills,
                  bio: member.bio,
                  contact_method: member.private?.contact_method ?? "email",
                  receives_fracktuellt: member.private?.receives_fracktuellt ?? true,
                  personal_number: member.private?.personal_number ?? "",
                });
                setSelfEditOpen(true);
              }}
            >
              Ändra info
            </Button>
          )}
          {user?.permissions.can_manage_members && (
            <Button
              variant="outlined"
              startIcon={<ManageAccounts />}
              onClick={() => {
                setAdminForm({
                  first_name: member.first_name,
                  last_name: member.last_name,
                  nickname: member.nickname,
                  email: member.email ?? "",
                  voice_part: member.voice_part,
                  membership_status: member.membership_status,
                  start_term: member.start_term,
                  binder_number: member.binder_number,
                  member_date: member.member_date ?? "",
                  deceased_date: member.deceased_date ?? "",
                  musicum_card_type: member.private?.musicum_card_type ?? "none",
                  musicum_card_number: member.private?.musicum_card_number ?? "",
                  receives_fracktuellt: member.private?.receives_fracktuellt ?? true,
                  is_active: member.is_active,
                  member_group_ids: member.group_ids,
                });
                setAdminEditOpen(true);
              }}
            >
              Redigera medlem
            </Button>
          )}
        </Stack>
      </Stack>

      <Card sx={{ overflow: "hidden" }}>
        <Box sx={{ height: 96, bgcolor: "#132238", borderBottom: "2px solid #b88c2e" }} />
        <CardContent sx={{ pt: 0 }}>
          <Stack
            direction={{ xs: "column", sm: "row" }}
            spacing={2.5}
            sx={{ mt: -6, alignItems: { xs: "flex-start", sm: "flex-end" } }}
          >
            <Avatar
              src={member.photo_url || undefined}
              alt={member.full_name}
              sx={{
                width: 112,
                height: 112,
                fontSize: 32,
                bgcolor: "#132238",
                color: "#e3bf66",
                border: "4px solid",
                borderColor: "background.paper",
              }}
            >
              {member.first_name[0]}
              {member.last_name[0]}
            </Avatar>
            <Box sx={{ flex: 1, pb: 0.5 }}>
              <Typography variant="h4">
                {member.title ? `${member.title} ` : ""}
                {member.full_name}
                {member.nickname ? ` "${member.nickname}"` : ""}
              </Typography>
              <Stack useFlexGap direction="row" spacing={1} sx={{ mt: 1, flexWrap: "wrap" }}>
                {member.voice_part_display && (
                  <Chip size="small" color="primary" label={member.voice_part_display} />
                )}
                <Chip size="small" label={member.membership_status_display} />
                {member.is_deceased && (
                  <Chip size="small" label={`† Avliden ${member.deceased_date}`} />
                )}
                {(member.is_own_profile || user?.permissions.can_manage_members) && (
                  <Button
                    component="label"
                    size="small"
                    startIcon={<CloudUpload />}
                    disabled={photoMutation.isPending}
                  >
                    Byt porträtt
                    <input
                      type="file"
                      hidden
                      accept="image/*"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) photoMutation.mutate(file);
                      }}
                    />
                  </Button>
                )}
              </Stack>
            </Box>
          </Stack>
        </CardContent>
      </Card>

      <Grid container spacing={3}>
        <Grid size={{ xs: 12, md: 5 }}>
          <Stack spacing={3}>
            <Card>
              <CardContent>
                <Typography variant="h6" gutterBottom>
                  Kontaktuppgifter
                </Typography>
                <Stack divider={<Divider />} spacing={1}>
                  <Stack direction="row" sx={{ py: 0.5, justifyContent: "space-between" }}>
                    <Typography variant="body2" color="text.secondary">
                      E-post
                    </Typography>
                    <Typography variant="body2">{member.email || "—"}</Typography>
                  </Stack>
                  <Stack direction="row" sx={{ py: 0.5, justifyContent: "space-between" }}>
                    <Typography variant="body2" color="text.secondary">
                      Mobil
                    </Typography>
                    <Typography variant="body2">{member.phone_mobile || "—"}</Typography>
                  </Stack>
                  <Stack direction="row" sx={{ py: 0.5, justifyContent: "space-between" }}>
                    <Typography variant="body2" color="text.secondary">
                      Adress
                    </Typography>
                    <Typography variant="body2" align="right">
                      {[member.address_line1, member.postal_address].filter(Boolean).join(", ") || "—"}
                    </Typography>
                  </Stack>
                </Stack>
              </CardContent>
            </Card>

            {member.private && (
              <Card sx={{ borderColor: "secondary.main" }}>
                <CardContent>
                  <Stack direction="row" spacing={1} sx={{ mb: 1, alignItems: "center" }}>
                    <Lock fontSize="small" color="secondary" />
                    <Typography variant="h6">Privat & administrativ info</Typography>
                  </Stack>
                  <Stack divider={<Divider />} spacing={1}>
                    <Stack direction="row" sx={{ py: 0.5, justifyContent: "space-between" }}>
                      <Typography variant="body2" color="text.secondary">
                        Personnummer
                      </Typography>
                      <Typography variant="body2">{member.private.personal_number || "—"}</Typography>
                    </Stack>
                    <Stack direction="row" sx={{ py: 0.5, justifyContent: "space-between" }}>
                      <Typography variant="body2" color="text.secondary">
                        Musicum-kort
                      </Typography>
                      <Typography variant="body2">
                        {member.private.musicum_card_type_display}
                        {member.private.musicum_card_number
                          ? ` (${member.private.musicum_card_number})`
                          : ""}
                      </Typography>
                    </Stack>
                    <Stack direction="row" sx={{ py: 0.5, justifyContent: "space-between" }}>
                      <Typography variant="body2" color="text.secondary">
                        Mottar Fracktuellt
                      </Typography>
                      <Typography variant="body2">
                        {member.private.receives_fracktuellt ? "Ja" : "Nej"}
                      </Typography>
                    </Stack>
                  </Stack>
                </CardContent>
              </Card>
            )}
          </Stack>
        </Grid>

        <Grid size={{ xs: 12, md: 7 }}>
          <Stack spacing={3}>
            <Card>
              <CardContent>
                <Typography variant="h6" gutterBottom>
                  Körfakta
                </Typography>
                <Stack divider={<Divider />} spacing={1}>
                  <Stack direction="row" sx={{ py: 0.5, justifyContent: "space-between" }}>
                    <Typography variant="body2" color="text.secondary">
                      Starttermin
                    </Typography>
                    <Typography variant="body2">{member.start_term || "—"}</Typography>
                  </Stack>
                  <Stack direction="row" sx={{ py: 0.5, justifyContent: "space-between" }}>
                    <Typography variant="body2" color="text.secondary">
                      Pärmnummer
                    </Typography>
                    <Typography variant="body2">{member.binder_number || "—"}</Typography>
                  </Stack>
                  <Stack direction="row" sx={{ py: 0.5, justifyContent: "space-between" }}>
                    <Typography variant="body2" color="text.secondary">
                      Allergier / Specialkost
                    </Typography>
                    <Typography variant="body2">{member.wont_eat || "—"}</Typography>
                  </Stack>
                  {member.notable_skills && (
                    <Box sx={{ py: 0.5 }}>
                      <Typography variant="body2" color="text.secondary">
                        Särskilda färdigheter
                      </Typography>
                      <Typography variant="body2">{member.notable_skills}</Typography>
                    </Box>
                  )}
                </Stack>
              </CardContent>
            </Card>

            <Card>
              <CardContent>
                <Typography variant="h6" gutterBottom>
                  Nuvarande poster & grupper
                </Typography>
                <Stack useFlexGap sx={{ flexWrap: "wrap" }} direction="row" spacing={1}>
                  {member.active_roles.map((r, i) => (
                    <Chip key={i} color="primary" label={r.role_name} />
                  ))}
                  {member.other_groups.map((g) => (
                    <Chip key={g.id} variant="outlined" label={g.name} />
                  ))}
                  {member.active_roles.length === 0 && member.other_groups.length === 0 && (
                    <Typography variant="body2" color="text.secondary">
                      Inga aktiva poster registrerade.
                    </Typography>
                  )}
                </Stack>
              </CardContent>
            </Card>

            {member.tours.length > 0 && (
              <Card>
                <CardContent>
                  <Typography variant="h6" gutterBottom>
                    Resor & turnéer
                  </Typography>
                  <Stack useFlexGap sx={{ flexWrap: "wrap" }} direction="row" spacing={1}>
                    {member.tours.map((t) =>
                      t.event_id ? (
                        <Chip
                          key={t.group_id}
                          component={RouterLink}
                          to={`/kalender/${t.event_id}`}
                          clickable
                          color="success"
                          icon={<FlightTakeoff />}
                          label={`${t.group_name} →`}
                        />
                      ) : (
                        <Chip key={t.group_id} color="success" label={t.group_name} />
                      ),
                    )}
                  </Stack>
                </CardContent>
              </Card>
            )}
          </Stack>
        </Grid>
      </Grid>

      {/* Self-edit Dialog */}
      <Dialog open={selfEditOpen} onClose={() => setSelfEditOpen(false)} maxWidth="sm" fullWidth>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            selfSaveMutation.mutate();
          }}
        >
          <DialogTitle>Ändra min profil</DialogTitle>
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <TextField
                  label="Förnamn"
                  required
                  fullWidth
                  value={selfForm.first_name}
                  onChange={(e) => setSelfForm({ ...selfForm, first_name: e.target.value })}
                />
                <TextField
                  label="Efternamn"
                  required
                  fullWidth
                  value={selfForm.last_name}
                  onChange={(e) => setSelfForm({ ...selfForm, last_name: e.target.value })}
                />
              </Stack>
              <TextField
                label="Smeknamn"
                fullWidth
                value={selfForm.nickname}
                onChange={(e) => setSelfForm({ ...selfForm, nickname: e.target.value })}
              />
              <TextField
                label="Mobil"
                fullWidth
                value={selfForm.phone_mobile}
                onChange={(e) => setSelfForm({ ...selfForm, phone_mobile: e.target.value })}
              />
              <TextField
                label="Adress"
                fullWidth
                value={selfForm.address_line1}
                onChange={(e) => setSelfForm({ ...selfForm, address_line1: e.target.value })}
              />
              <TextField
                label="Postadress"
                fullWidth
                value={selfForm.postal_address}
                onChange={(e) => setSelfForm({ ...selfForm, postal_address: e.target.value })}
              />
              <TextField
                label="Allergier / Specialkost"
                fullWidth
                value={selfForm.wont_eat}
                onChange={(e) => setSelfForm({ ...selfForm, wont_eat: e.target.value })}
              />
              <TextField
                label="Särskilda färdigheter"
                multiline
                rows={2}
                fullWidth
                value={selfForm.notable_skills}
                onChange={(e) => setSelfForm({ ...selfForm, notable_skills: e.target.value })}
              />
              <FormControlLabel
                control={
                  <Checkbox
                    checked={selfForm.receives_fracktuellt}
                    onChange={(e) =>
                      setSelfForm({ ...selfForm, receives_fracktuellt: e.target.checked })
                    }
                  />
                }
                label="Mottar Fracktuellt"
              />
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setSelfEditOpen(false)}>Avbryt</Button>
            <Button type="submit" variant="contained" disabled={selfSaveMutation.isPending}>
              Spara
            </Button>
          </DialogActions>
        </form>
      </Dialog>

      {/* Admin-edit Dialog */}
      <Dialog open={adminEditOpen} onClose={() => setAdminEditOpen(false)} maxWidth="sm" fullWidth>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            adminSaveMutation.mutate();
          }}
        >
          <DialogTitle>Redigera medlem: {member.full_name}</DialogTitle>
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <TextField
                  label="Förnamn"
                  required
                  fullWidth
                  value={adminForm.first_name}
                  onChange={(e) => setAdminForm({ ...adminForm, first_name: e.target.value })}
                />
                <TextField
                  label="Efternamn"
                  required
                  fullWidth
                  value={adminForm.last_name}
                  onChange={(e) => setAdminForm({ ...adminForm, last_name: e.target.value })}
                />
              </Stack>
              <TextField
                label="E-post"
                type="email"
                fullWidth
                value={adminForm.email}
                onChange={(e) => setAdminForm({ ...adminForm, email: e.target.value })}
              />
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <FormControl fullWidth>
                  <InputLabel>Stämma</InputLabel>
                  <Select
                    label="Stämma"
                    value={adminForm.voice_part}
                    onChange={(e) => setAdminForm({ ...adminForm, voice_part: e.target.value })}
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
                    value={adminForm.membership_status}
                    onChange={(e) =>
                      setAdminForm({ ...adminForm, membership_status: e.target.value })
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
              {dirData && (
                <FormControl fullWidth>
                  <InputLabel>Grupper</InputLabel>
                  <Select
                    multiple
                    label="Grupper"
                    value={adminForm.member_group_ids}
                    onChange={(e) =>
                      setAdminForm({
                        ...adminForm,
                        member_group_ids: e.target.value as number[],
                      })
                    }
                  >
                    {dirData.manageable_groups.map((g) => (
                      <MenuItem key={g.id} value={g.id}>
                        {g.name}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              )}
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setAdminEditOpen(false)}>Avbryt</Button>
            <Button type="submit" variant="contained" disabled={adminSaveMutation.isPending}>
              Spara ändringar
            </Button>
          </DialogActions>
        </form>
      </Dialog>
    </Stack>
  );
};
