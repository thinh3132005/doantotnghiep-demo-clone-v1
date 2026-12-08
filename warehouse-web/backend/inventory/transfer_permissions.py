"""Explicit transfer actions over the existing per-location profile grants."""
from access_audit.models import StaffProfile
from access_audit.policy import has_action_at_location

ACTIONS = {
    'view': ('inventory.transfer.view', {StaffProfile.MANAGEMENT, StaffProfile.POINT_OPERATIONS}),
    'create': ('inventory.transfer.create', {StaffProfile.POINT_OPERATIONS}),
    'approve': ('inventory.transfer.approve', {StaffProfile.MANAGEMENT}),
    'dispatch': ('inventory.transfer.dispatch', {StaffProfile.POINT_OPERATIONS}),
    'receive': ('inventory.transfer.receive', {StaffProfile.POINT_OPERATIONS}),
    'resolve': ('inventory.transfer.resolve', {StaffProfile.MANAGEMENT}),
    'configure': ('inventory.transfer.configure', {StaffProfile.MANAGEMENT}),
}


def allowed(user, action, location):
    code, profiles = ACTIONS[action]
    return any(has_action_at_location(user, profile, code, location) for profile in profiles)


def require(user, action, location):
    if not allowed(user, action, location):
        raise PermissionError('Không có quyền điều chuyển tại điểm này.')
