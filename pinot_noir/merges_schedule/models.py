from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import models

from pinot_noir.launchpad.models import Subteam


class Merge(models.Model):
    TYPE_MERGE = "merge"
    TYPE_SYNC = "sync"
    TYPE_BACKPORT = "backport"

    TYPE_CHOICES = [
        (TYPE_MERGE, "merge"),
        (TYPE_SYNC, "sync"),
        (TYPE_BACKPORT, "backport"),
    ]

    STATUS_NEW = "new"
    STATUS_PROJECTED = "projected"
    STATUS_STARTED = "started"
    STATUS_UPLOADED = "uploaded"
    STATUS_DONE = "done"

    STATUS_CHOICES = [
        (STATUS_NEW, "new"),
        (STATUS_PROJECTED, "projected"),
        (STATUS_STARTED, "started"),
        (STATUS_UPLOADED, "uploaded"),
        (STATUS_DONE, "done"),
    ]

    # Launchpad bug number - primary key
    lp_bug = models.PositiveIntegerField(primary_key=True)

    # Name of package or package group to update
    package = models.CharField(max_length=200)

    # Type of merge - merge, sync, backport, etc.
    merge_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default=TYPE_MERGE)

    # Launchpad username of assignee
    assignee = models.CharField(max_length=100, blank=True)

    # Optional foreign key to a team member's Django user.
    assignee_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="merges",
    )

    # Ubuntu release milestone the merge should be completed for
    milestone = models.CharField(max_length=100, blank=True)

    # Current status of the merge
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_NEW)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.package} ({self.merge_type}) - {self.status}"

    @property
    def assignee_subteam(self) -> Subteam | None:
        """Return the assignee's current subteam, if they have one."""
        if self.assignee_user is None:
            return None
        try:
            return self.assignee_user.subteam_membership.subteam
        except ObjectDoesNotExist:
            return None
