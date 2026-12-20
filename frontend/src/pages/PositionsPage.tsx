import React, { useState } from "react";
import { Close, Edit, PersonAdd } from "@mui/icons-material";
import {
  Autocomplete,
  Avatar,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Collapse,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  IconButton,
  Stack,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link as RouterLink } from "react-router";

import { apiRequest, ApiError } from "../api/client";
import type { MemberBrief, PositionRole, PositionsOverview } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { useNotification } from "../context/NotificationContext";

export const PositionsPage: React.FC = () => {
  const { user } = useAuth();
  const { notify } = useNotification();
  const queryClient = useQueryClient();

  const [onlyVacant, setOnlyVacant] = useState(false);
  const [editRole, setEditRole] = useState<PositionRole | null>(null);
  const [selectedMember, setSelectedMember] = useState<MemberBrief | null>(null);
  const [expandedRoleIds, setExpandedRoleIds] = useState<Record<number, boolean>>({});

  const { data, isLoading } = useQuery<PositionsOverview>({
    queryKey: ["positions", onlyVacant],
    queryFn: () => apiRequest<PositionsOverview>(`/api/positions/?only_vacant=${onlyVacant}`),
  });

  const assignMutation = useMutation({
    mutationFn: ({ roleId, memberId }: { roleId: number; memberId: number }) =>
      apiRequest<{ detail: string }>(`/api/positions/${roleId}/assign`, {
        method: "POST",
        body: JSON.stringify({ member_id: memberId }),
      }),
    onSuccess: async (res) => {
      notify(res.detail);
      setSelectedMember(null);
      setEditRole(null);
      await queryClient.invalidateQueries({ queryKey: ["positions"] });
    },
    onError: (err) => {
      notify(err instanceof ApiError ? err.message : "Kunde inte tillsätta post.", "error");
    },
  });

  const endMutation = useMutation({
    mutationFn: (assignmentId: number) =>
      apiRequest<{ detail: string }>(`/api/positions/assignments/${assignmentId}/end`, {
        method: "POST",
      }),
    onSuccess: async (res) => {
      notify(res.detail);
      setEditRole(null);
      await queryClient.invalidateQueries({ queryKey: ["positions"] });
    },
    onError: (err) => {
      notify(err instanceof ApiError ? err.message : "Kunde inte avsluta mandat.", "error");
    },
  });

  if (isLoading || !data) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 8 }}>
        <CircularProgress />
      </Box>
    );
  }

  const renderRoleRow = (item: PositionRole) => {
    const isDescOpen = Boolean(expandedRoleIds[item.id]);
    return (
      <Box key={item.id} sx={{ px: 2.5, py: 2 }}>
        <Stack sx={{ alignItems: { xs: "flex-start", sm: "center" }, justifyContent: "space-between" }}
          direction={{ xs: "column", sm: "row" }}

          spacing={1.5}
        >
          <Box>
            <Stack useFlexGap sx={{ alignItems: "center", flexWrap: "wrap" }} direction="row" spacing={1}>
              <Typography variant="subtitle2">{item.name}</Typography>
              {item.short_code && (
                <Chip size="small" label={item.short_code} sx={{ fontFamily: "monospace" }} />
              )}
              {item.email_address && (
                <Typography
                  component="a"
                  href={`mailto:${item.email_address}`}
                  variant="caption"
                  color="primary"
                >
                  {item.email_address}
                </Typography>
              )}
            </Stack>
            {(item.description || item.vu_contact) && (
              <Box sx={{ mt: 0.5 }}>
                <Button
                  size="small"
                  sx={{ p: 0, minWidth: 0, fontSize: 12 }}
                  onClick={() =>
                    setExpandedRoleIds((prev) => ({ ...prev, [item.id]: !prev[item.id] }))
                  }
                >
                  {isDescOpen ? "Dölj beskrivning" : "Uppdragsbeskrivning"}
                </Button>
                <Collapse in={isDescOpen}>
                  <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 0.5 }}>
                    {item.description}
                    {item.vu_contact ? ` (Kontakt i VU: ${item.vu_contact})` : ""}
                  </Typography>
                </Collapse>
              </Box>
            )}
          </Box>

          <Stack useFlexGap sx={{ alignItems: "center", flexWrap: "wrap" }} direction="row" spacing={1}>
            {item.assignments.map((ra) => (
              <Chip
                key={ra.id}
                component={RouterLink}
                to={`/medlemmar/${ra.member.id}`}
                clickable
                color="success"
                variant="outlined"
                avatar={
                  <Avatar src={ra.member.photo_url || undefined} alt="">
                    {ra.member.first_name[0]}
                  </Avatar>
                }
                label={`${ra.member.full_name}${ra.member.voice_part ? ` (${ra.member.voice_part})` : ""}`}
              />
            ))}

            {item.is_partially_vacant ? (
              <Chip
                size="small"
                label={`${item.vacant_seats} av ${item.expected_seats} vakant`}
                sx={{ bgcolor: "action.hover", color: "text.secondary" }}
              />
            ) : item.is_vacant ? (
              <Chip
                size="small"
                label="Vakant"
                sx={{ bgcolor: "action.hover", color: "text.secondary" }}
              />
            ) : item.expected_seats === 0 && item.active_count === 0 ? (
              <Chip size="small" label="Tillsätts vid behov" variant="outlined" />
            ) : null}

            {user?.permissions.can_manage_positions && (
              <IconButton
                size="small"
                aria-label={`Redigera ${item.name}`}
                onClick={() => {
                  setEditRole(item);
                  setSelectedMember(null);
                }}
              >
                <Edit fontSize="small" />
              </IconButton>
            )}
          </Stack>
        </Stack>
      </Box>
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
              <Typography variant="h4">Poster & organisation</Typography>
              <Typography variant="body2" color="text.secondary">
                Styrelse, verkställande utskott, övriga utskott och funktionärer enligt Arbetsordning
                2027.
              </Typography>
            </Box>
            <Stack useFlexGap sx={{ flexWrap: "wrap" }} direction="row" spacing={1}>
              <Chip size="small" label={`Fasta poster: ${data.standing_role_count}`} />
              <Chip size="small" color="success" label={`Tillsatta: ${data.filled_role_count}`} />
              <Chip size="small" label={`Vakanta: ${data.vacant_role_count}`} />
            </Stack>
          </Stack>

          <Box sx={{ mt: 2, pt: 2, borderTop: 1, borderColor: "divider" }}>
            <ToggleButtonGroup
              size="small"
              exclusive
              value={onlyVacant ? "vakanta" : "alla"}
              onChange={(_, val) => {
                if (val !== null) setOnlyVacant(val === "vakanta");
              }}
            >
              <ToggleButton value="alla">Alla poster</ToggleButton>
              <ToggleButton value="vakanta">
                Endast vakanta ({data.vacant_role_count})
              </ToggleButton>
            </ToggleButtonGroup>
          </Box>
        </CardContent>
      </Card>

      {data.sections.map((section) => (
        <Card key={section.organ}>
          <Box
            sx={{
              px: 2.5,
              py: 1.75,
              borderBottom: 1,
              borderColor: "divider",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              flexWrap: "wrap",
              gap: 1,
            }}
          >
            <Stack sx={{ alignItems: "center" }} direction="row" spacing={1}>
              <Typography variant="h6">{section.title}</Typography>
              {section.short_code && <Chip size="small" label={section.short_code} />}
              {section.email_address && (
                <Chip
                  size="small"
                  component="a"
                  href={`mailto:${section.email_address}`}
                  clickable
                  label={section.email_address}
                />
              )}
            </Stack>
            {section.vu_contact && (
              <Typography variant="caption" color="text.secondary">
                Kontakt i VU: <strong>{section.vu_contact}</strong>
              </Typography>
            )}
          </Box>
          <Stack divider={<Divider />}>{section.core_roles.map(renderRoleRow)}</Stack>
          {section.associated_roles.length > 0 && (
            <>
              <Box sx={{ px: 2.5, py: 1, bgcolor: "action.hover" }}>
                <Typography variant="overline" color="text.secondary" sx={{ fontWeight: 700 }}>
                  {section.associated_label || "Övriga poster"}
                </Typography>
              </Box>
              <Stack divider={<Divider />}>{section.associated_roles.map(renderRoleRow)}</Stack>
            </>
          )}
        </Card>
      ))}

      <Dialog open={Boolean(editRole)} onClose={() => setEditRole(null)} maxWidth="xs" fullWidth>
        <DialogTitle>Redigera post: {editRole?.name}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            {editRole && editRole.assignments.length > 0 && (
              <Box>
                <Typography variant="caption" color="text.secondary" sx={{ display: "block", mb: 1 }}>
                  Nuvarande innehavare (klicka ✕ för att avsluta mandat)
                </Typography>
                <Stack useFlexGap sx={{ flexWrap: "wrap" }} direction="row" spacing={1}>
                  {editRole.assignments.map((ra) => (
                    <Chip
                      key={ra.id}
                      label={ra.member.full_name}
                      onDelete={() => endMutation.mutate(ra.id)}
                      deleteIcon={<Close />}
                    />
                  ))}
                </Stack>
              </Box>
            )}
            <Autocomplete
              options={data.active_members}
              getOptionLabel={(m) => `${m.full_name}${m.voice_part ? ` (${m.voice_part})` : ""}`}
              value={selectedMember}
              onChange={(_, val) => setSelectedMember(val)}
              renderInput={(params) => <TextField {...params} label="Tillsätt medlem" />}
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setEditRole(null)}>Stäng</Button>
          <Button
            variant="contained"
            startIcon={<PersonAdd />}
            disabled={!selectedMember || !editRole || assignMutation.isPending}
            onClick={() => {
              if (editRole && selectedMember) {
                assignMutation.mutate({ roleId: editRole.id, memberId: selectedMember.id });
              }
            }}
          >
            Tillsätt
          </Button>
        </DialogActions>
      </Dialog>
    </Stack>
  );
};
