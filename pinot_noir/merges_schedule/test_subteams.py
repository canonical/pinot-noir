from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from pinot_noir.launchpad.models import Subteam, SubteamMembership

from .models import Merge


class MergeSubteamTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user("alice")
        self.bob = User.objects.create_user("bob")
        self.foundations = Subteam.objects.create(name="Foundations", description="One")
        self.server = Subteam.objects.create(name="Server", description="Two")
        SubteamMembership.objects.create(user=self.alice, subteam=self.foundations)
        self.alice_merge = Merge.objects.create(
            lp_bug=1,
            package="alice-package",
            assignee="alice",
            assignee_user=self.alice,
        )
        self.bob_merge = Merge.objects.create(
            lp_bug=2,
            package="bob-package",
            assignee="bob",
            assignee_user=self.bob,
        )
        self.url = reverse("merges_schedule:index")

    def test_no_subteam_filter_when_there_are_no_subteams(self):
        Subteam.objects.all().delete()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'data-filter-type="subteam"')

    def test_filter_lists_subteams_and_rows_use_assignee_membership(self):
        SubteamMembership.objects.create(user=self.bob, subteam=self.server)

        response = self.client.get(self.url)

        self.assertContains(
            response,
            'data-filter-type="subteam" data-filter-value="Foundations"',
        )
        self.assertContains(response, 'data-filter-type="subteam" data-filter-value="Server"')
        self.assertContains(response, '<tr data-subteam="Foundations">')
        self.assertContains(response, '<tr data-subteam="Server">')
        self.assertNotContains(response, ">Subteam</th>")

    def test_merge_without_assignee_subteam_has_empty_subteam(self):
        response = self.client.get(self.url)

        self.bob_merge.refresh_from_db()
        self.assertIsNone(self.bob_merge.assignee_subteam)
        self.assertContains(response, '<tr data-subteam="">')

    def test_subteam_changes_apply_to_existing_merges(self):
        self.assertEqual(self.alice_merge.assignee_subteam, self.foundations)
        SubteamMembership.objects.filter(user=self.alice).update(subteam=self.server)

        merge = Merge.objects.select_related("assignee_user__subteam_membership__subteam").get(
            pk=self.alice_merge.pk
        )

        self.assertEqual(merge.assignee_subteam, self.server)
