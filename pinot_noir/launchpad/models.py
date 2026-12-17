from django.conf import settings
from django.db import models


class Subteam(models.Model):
    """A named group that a team member can optionally belong to."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField()

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class SubteamMembership(models.Model):
    """The optional subteam assignment for one Django user."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="subteam_membership",
    )
    subteam = models.ForeignKey(
        Subteam,
        on_delete=models.CASCADE,
        related_name="memberships",
    )

    class Meta:
        verbose_name = "Subteam membership"
        verbose_name_plural = "Subteam memberships"

    def __str__(self) -> str:
        return f"{self.user} in {self.subteam}"


class ReviewMarker(models.Model):
    """A Launchpad user or team whose assignment marks a review for the board."""

    username = models.CharField(max_length=100, primary_key=True)

    class Meta:
        verbose_name = "Review marker"
        verbose_name_plural = "Review markers"

    def __str__(self) -> str:
        return self.username


class UbuntuRelease(models.Model):
    """Ubuntu release model."""

    STATUS_DEVEL = "devel"
    STATUS_SUPPORTED = "supported"
    STATUS_EXTENDED_SUPPORT = "esm"
    STATUS_END_OF_LIFE = "eol"

    STATUS_CHOICES = [
        (STATUS_DEVEL, "devel"),
        (STATUS_SUPPORTED, "supported"),
        (STATUS_EXTENDED_SUPPORT, STATUS_EXTENDED_SUPPORT),
        (STATUS_END_OF_LIFE, STATUS_END_OF_LIFE),
    ]

    # Release name
    adjective = models.CharField(max_length=30, unique=True)
    animal = models.CharField(max_length=30, unique=True)

    # Release version - 2X.XX
    version = models.CharField(max_length=10, blank=True)

    # Release status
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_DEVEL)

    class Meta:
        verbose_name = "Ubuntu release"
        verbose_name_plural = "Ubuntu releases"

    def __str__(self) -> str:
        return self.adjective
