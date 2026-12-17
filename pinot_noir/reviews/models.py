from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import models

from pinot_noir.launchpad.models import Subteam


class Review(models.Model):
    STATUS_NEEDS_REVIEW = "Needs Review"
    STATUS_WORK_IN_PROGRESS = "Work in Progress"
    STATUS_TEAM_APPROVED = "Team Approved"
    STATUS_COMMUNITY_APPROVED = "Community Approved"
    STATUS_APPROVED = "Approved"
    STATUS_NEEDS_FIXING = "Needs Fixing"
    STATUS_NEEDS_INFORMATION = "Needs Information"

    STATUS_CHOICES = [
        (STATUS_NEEDS_REVIEW, STATUS_NEEDS_REVIEW),
        (STATUS_WORK_IN_PROGRESS, STATUS_WORK_IN_PROGRESS),
        (STATUS_TEAM_APPROVED, STATUS_TEAM_APPROVED),
        (STATUS_COMMUNITY_APPROVED, STATUS_COMMUNITY_APPROVED),
        (STATUS_APPROVED, STATUS_APPROVED),
        (STATUS_NEEDS_FIXING, STATUS_NEEDS_FIXING),
        (STATUS_NEEDS_INFORMATION, STATUS_NEEDS_INFORMATION),
    ]

    package = models.CharField(max_length=200)
    release_version = models.CharField(max_length=50, blank=True)
    mp_url = models.URLField(max_length=500)

    reviewer = models.CharField(max_length=100, blank=True)
    reviewer_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_reviews",
    )

    submitter = models.CharField(max_length=100, blank=True)
    submitter_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submitted_reviews",
    )

    source_branch = models.CharField(max_length=500, blank=True)
    lines_added = models.IntegerField(null=True, blank=True)
    lines_removed = models.IntegerField(null=True, blank=True)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_NEEDS_REVIEW)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        if self.release_version:
            return f"{self.package} ({self.release_version}) - {self.status}"
        return f"{self.package} - {self.status}"

    @property
    def source_branch_short(self) -> str:
        if not self.source_branch:
            return ""
        return self.source_branch.rsplit("/", 1)[-1]

    @property
    def submitter_subteam(self) -> Subteam | None:
        """Return the submitter's current subteam, if they have one."""
        if self.submitter_user is None:
            return None
        try:
            return self.submitter_user.subteam_membership.subteam
        except ObjectDoesNotExist:
            return None
