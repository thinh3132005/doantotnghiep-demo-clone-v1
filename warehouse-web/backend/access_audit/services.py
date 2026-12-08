"""Controlled access grants with an audit entry in the same transaction."""

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction

from inventory.models import StockLocation

from .models import (
    AuditEntry,
    StaffActionGrant,
    StaffLocationGrant,
    StaffProfile,
    StaffProfileGrant,
)


def _authorize_administrator(actor, subject, reason):
    user_model = get_user_model()
    if not isinstance(actor, user_model) or not isinstance(subject, user_model):
        raise ValueError("Actor and subject must be user accounts")
    if actor.pk is None or subject.pk is None:
        raise ValueError("Actor and subject must be saved")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("A reason is required")

    # Serialize grant changes for the same accounts, including role revocation.
    ids = sorted({actor.pk, subject.pk})
    users = (
        user_model._default_manager.select_for_update()
        .filter(pk__in=ids)
        .order_by("pk")
    )
    locked = {user.pk: user for user in users}
    if len(locked) != len(ids):
        raise ValueError("Actor or subject no longer exists")
    administrator = locked[actor.pk]
    if not administrator.is_active or not StaffProfileGrant.objects.filter(
        user=administrator, profile=StaffProfile.ADMINISTRATION
    ).exists():
        raise PermissionDenied("An assigned administrator is required")
    return administrator, locked[subject.pk], reason.strip()


def _record_change(
    *, actor, subject, action, target_kind, target_id, before, after, reason, location=None
):
    AuditEntry.objects.create(
        actor=actor,
        action=action,
        target_kind=target_kind,
        target_id=str(target_id),
        subject_user=subject,
        location=location,
        before_state=before,
        after_state=after,
        reason=reason,
    )


def _validate_action_code(action_code):
    if not isinstance(action_code, str):
        raise ValueError("Action code must be a string")
    action_code = action_code.strip()
    if (
        not action_code
        or len(action_code) > 128
        or any(character.isspace() for character in action_code)
    ):
        raise ValueError(
            "Action code must be nonempty, within 128 characters, and have no whitespace"
        )
    return action_code


@transaction.atomic
def grant_profile(*, actor, subject, profile, reason):
    administrator, subject, reason = _authorize_administrator(actor, subject, reason)
    if profile not in StaffProfile.values:
        raise ValueError("Unknown staff profile")
    if StaffProfileGrant.objects.filter(user=subject, profile=profile).exists():
        raise ValueError("Profile already granted")

    grant = StaffProfileGrant.objects.create(user=subject, profile=profile)
    _record_change(
        actor=administrator,
        subject=subject,
        action="staff_profile.granted",
        target_kind="staff_profile_grant",
        target_id=grant.pk,
        before={"profile": None},
        after={"profile": profile},
        reason=reason,
    )
    return grant


@transaction.atomic
def revoke_profile(*, actor, subject, profile, reason):
    administrator, subject, reason = _authorize_administrator(actor, subject, reason)
    if profile not in StaffProfile.values:
        raise ValueError("Unknown staff profile")
    grant = StaffProfileGrant.objects.filter(user=subject, profile=profile).first()
    if grant is None:
        raise ValueError("Profile is not granted")

    grant_id = grant.pk
    removed_actions = list(grant.action_grants.order_by("pk"))
    grant.delete()
    for action_grant in removed_actions:
        _record_change(
            actor=administrator,
            subject=subject,
            action="staff_action.revoked",
            target_kind="staff_action_grant",
            target_id=action_grant.pk,
            before={"profile": profile, "action_code": action_grant.action_code},
            after={"profile": profile, "action_code": None},
            reason=reason,
        )
    _record_change(
        actor=administrator,
        subject=subject,
        action="staff_profile.revoked",
        target_kind="staff_profile_grant",
        target_id=grant_id,
        before={"profile": profile},
        after={"profile": None},
        reason=reason,
    )


@transaction.atomic
def grant_action(*, actor, subject, profile, action_code, reason):
    administrator, subject, reason = _authorize_administrator(actor, subject, reason)
    if profile not in StaffProfile.values:
        raise ValueError("Unknown staff profile")
    action_code = _validate_action_code(action_code)
    profile_grant = StaffProfileGrant.objects.filter(
        user=subject, profile=profile
    ).first()
    if profile_grant is None:
        raise ValueError("Profile must be granted before its actions")
    if StaffActionGrant.objects.filter(
        profile_grant=profile_grant, action_code=action_code
    ).exists():
        raise ValueError("Action already granted for this profile")

    grant = StaffActionGrant.objects.create(
        profile_grant=profile_grant, action_code=action_code
    )
    _record_change(
        actor=administrator,
        subject=subject,
        action="staff_action.granted",
        target_kind="staff_action_grant",
        target_id=grant.pk,
        before={"profile": profile, "action_code": None},
        after={"profile": profile, "action_code": action_code},
        reason=reason,
    )
    return grant


@transaction.atomic
def revoke_action(*, actor, subject, profile, action_code, reason):
    administrator, subject, reason = _authorize_administrator(actor, subject, reason)
    if profile not in StaffProfile.values:
        raise ValueError("Unknown staff profile")
    action_code = _validate_action_code(action_code)
    grant = StaffActionGrant.objects.filter(
        profile_grant__user=subject,
        profile_grant__profile=profile,
        action_code=action_code,
    ).first()
    if grant is None:
        raise ValueError("Action is not granted for this profile")

    grant_id = grant.pk
    grant.delete()
    _record_change(
        actor=administrator,
        subject=subject,
        action="staff_action.revoked",
        target_kind="staff_action_grant",
        target_id=grant_id,
        before={"profile": profile, "action_code": action_code},
        after={"profile": profile, "action_code": None},
        reason=reason,
    )


@transaction.atomic
def grant_location(*, actor, subject, location, reason):
    administrator, subject, reason = _authorize_administrator(actor, subject, reason)
    if not isinstance(location, StockLocation) or location.pk is None:
        raise ValueError("Location must be a saved stock location")
    location = StockLocation.objects.select_for_update().get(pk=location.pk)
    if StaffLocationGrant.objects.filter(user=subject, location=location).exists():
        raise ValueError("Location already granted")

    grant = StaffLocationGrant.objects.create(user=subject, location=location)
    _record_change(
        actor=administrator,
        subject=subject,
        action="staff_location.granted",
        target_kind="staff_location_grant",
        target_id=grant.pk,
        before={"location_code": None},
        after={"location_code": location.code},
        reason=reason,
        location=location,
    )
    return grant


@transaction.atomic
def revoke_location(*, actor, subject, location, reason):
    administrator, subject, reason = _authorize_administrator(actor, subject, reason)
    if not isinstance(location, StockLocation) or location.pk is None:
        raise ValueError("Location must be a saved stock location")
    location = StockLocation.objects.select_for_update().get(pk=location.pk)
    grant = StaffLocationGrant.objects.filter(user=subject, location=location).first()
    if grant is None:
        raise ValueError("Location is not granted")

    grant_id = grant.pk
    grant.delete()
    _record_change(
        actor=administrator,
        subject=subject,
        action="staff_location.revoked",
        target_kind="staff_location_grant",
        target_id=grant_id,
        before={"location_code": location.code},
        after={"location_code": None},
        reason=reason,
        location=location,
    )
