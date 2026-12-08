from access_audit.models import StaffActionGrant, StaffLocationGrant, StaffProfile


RECEIVE_ACTION = 'inventory.delivery_return.receive'
RECONCILE_ACTION = 'inventory.delivery_return.reconcile'
ACTIONS = {
    RECEIVE_ACTION: (StaffProfile.POINT_OPERATIONS, 'Thực nhận hàng trả tại quầy'),
    RECONCILE_ACTION: (StaffProfile.MANAGEMENT, 'Xác minh sai lệch và duyệt đóng thiếu hàng trả'),
}


def granted_actions(user):
    if not user.is_authenticated or not user.is_active:
        return set()
    pairs = StaffActionGrant.objects.filter(profile_grant__user=user, action_code__in=ACTIONS).values_list(
        'action_code', 'profile_grant__profile',
    )
    return {action for action, profile in pairs if ACTIONS[action][0] == profile}


def access(user):
    return bool(granted_actions(user)) and StaffLocationGrant.objects.filter(user=user).exists()
