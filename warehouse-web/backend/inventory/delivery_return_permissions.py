from access_audit.models import StaffProfile

from .warehouse_access import has_action, points_for


RECEIVE_ACTION = 'inventory.delivery_return.receive'
RECONCILE_ACTION = 'inventory.delivery_return.reconcile'
ACTIONS = {
    RECEIVE_ACTION: (StaffProfile.POINT_OPERATIONS, 'Thực nhận hàng trả tại quầy'),
    RECONCILE_ACTION: (StaffProfile.MANAGEMENT, 'Xác minh sai lệch và duyệt đóng thiếu hàng trả'),
}


def granted_actions(user):
    if not user.is_authenticated or not user.is_active:
        return set()
    return {action for action, (profile, _) in ACTIONS.items() if has_action(user, action, profile)}


def access(user):
    return bool(granted_actions(user)) and points_for(user).exists()
