from django.contrib import admin

from .models import ReviewMarker, Subteam, SubteamMembership, UbuntuRelease


@admin.register(ReviewMarker)
class ReviewMarkerAdmin(admin.ModelAdmin):
    list_display = ("username",)
    search_fields = ("username",)


@admin.register(Subteam)
class SubteamAdmin(admin.ModelAdmin):
    list_display = ("name", "description")
    search_fields = ("name", "description")


@admin.register(SubteamMembership)
class SubteamMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "subteam")
    list_filter = ("subteam",)
    search_fields = ("user__username", "subteam__name")


@admin.register(UbuntuRelease)
class UbuntuReleaseAdmin(admin.ModelAdmin):
    list_display = ("adjective", "animal", "version", "status")
    search_fields = ("adjective", "animal", "version", "status")
