from access_audit.models import StaffProfile
from access_audit.policy import has_action_at_location

ACTIONS = {
    'view': ('inventory.stocktake.view', {StaffProfile.MANAGEMENT, StaffProfile.POINT_OPERATIONS}),
    'create': ('inventory.stocktake.create', {StaffProfile.POINT_OPERATIONS}),
    'count': ('inventory.stocktake.count', {StaffProfile.POINT_OPERATIONS}),
    'approve': ('inventory.stocktake.approve', {StaffProfile.MANAGEMENT}),
}
LABELS = {'view': 'Xem kiểm kê', 'create': 'Lập phiếu kiểm kê', 'count': 'Kiểm đếm và gửi phiếu', 'approve': 'Duyệt điều chỉnh kiểm kê'}


def allowed(user, action, location):
    code, profiles = ACTIONS[action]
    return any(has_action_at_location(user, profile, code, location) for profile in profiles)


def require(user, action, location):
    if not allowed(user, action, location):
        raise PermissionError('Không có quyền kiểm kê tại điểm tồn này.')


def access(user):
    from .models import StockLocation
    return any(any(allowed(user, action, location) for action in ACTIONS) for location in StockLocation.objects.all())
