import React, { useEffect, useState } from "react";
import {
  ArrowBack,
  ChevronLeft,
  ChevronRight,
  Close,
  CloudUpload,
  Delete,
  Star,
} from "@mui/icons-material";
import {
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Grid,
  IconButton,
  Stack,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link as RouterLink, useNavigate, useParams } from "react-router";

import { apiRequest, ApiError } from "../api/client";
import type { PhotoAlbumDetail } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { useNotification } from "../context/NotificationContext";

export const AlbumDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const { notify } = useNotification();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [lightboxIdx, setLightboxIdx] = useState<number | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [caption, setCaption] = useState("");
  const [selectedFiles, setSelectedFiles] = useState<FileList | null>(null);

  const { data: album, isLoading } = useQuery<PhotoAlbumDetail>({
    queryKey: ["gallery", "album", id],
    queryFn: () => apiRequest<PhotoAlbumDetail>(`/api/gallery/albums/${id}`),
  });

  useEffect(() => {
    if (lightboxIdx === null || !album) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight") {
        setLightboxIdx((prev) =>
          prev === null ? null : (prev + 1) % album.photos.length,
        );
      } else if (e.key === "ArrowLeft") {
        setLightboxIdx((prev) =>
          prev === null ? null : (prev - 1 + album.photos.length) % album.photos.length,
        );
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [lightboxIdx, album]);

  const uploadMutation = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      if (selectedFiles) {
        Array.from(selectedFiles).forEach((file) => fd.append("files", file));
      }
      fd.append("caption", caption);
      return apiRequest<PhotoAlbumDetail>(`/api/gallery/albums/${id}/photos`, {
        method: "POST",
        body: fd,
      });
    },
    onSuccess: async () => {
      notify("Bilderna har laddats upp.");
      setUploadOpen(false);
      setCaption("");
      setSelectedFiles(null);
      await queryClient.invalidateQueries({ queryKey: ["gallery", "album", id] });
      await queryClient.invalidateQueries({ queryKey: ["gallery", "albums"] });
    },
    onError: (err) => {
      notify(err instanceof ApiError ? err.message : "Uppladdning misslyckades.", "error");
    },
  });

  const coverMutation = useMutation({
    mutationFn: (photoId: number) =>
      apiRequest(`/api/gallery/albums/${id}/cover/${photoId}`, { method: "POST" }),
    onSuccess: async () => {
      notify("Omslagsbild uppdaterad.");
      await queryClient.invalidateQueries({ queryKey: ["gallery", "album", id] });
      await queryClient.invalidateQueries({ queryKey: ["gallery", "albums"] });
    },
  });

  const deletePhotoMutation = useMutation({
    mutationFn: (photoId: number) => apiRequest(`/api/gallery/photos/${photoId}`, { method: "DELETE" }),
    onSuccess: async () => {
      notify("Bilden har tagits bort.");
      setLightboxIdx(null);
      await queryClient.invalidateQueries({ queryKey: ["gallery", "album", id] });
      await queryClient.invalidateQueries({ queryKey: ["gallery", "albums"] });
    },
  });

  const deleteAlbumMutation = useMutation({
    mutationFn: () => apiRequest(`/api/gallery/albums/${id}`, { method: "DELETE" }),
    onSuccess: async () => {
      notify("Albumet har tagits bort.");
      await queryClient.invalidateQueries({ queryKey: ["gallery", "albums"] });
      navigate("/fotogalleri");
    },
  });

  if (isLoading || !album) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 8 }}>
        <CircularProgress />
      </Box>
    );
  }

  const activePhoto = lightboxIdx !== null ? album.photos[lightboxIdx] : null;

  return (
    <Stack spacing={3}>
      <Stack useFlexGap sx={{ alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 1 }} direction="row">
        <Button component={RouterLink} to="/fotogalleri" startIcon={<ArrowBack />} variant="outlined">
          Alla album
        </Button>
        <Stack direction="row" spacing={1}>
          <Button
            variant="contained"
            startIcon={<CloudUpload />}
            onClick={() => setUploadOpen(true)}
          >
            Ladda upp bilder
          </Button>
          {user?.permissions.can_manage_gallery && (
            <Button
              variant="outlined"
              color="error"
              startIcon={<Delete />}
              onClick={() => {
                if (window.confirm("Vill du ta bort hela albumet?")) {
                  deleteAlbumMutation.mutate();
                }
              }}
            >
              Ta bort album
            </Button>
          )}
        </Stack>
      </Stack>

      <Card>
        <CardContent>
          <Typography variant="h4">{album.title}</Typography>
          {album.description && (
            <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
              {album.description}
            </Typography>
          )}
          <Stack useFlexGap direction="row" spacing={1} sx={{ mt: 1.5, flexWrap: "wrap" }}>
            <Chip size="small" label={`${album.photos.length} bilder`} />
            {album.event_id && album.event_title && (
              <Chip
                size="small"
                component={RouterLink}
                to={`/kalender/${album.event_id}`}
                clickable
                label={`Händelse: ${album.event_title}`}
              />
            )}
            {album.tour_group_name && (
              <Chip size="small" color="secondary" label={album.tour_group_name} />
            )}
          </Stack>
        </CardContent>
      </Card>

      <Grid container spacing={2}>
        {album.photos.map((photo, idx) => (
          <Grid key={photo.id} size={{ xs: 12, sm: 6, md: 4 }}>
            <Card sx={{ overflow: "hidden", position: "relative" }}>
              <Box
                component="img"
                src={photo.image_url}
                alt={photo.caption || album.title}
                onClick={() => setLightboxIdx(idx)}
                sx={{
                  width: "100%",
                  height: 220,
                  objectFit: "cover",
                  display: "block",
                  cursor: "pointer",
                  transition: "transform 200ms ease",
                  "&:hover": { transform: "scale(1.02)" },
                }}
              />
              <Box
                sx={{
                  p: 1.5,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 1,
                }}
              >
                <Typography variant="body2" noWrap>
                  {photo.caption || "Utan bildtext"}
                </Typography>
                <Stack direction="row" spacing={0.5}>
                  {user?.permissions.can_manage_gallery && (
                    <Tooltip title="Använd som omslagsbild">
                      <IconButton
                        size="small"
                        color={album.cover_photo_id === photo.id ? "secondary" : "default"}
                        onClick={() => coverMutation.mutate(photo.id)}
                      >
                        <Star fontSize="small" />
                      </IconButton>
                    </Tooltip>
                  )}
                  {photo.can_delete && (
                    <IconButton
                      size="small"
                      color="error"
                      onClick={() => deletePhotoMutation.mutate(photo.id)}
                    >
                      <Delete fontSize="small" />
                    </IconButton>
                  )}
                </Stack>
              </Box>
            </Card>
          </Grid>
        ))}
      </Grid>

      {/* Fullscreen Lightbox Dialog */}
      <Dialog
        open={Boolean(activePhoto)}
        onClose={() => setLightboxIdx(null)}
        maxWidth="lg"
        fullWidth
      >
        {activePhoto && (
          <>
            <DialogTitle sx={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <Typography variant="subtitle1">{activePhoto.caption || album.title}</Typography>
              <IconButton onClick={() => setLightboxIdx(null)} aria-label="Stäng">
                <Close />
              </IconButton>
            </DialogTitle>
            <DialogContent sx={{ textAlign: "center", bgcolor: "#0b0f17", p: 2, position: "relative" }}>
              <Box
                component="img"
                src={activePhoto.image_url}
                alt={activePhoto.caption || album.title}
                sx={{ maxHeight: "72vh", maxWidth: "100%", objectFit: "contain", mx: "auto" }}
              />
              {album.photos.length > 1 && (
                <>
                  <IconButton
                    onClick={() =>
                      setLightboxIdx(
                        (prev) => (prev === null ? 0 : (prev - 1 + album.photos.length) % album.photos.length),
                      )
                    }
                    sx={{
                      position: "absolute",
                      left: 12,
                      top: "50%",
                      transform: "translateY(-50%)",
                      bgcolor: "rgba(0,0,0,0.55)",
                      color: "#fff",
                    }}
                  >
                    <ChevronLeft />
                  </IconButton>
                  <IconButton
                    onClick={() =>
                      setLightboxIdx(
                        (prev) => (prev === null ? 0 : (prev + 1) % album.photos.length),
                      )
                    }
                    sx={{
                      position: "absolute",
                      right: 12,
                      top: "50%",
                      transform: "translateY(-50%)",
                      bgcolor: "rgba(0,0,0,0.55)",
                      color: "#fff",
                    }}
                  >
                    <ChevronRight />
                  </IconButton>
                </>
              )}
            </DialogContent>
          </>
        )}
      </Dialog>

      {/* Multi-file upload Dialog */}
      <Dialog open={uploadOpen} onClose={() => setUploadOpen(false)} maxWidth="xs" fullWidth>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            uploadMutation.mutate();
          }}
        >
          <DialogTitle>Ladda upp bilder</DialogTitle>
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <Button variant="outlined" component="label" startIcon={<CloudUpload />}>
                {selectedFiles?.length
                  ? `${selectedFiles.length} fil(er) valda`
                  : "Välj bildfiler (PNG/JPEG/WebP)"}
                <input
                  type="file"
                  hidden
                  multiple
                  accept="image/*"
                  onChange={(e) => setSelectedFiles(e.target.files)}
                />
              </Button>
              <TextField
                label="Bildtext (valfritt)"
                fullWidth
                value={caption}
                onChange={(e) => setCaption(e.target.value)}
              />
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setUploadOpen(false)}>Avbryt</Button>
            <Button
              type="submit"
              variant="contained"
              disabled={!selectedFiles?.length || uploadMutation.isPending}
            >
              Ladda upp
            </Button>
          </DialogActions>
        </form>
      </Dialog>
    </Stack>
  );
};
