from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from apps.accounts.models import AdminProfile
from apps.accounts.services import (
    create_team_member,
    get_admin_profile,
    toggle_team_member_active,
    update_team_member,
)

User = get_user_model()


class ThreeTierRBACServiceTests(TestCase):
    def setUp(self):
        self.super_user = User.objects.create_superuser(
            username="super1", email="s@example.com", password="StrongPass!123"
        )
        self.super_profile = get_admin_profile(self.super_user)

        self.admin_profile = create_team_member(
            actor_profile=self.super_profile,
            username="admin1",
            email="a@example.com",
            first_name="A",
            last_name="One",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={
                "can_manage_products": True,
                "can_manage_categories": True,
                "can_manage_orders": False,
            },
        )

    def test_super_admin_has_unrestricted_access_and_can_create_all_tiers(self):
        self.assertTrue(self.super_profile.is_super_admin)
        self.assertTrue(self.super_profile.has_module_permission("can_manage_orders"))
        self.assertTrue(self.super_profile.has_module_permission("can_manage_activities"))

        super2 = create_team_member(
            actor_profile=self.super_profile,
            username="super2",
            email="",
            first_name="",
            last_name="",
            password="StrongPass!123",
            role=AdminProfile.Role.SUPER_ADMIN,
            permissions={},
        )
        self.assertTrue(super2.is_super_admin)
        self.assertTrue(super2.user.is_superuser)

    def test_admin_can_create_assistant_with_subset_of_own_permissions_only(self):
        assistant = create_team_member(
            actor_profile=self.admin_profile,
            username="assistant1",
            email="",
            first_name="",
            last_name="",
            password="StrongPass!123",
            role=AdminProfile.Role.ASSISTANT,
            permissions={"can_manage_products": True},
        )
        self.assertTrue(assistant.is_assistant)
        self.assertTrue(assistant.has_module_permission("can_manage_products"))
        self.assertFalse(assistant.has_module_permission("can_manage_orders"))

        # Admin cannot grant a permission they do not hold themselves
        with self.assertRaises(ValidationError):
            create_team_member(
                actor_profile=self.admin_profile,
                username="assistant_escalate",
                email="",
                first_name="",
                last_name="",
                password="StrongPass!123",
                role=AdminProfile.Role.ASSISTANT,
                permissions={"can_manage_orders": True},
            )

    def test_admin_cannot_create_or_manage_admin_or_super_admin(self):
        with self.assertRaises(PermissionDenied):
            create_team_member(
                actor_profile=self.admin_profile,
                username="admin_by_admin",
                email="",
                first_name="",
                last_name="",
                password="StrongPass!123",
                role=AdminProfile.Role.ADMIN,
                permissions={"can_manage_products": True},
            )

        other_admin = create_team_member(
            actor_profile=self.super_profile,
            username="admin2",
            email="",
            first_name="",
            last_name="",
            password="StrongPass!123",
            role=AdminProfile.Role.ADMIN,
            permissions={"can_manage_products": True},
        )

        with self.assertRaises(PermissionDenied):
            toggle_team_member_active(
                actor_profile=self.admin_profile,
                target_profile=other_admin,
            )

        with self.assertRaises(PermissionDenied):
            update_team_member(
                actor_profile=self.admin_profile,
                target_profile=self.super_profile,
                email="",
                first_name="",
                last_name="",
                role=AdminProfile.Role.SUPER_ADMIN,
                permissions={},
                is_active=True,
            )

    def test_cannot_deactivate_self_or_last_super_admin(self):
        with self.assertRaises(ValidationError):
            toggle_team_member_active(
                actor_profile=self.super_profile,
                target_profile=self.super_profile,
            )
