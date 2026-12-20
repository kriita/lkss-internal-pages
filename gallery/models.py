from __future__ import annotations

from django.conf import settings
from django.db import models


class PhotoAlbum(models.Model):
    """Photo album for choir concerts, tours, and social events."""

    title = models.CharField(max_length=200, verbose_name="Titel")
    description = models.TextField(blank=True, verbose_name="Beskrivning")
    event = models.ForeignKey(
        "events.Event",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="photo_albums",
        verbose_name="Kopplad händelse",
    )
    tour_group = models.ForeignKey(
        "groups.Group",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="photo_albums",
        verbose_name="Kopplad resa/turné",
    )
    cover_photo = models.ForeignKey(
        "gallery.Photo",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="Omslagsbild",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_photo_albums",
        verbose_name="Skapad av",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Fotoalbum"
        verbose_name_plural = "Fotoalbum"

    def __str__(self) -> str:
        return self.title


class Photo(models.Model):
    """An individual photo inside a PhotoAlbum."""

    album = models.ForeignKey(
        PhotoAlbum,
        on_delete=models.CASCADE,
        related_name="photos",
        verbose_name="Album",
    )
    image = models.ImageField(upload_to="gallery/%Y/%m/", verbose_name="Bild")
    caption = models.CharField(max_length=300, blank=True, verbose_name="Bildtext")
    taken_at = models.DateTimeField(null=True, blank=True, verbose_name="Tagen")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uploaded_photos",
        verbose_name="Uppladdad av",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]
        verbose_name = "Foto"
        verbose_name_plural = "Foton"

    def __str__(self) -> str:
        return self.caption or f"Foto #{self.pk} ({self.album.title})"
