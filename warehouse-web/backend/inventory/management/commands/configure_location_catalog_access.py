from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from access_audit.models import StaffActionGrant
from access_audit.services import _authorize_administrator, grant_action, revoke_action
from inventory.location_catalog import ACTIONS, PROFILES


class Command(BaseCommand):
    help = "Quản lý quyền danh mục điểm tồn qua dịch vụ audit hiện có."

    def add_arguments(self, parser):
        parser.add_argument("operation", choices=("grant", "revoke"))
        parser.add_argument("--actor", required=True)
        parser.add_argument("--user", required=True)
        parser.add_argument("--profile", choices=PROFILES, required=True)
        parser.add_argument("--action", choices=ACTIONS, required=True)
        parser.add_argument("--reason", required=True)

    @transaction.atomic
    def handle(self, **options):
        users = get_user_model().objects
        actor = users.filter(username=options["actor"]).first()
        subject = users.filter(username=options["user"]).first()
        if actor is None or subject is None:
            raise CommandError("Cần tài khoản Quản trị và tài khoản nhận quyền đang tồn tại.")
        service = grant_action if options["operation"] == "grant" else revoke_action
        try:
            actor, subject, reason = _authorize_administrator(actor, subject, options["reason"])
            if actor.pk == subject.pk:
                raise PermissionDenied("Không được tự cấp hoặc thu hồi quyền danh mục của mình.")
            if not subject.is_active and options["operation"] == "grant":
                raise ValueError("Chỉ cấp quyền cho tài khoản đang hoạt động.")
            granted = StaffActionGrant.objects.filter(
                profile_grant__user=subject, profile_grant__profile=options["profile"],
                action_code=options["action"],
            ).exists()
            if granted == (options["operation"] == "grant"):
                self.stdout.write("Quyền đã ở trạng thái yêu cầu.")
                return
            service(actor=actor, subject=subject, profile=options["profile"],
                    action_code=options["action"], reason=reason)
        except (PermissionDenied, ValueError) as error:
            raise CommandError(str(error)) from error
        self.stdout.write(self.style.SUCCESS("Đã cập nhật quyền và ghi audit."))
