import React, { useState } from "react";
import { Add, PhotoLibrary } from "@mui/icons-material";
import {
  Box,
  Button,
  Card,
  CardActionArea,
  CardContent,
  CardMedia,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Grid2 as Grid,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link as RouterLink, useNavigate } from "react-router-dom";

import { apiRequest, ApiError } from "../api/client";
import type { PhotoAlbumDetail, PhotoAlbumListItem } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { useNotification } from "../context/NotificationContext";

export const GalleryPage: React.FC = () => {
  const { user } = useAuth();
  const { notify } = useNotification();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({ title: "", description: "" });

  const { data: albums, isLoading } = useQuery<PhotoAlbumListItem[]>({
    queryKey: ["gallery", "albums"],
    queryFn: () => apiRequest<PhotoAlbumListItem[]>("/api/gallery/albums"),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiRequest<PhotoAlbumDetail>("/api/gallery/albums", {
        method: "POST",
        body: JSON.stringify(form),
      }),
    onSuccess: async (created) => {
      notify("Fotoalbumet har skapats.");
      setCreateOpen(false);
      setForm({ title: "", description: "" });
      await queryClient.invalidateQueries({ queryKey: ["gallery", "albums"] });
      navigate(`/fotogalleri/${created.id}`);
    },
    onError: (err) => {
      notify(err instanceof ApiError ? err.message : "Kunde inte skapa album.", "error");
    },
  });

  if (isLoading || !albums) {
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
          <Stack
            direction={{ xs: "column", sm: "row" }}
            justifyContent="space-between"
            alignItems={{ xs: "flex-start", sm: "center" }}
            spacing={2}
          >
            <Box>
              <Typography variant="h4">Fotogalleri</Typography>
              <Typography variant="body2" color="text.secondary">
                Bilder från konserter, turnéer och körfester.
              </Typography>
            </Box>
            {user?.permissions.can_manage_gallery && (
              <Button
                variant="contained"
                startIcon={<Add />}
                onClick={() => setCreateOpen(true)}
              >
                Nytt album
              </Button>
            )}
          </Stack>
        </CardContent>
      </Card>

      <Grid container spacing={2.5}>
        {albums.map((album) => (
          <Grid key={album.id} size={{ xs: 12, sm: 6, md: 4 }}>
            <Card sx={{ height: "100%", display: "flex", flexDirection: "column" }}>
              <CardActionArea
                component={RouterLink}
                to={`/fotogalleri/${album.id}`}
                sx={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "stretch" }}
              >
                {album.cover_url ? (
                  <CardMedia
                    component="img"
                    height={190}
                    image={album.cover_url}
                    alt={album.title}
                    sx={{ objectFit: "cover" }}
                  />
                ) : (
                  <Box
                    sx={{
                      height: 190,
                      bgcolor: "action.hover",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                    }}
                  >
                    <PhotoLibrary sx={{ fontSize: 48, color: "text.disabled" }} />
                  </Box>
                )}
                <CardContent sx={{ flex: 1 }}>
                  <Typography variant="h6" gutterBottom>
                    {album.title}
                  </Typography>
                  {album.description && (
                    <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
                      {album.description}
                    </Typography>
                  )}
                  <Stack direction="row" spacing={1} flexWrap="wrap">
                    <Chip size="small" label={`${album.photo_count} bilder`} />
                    {album.tour_group_name && (
                      <Chip size="small" color="secondary" label={album.tour_group_name} />
                    )}
                  </Stack>
                </CardContent>
              </CardActionArea>
            </Card>
          </Grid>
        ))}
      </Grid>

      <Dialog open={createOpen} onClose={() => setCreateOpen(false)} maxWidth="sm" fullWidth>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate();
          }}
        >
          <DialogTitle>Skapa nytt fotoalbum</DialogTitle>
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <TextField
                label="Titel"
                required
                fullWidth
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
              />
              <TextField
                label="Beskrivning"
                fullWidth
                multiline
                rows={3}
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
              />
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setCreateOpen(false)}>Avbryt</Button>
            <Button type="submit" variant="contained" disabled={createMutation.isPending}>
              Skapa
            </Button>
          </DialogActions>
        </form>
      </Dialog>
    </Stack>
  );
};
