from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from pinot_noir.launchpad.models import Subteam, SubteamMembership

from .models import Review


class ReviewSubteamTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user("alice")
        self.bob = User.objects.create_user("bob")
        self.foundations = Subteam.objects.create(name="Foundations", description="One")
        self.server = Subteam.objects.create(name="Server", description="Two")
        SubteamMembership.objects.create(user=self.alice, subteam=self.foundations)
        SubteamMembership.objects.create(user=self.bob, subteam=self.server)
        self.alice_review = Review.objects.create(
            package="alice-package",
            release_version="26.10",
            mp_url="https://example.com/mp/1",
            source_branch="https://example.com/alice-branch",
            submitter="alice",
            submitter_user=self.alice,
            reviewer="bob",
            reviewer_user=self.bob,
        )
        self.no_submitter_review = Review.objects.create(
            package="outside-package",
            release_version="26.10",
            mp_url="https://example.com/mp/2",
            source_branch="https://example.com/external-branch",
            submitter="external",
            reviewer="bob",
            reviewer_user=self.bob,
        )
        self.url = reverse("reviews:index")

    def test_no_subteam_filter_when_there_are_no_subteams(self):
        Subteam.objects.all().delete()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'data-filter-type="subteam"')

    def test_filter_lists_subteams_and_rows_use_submitter_not_reviewer(self):
        response = self.client.get(self.url)

        self.assertContains(
            response,
            'data-filter-type="subteam" data-filter-value="Foundations"',
        )
        self.assertContains(response, 'data-filter-type="subteam" data-filter-value="Server"')
        self.assertContains(response, '<tr data-subteam="Foundations">')
        self.assertContains(response, '<tr data-subteam="">')
        self.assertNotContains(response, ">Subteam</th>")

        self.alice_review.refresh_from_db()
        self.no_submitter_review.refresh_from_db()
        self.assertEqual(self.alice_review.submitter_subteam, self.foundations)
        self.assertIsNone(self.no_submitter_review.submitter_subteam)
        self.assertEqual(
            self.no_submitter_review.reviewer_user.subteam_membership.subteam, self.server
        )

    def test_subteam_changes_apply_to_existing_reviews(self):
        SubteamMembership.objects.filter(user=self.alice).update(subteam=self.server)

        review = Review.objects.select_related("submitter_user__subteam_membership__subteam").get(
            pk=self.alice_review.pk
        )

        self.assertEqual(review.submitter_subteam, self.server)
