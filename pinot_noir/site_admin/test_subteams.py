from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from pinot_noir.launchpad.models import Subteam, SubteamMembership


class SubteamAdminTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user("alice", is_staff=True)
        self.bob = User.objects.create_user("bob")
        self.client.force_login(self.alice)
        self.url = reverse("site_admin:team")

    def add_subteam(self, name="Foundations", description="Foundations packages"):
        return self.client.post(
            self.url,
            {
                "action": "subteam-add",
                "subteam-name": name,
                "subteam-description": description,
            },
            follow=True,
        )

    def assign(self, username="bob", subteam=""):
        return self.client.post(
            self.url,
            {
                "action": "subteam-assign",
                "username": username,
                "subteam": subteam,
            },
            follow=True,
        )

    def test_requires_staff(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.assertEqual(
            self.client.post(
                self.url,
                {"action": "subteam-add", "subteam-name": "Foundations"},
            ).status_code,
            302,
        )
        self.assertEqual(Subteam.objects.count(), 0)

    def test_add_subteam_trims_name_and_description(self):
        response = self.add_subteam("  Foundations  ", "  Foundations packages  ")

        self.assertContains(response, "Added subteam Foundations.")
        subteam = Subteam.objects.get()
        self.assertEqual(subteam.name, "Foundations")
        self.assertEqual(subteam.description, "Foundations packages")

    def test_name_and_description_are_required(self):
        response = self.add_subteam("  ", "  ")

        self.assertContains(response, "This field is required.", count=2)
        self.assertEqual(Subteam.objects.count(), 0)

    def test_duplicate_name_is_rejected_without_touching_original(self):
        original = Subteam.objects.create(name="Foundations", description="Original")
        response = self.add_subteam("Foundations", "Replacement")

        self.assertContains(response, "Subteam with this Name already exists.")
        self.assertEqual(Subteam.objects.count(), 1)
        original.refresh_from_db()
        self.assertEqual(original.description, "Original")

    def test_remove_subteam_removes_only_its_memberships(self):
        foundations = Subteam.objects.create(name="Foundations", description="One")
        server = Subteam.objects.create(name="Server", description="Two")
        SubteamMembership.objects.create(user=self.alice, subteam=foundations)
        SubteamMembership.objects.create(user=self.bob, subteam=server)

        response = self.client.post(
            self.url,
            {"action": "subteam-remove", "subteam_id": foundations.pk},
            follow=True,
        )

        self.assertContains(response, "Removed subteam Foundations.")
        self.assertFalse(Subteam.objects.filter(pk=foundations.pk).exists())
        self.assertFalse(SubteamMembership.objects.filter(user=self.alice).exists())
        self.assertEqual(SubteamMembership.objects.get(user=self.bob).subteam, server)
        self.alice.refresh_from_db()
        self.bob.refresh_from_db()
        self.assertTrue(self.alice.is_active)
        self.assertTrue(self.bob.is_active)

    def test_assignment_is_optional_and_can_be_changed_and_cleared(self):
        foundations = Subteam.objects.create(name="Foundations", description="One")
        server = Subteam.objects.create(name="Server", description="Two")
        self.assertFalse(SubteamMembership.objects.filter(user=self.bob).exists())

        response = self.assign(subteam=foundations.pk)
        self.assertContains(response, "Assigned bob to Foundations.")
        self.assertEqual(SubteamMembership.objects.get(user=self.bob).subteam, foundations)

        response = self.assign(subteam=server.pk)
        self.assertContains(response, "Assigned bob to Server.")
        self.assertEqual(SubteamMembership.objects.filter(user=self.bob).count(), 1)
        self.assertEqual(SubteamMembership.objects.get(user=self.bob).subteam, server)

        response = self.assign()
        self.assertContains(response, "Removed bob&#x27;s subteam.")
        self.assertFalse(SubteamMembership.objects.filter(user=self.bob).exists())

    def test_invalid_assignment_leaves_existing_membership_untouched(self):
        foundations = Subteam.objects.create(name="Foundations", description="One")
        membership = SubteamMembership.objects.create(user=self.bob, subteam=foundations)

        response = self.assign(subteam="not-a-number")
        self.assertContains(response, "That subteam no longer exists.")
        membership.refresh_from_db()
        self.assertEqual(membership.subteam, foundations)

        response = self.assign(username="missing", subteam=foundations.pk)
        self.assertContains(response, "That team member no longer exists.")
        self.assertEqual(SubteamMembership.objects.count(), 1)

    def test_deactivating_team_member_preserves_subteam(self):
        foundations = Subteam.objects.create(name="Foundations", description="One")
        SubteamMembership.objects.create(user=self.bob, subteam=foundations)

        self.client.post(
            self.url,
            {"role": "team", "action": "remove", "username": "bob"},
        )

        self.bob.refresh_from_db()
        self.assertFalse(self.bob.is_active)
        self.assertEqual(SubteamMembership.objects.get(user=self.bob).subteam, foundations)

    def test_assignment_controls_only_appear_when_subteams_exist(self):
        response = self.client.get(self.url)
        self.assertNotContains(response, 'value="subteam-assign"')
        self.assertNotContains(response, "No subteam</option>")

        foundations = Subteam.objects.create(name="Foundations", description="One")
        SubteamMembership.objects.create(user=self.bob, subteam=foundations)
        response = self.client.get(self.url)
        self.assertContains(response, 'value="subteam-assign"', count=2)
        self.assertContains(response, f'id="subteam-for-{self.bob.pk}"')
        self.assertContains(
            response,
            f'<option value="{foundations.pk}" selected>Foundations</option>',
        )
