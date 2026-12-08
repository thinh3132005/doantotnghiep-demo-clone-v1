"""A narrow, deny-by-default check for an assigned profile at one stock location."""

from django.contrib.auth import get_user_model

from inventory.models import StockLocation

from .models import (
    StaffActionGrant,
    StaffLocationGrant,
    StaffProfile,
    StaffProfileGrant,
)


def has_profile_at_location(user, profile, location):
    """Check account, profile and point scope; callers must also check the action."""

    if not isinstance(user, get_user_model()) or user.pk is None or not user.is_active:
        return False
    if profile not in StaffProfile.values:
        return False
    if not isinstance(location, StockLocation) or location.pk is None:
        return False
    return StaffProfileGrant.objects.filter(
        user=user, profile=profile
    ).exists() and StaffLocationGrant.objects.filter(
        user=user, location=location
    ).exists()


def has_action_at_location(user, profile, action_code, location):
    """Require an explicit action grant as well as profile and point scope."""

    if (
        not isinstance(action_code, str)
        or not action_code
        or any(character.isspace() for character in action_code)
    ):
        return False
    if not has_profile_at_location(user, profile, location):
        return False
    return StaffActionGrant.objects.filter(
        profile_grant__user=user,
        profile_grant__profile=profile,
        action_code=action_code,
    ).exists()
