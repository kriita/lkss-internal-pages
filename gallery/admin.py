from django.contrib import admin

from gallery.models import Photo, PhotoAlbum


class PhotoInline(admin.TabularInline):
    model = Photo
    extra = 0
    autocomplete_fields = ("uploaded_by",)


@admin.register(PhotoAlbum)
class PhotoAlbumAdmin(admin.ModelAdmin):
    list_display = ("title", "event", "tour_group", "created_by", "created_at")
    search_fields = ("title", "description")
    autocomplete_fields = ("event", "tour_group", "created_by", "cover_photo")
    inlines = (PhotoInline,)


@admin.register(Photo)
class PhotoAdmin(admin.ModelAdmin):
    list_display = ("__str__", "album", "uploaded_by", "created_at")
    list_filter = ("album",)
    search_fields = ("caption", "album__title")
    autocomplete_fields = ("album", "uploaded_by")
