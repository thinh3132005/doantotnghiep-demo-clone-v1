"""Authenticated QC API; all writes delegate to point-scoped workflow services."""

from django.core.exceptions import ValidationError
from django.http import FileResponse
from django.db.models import Q
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    QCDecision, QCDiscrepancy, QCEvidence, QCEvidenceSettings, QCExpiryException,
    QCLotVerification, QCPart, QCPartRevision, QCPolicyVersion, PurchaseOrder, PurchaseReceiptLine, StockLocation,
    StockPosition,
)
from .qc import (CHECKLIST, participated_in_checks,
    APPROVE_EXCEPTION, CHECK, CONFIGURE, CRITERIA, RECORD_DISCREPANCY, RELEASE,
    RESOLVE_DISCREPANCY, VERIFY, _central, configure_evidence, create_part,
    create_policy, decide_expiry_exception, decide_lot_verification, decide_part,
    effective_policy, effective_received, has_qc_action, policy_payload, record_discrepancy,
    request_expiry_exception, request_lot_verification, resolve_discrepancy,
    save_check, upload_evidence, set_evidence_retention,
)
from .qc_recount import revise
from .receiving import can_receive_at


def _error(error):
    if isinstance(error, PermissionError):
        return Response({"detail": str(error)}, status=403)
    return Response({"detail": error.messages[0] if isinstance(error, ValidationError) else str(error)}, status=400)


def _allowed_read(user, location):
    return (can_receive_at(user, location)
            or any(has_qc_action(user, code, location) for code in
                   (CONFIGURE, CHECK, CHECKLIST, RELEASE, VERIFY, RECORD_DISCREPANCY,
                    RESOLVE_DISCREPANCY, APPROVE_EXCEPTION)))


def _summary(user, query=""):
    location = _central()
    if not _allowed_read(user, location):
        raise PermissionError("Không có quyền xem QC tại kho trung tâm.")
    actions = [code for code in (CONFIGURE, CHECK, CHECKLIST, RELEASE, VERIFY, RECORD_DISCREPANCY,
                                  RESOLVE_DISCREPANCY, APPROVE_EXCEPTION)
               if has_qc_action(user, code, location)]
    rule = QCEvidenceSettings.objects.order_by("-id").first()
    receipt_lines = PurchaseReceiptLine.objects.filter(
        receipt__order__destination=location, lot__isnull=False
    ).select_related("receipt__order", "lot__product", "order_line__product").order_by("-id")
    if query:
        match = (Q(lot__product__sku__icontains=query) | Q(lot__product__name__icontains=query)
                 | Q(lot__supplier_lot_code__icontains=query) | Q(receipt__code__icontains=query)
                 | Q(receipt__order__code__icontains=query))
        if query.isascii() and query.isdecimal() and len(query) <= 18:
            match |= Q(lot_id=int(query))
        receipt_lines = receipt_lines.filter(match)
    lots = []
    for line in receipt_lines[:100]:
        lot = line.lot
        position = StockPosition.objects.filter(location=location, lot=lot).first()
        policy = effective_policy(lot.product)
        revisions = list(QCPartRevision.objects.filter(line=line).select_related("requested_by", "decided_by").order_by("id"))
        replaced = {r.part_id for r in revisions if r.approved}
        parts = []
        history = []
        for part in QCPart.objects.filter(lot=lot).select_related("created_by").order_by("id"):
            decision = QCDecision.objects.filter(part=part).first()
            (history if part.pk in replaced else parts).append({
                "id": part.pk, "quantity": str(part.quantity), "status": part.status,
                "own_checks": participated_in_checks(user, part) if RELEASE in actions and not decision else False,
                "checks": [{"criterion": item.criterion, "result": item.result, "note": item.note,
                            "checked_by": item.checked_by.get_username()}
                           for item in part.checks.select_related("checked_by").order_by("criterion")],
                "decision": {"outcome": decision.outcome, "reason": decision.reason,
                             "policy_snapshot": decision.policy_snapshot} if decision else None,
            })
        lots.append({
            "lot_id": lot.pk, "sku": lot.product.sku, "product_name": lot.product.name,
            "receipt_id": line.receipt_id, "receipt_code": line.receipt.code,
            "po_code": line.receipt.order.code, "document_quantity": str(line.document_quantity),
            "received_quantity": str(line.received_quantity),
            "net_received": str(effective_received(line)),
            "unit": lot.product.base_unit.name, "history": history,
            "revisions": [{"id": r.pk, "part_id": r.part_id, "kind": r.kind, "amount": str(r.quantity),
                           "first": r.first_id, "second": r.second_id, "approved": r.approved,
                           "evidence_id": r.evidence_id, "reason": r.reason, "resolution": r.resolution,
                           "author": r.requested_by.get_username(),
                           "reviewer": r.decided_by.get_username() if r.decided_by_id else None,
                           "can_review": r.requested_by_id != user.pk and RESOLVE_DISCREPANCY in actions}
                          for r in revisions],
            "original_lot_code": line.original_supplier_lot_code,
            "original_expires_on": line.original_expires_on.isoformat() if line.original_expires_on else None,
            "effective_lot_code": lot.supplier_lot_code,
            "effective_expires_on": lot.expires_on.isoformat() if lot.expires_on else None,
            "quarantined": str(position.quarantined) if position else "0",
            "available": str(position.available) if position else "0",
            "policy": policy_payload(policy) if policy else None,
            "parts": parts,
        })
    discrepancies = QCDiscrepancy.objects.filter(order__destination=location).select_related(
        "order", "receipt", "recorded_by", "resolved_by"
    ).order_by("-id")[:100]
    evidence = QCEvidence.objects.filter(order__destination=location).order_by("-id")[:100]
    verifications = QCLotVerification.objects.filter(lot__purchase_receipt_line__receipt__order__destination=location).order_by("-id")[:100]
    exceptions = QCExpiryException.objects.filter(part__lot__purchase_receipt_line__receipt__order__destination=location).order_by("-id")[:100]
    return {
        "location_code": location.code, "actions": actions, "criteria": CRITERIA,
        "evidence_config": {"max_file_bytes": rule.max_file_bytes, "retention_days": rule.retention_days,
                            "business_timezone": rule.business_timezone,
                            "document_retention_days": rule.document_retention_days} if rule else None,
        "policies": [policy_payload(policy) for policy in QCPolicyVersion.objects.select_related("product").order_by("-id")[:100]],
        "orders": [{"code": order.code, "supplier_code": order.supplier.code}
                   for order in PurchaseOrder.objects.filter(destination=location, status=PurchaseOrder.Status.APPROVED)
                   .select_related("supplier").order_by("-id")[:100]],
        "lots": lots, "matching_lots": receipt_lines.count(),
        "discrepancies": [{"recount": hasattr(item, "qcpartrevision"), "id": item.pk, "receipt_id": item.receipt_id,
                           "receipt_code": item.receipt.code if item.receipt_id else None,
                           "po_code": item.order.code, "lot_id": item.lot_id, "part_id": item.part_id,
                           "kind": item.kind, "observed_sku": item.observed_sku,
                           "quantity": str(item.quantity) if item.quantity is not None else None,
                           "quantity_unit": item.quantity_unit,
                           "holding_location": item.holding_location, "description": item.description,
                           "recorded_by": item.recorded_by.get_username(),
                           "resolved_by": item.resolved_by.get_username() if item.resolved_by_id else None,
                           "resolution": item.resolution} for item in discrepancies],
        "evidence": [{"mine": item.uploaded_by_id == user.pk, "id": item.pk, "receipt_id": item.receipt_id, "order_id": item.order_id,
                      "lot_id": item.lot_id,
                      "part_id": item.part_id, "discrepancy_id": item.discrepancy_id,
                      "purpose": item.purpose, "name": item.original_name,
                      "retention_hold": item.retention_hold, "retention_reason": item.retention_reason,
                      "retain_until": item.retain_until.isoformat() if item.retain_until else None,
                      "uploaded_at": item.uploaded_at.isoformat()} for item in evidence],
        "verifications": [{"id": item.pk, "lot_id": item.lot_id,
                           "proposed_lot_code": item.proposed_lot_code,
                           "proposed_expires_on": item.proposed_expires_on.isoformat() if item.proposed_expires_on else None,
                           "accepted": item.accepted, "requested_by": item.requested_by.get_username()}
                          for item in verifications],
        "exceptions": [{"id": item.pk, "part_id": item.part_id, "reason": item.reason,
                        "approved": item.approved, "requested_by": item.requested_by.get_username()}
                       for item in exceptions],
    }


class QCView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            query = request.query_params.get("q", "").strip()
            if len(query) > 255:
                raise ValidationError("Từ khóa tối đa 255 ký tự.")
            response = Response(_summary(request.user, query))
        except (ValidationError, PermissionError) as error:
            return _error(error)
        response["Cache-Control"] = "no-store"
        return response

    def post(self, request):
        if not isinstance(request.data, dict):
            return Response({"detail": "Dữ liệu không hợp lệ."}, status=400)
        data = request.data
        action = data.get("action")
        try:
            if action in ("split_part", "request_shortage", "decide_shortage"):
                item = revise(request.user, data)
            elif action == "configure_evidence":
                item = configure_evidence(actor=request.user, max_file_bytes=data.get("max_file_bytes"),
                                          retention_days=data.get("retention_days"),
                                          business_timezone=data.get("business_timezone"),
                                          document_retention_days=data.get("document_retention_days"))
            elif action == "set_evidence_retention":
                item = set_evidence_retention(actor=request.user, evidence_id=data.get("evidence_id"),
                                              hold=data.get("hold"), reason=data.get("reason"),
                                              retain_until=data.get("retain_until"))
            elif action == "create_policy":
                item = create_policy(actor=request.user, sku=data.get("sku"), group_code=data.get("group_code"),
                                     effective_from=data.get("effective_from"), effective_until=data.get("effective_until"),
                                     expiry_mode=data.get("expiry_mode"), min_remaining_days=data.get("min_remaining_days"),
                                     na_allowed=data.get("na_allowed"), required_document_types=data.get("required_document_types"),
                                     replaces_policy_id=data.get("replaces_policy_id"), reason=data.get("reason"))
            elif action == "create_part":
                item = create_part(actor=request.user, lot_id=data.get("lot_id"), quantity=data.get("quantity"))
            elif action == "save_check":
                item = save_check(actor=request.user, part_id=data.get("part_id"), criterion=data.get("criterion"),
                                  result=data.get("result"), note=data.get("note"))
            elif action == "record_discrepancy":
                item = record_discrepancy(actor=request.user, part_id=data.get("part_id"), po_code=data.get("po_code"),
                                          receipt_id=data.get("receipt_id"), lot_id=data.get("lot_id"),
                                          kind=data.get("kind"), observed_sku=data.get("observed_sku"),
                                          quantity=data.get("quantity"), quantity_unit=data.get("quantity_unit"),
                                          holding_location=data.get("holding_location"),
                                          description=data.get("description"))
            elif action == "resolve_discrepancy":
                item = resolve_discrepancy(actor=request.user, discrepancy_id=data.get("discrepancy_id"),
                                           resolution=data.get("resolution"))
            elif action == "request_verification":
                item = request_lot_verification(actor=request.user, lot_id=data.get("lot_id"),
                                                proposed_lot_code=data.get("proposed_lot_code"),
                                                proposed_expires_on=data.get("proposed_expires_on"),
                                                evidence_id=data.get("evidence_id"), reason=data.get("reason"))
            elif action == "decide_verification":
                item = decide_lot_verification(actor=request.user, verification_id=data.get("verification_id"),
                                               accepted=data.get("accepted"), reason=data.get("reason"))
            elif action == "request_exception":
                item = request_expiry_exception(actor=request.user, part_id=data.get("part_id"),
                                                evidence_id=data.get("evidence_id"), reason=data.get("reason"))
            elif action == "decide_exception":
                item = decide_expiry_exception(actor=request.user, exception_id=data.get("exception_id"),
                                               approved=data.get("approved"), reason=data.get("reason"))
            elif action == "decide_part":
                item = decide_part(actor=request.user, part_id=data.get("part_id"),
                                   outcome=data.get("outcome"), reason=data.get("reason"))
            else:
                raise ValidationError("Thao tác QC không hợp lệ.")
        except (ValidationError, PermissionError, ValueError, TypeError) as error:
            return _error(error)
        response = Response({"id": item.pk, "action": action}, status=201)
        response["Cache-Control"] = "no-store"
        return response


class QCEvidenceView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        data = request.data
        try:
            item = upload_evidence(actor=request.user, receipt_id=data.get("receipt_id"),
                                   lot_id=data.get("lot_id") or None, part_id=data.get("part_id") or None,
                                   discrepancy_id=data.get("discrepancy_id") or None,
                                   purpose=data.get("purpose"), file=request.FILES.get("file"))
        except (ValidationError, PermissionError, ValueError, TypeError) as error:
            return _error(error)
        response = Response({"id": item.pk, "name": item.original_name}, status=201)
        response["Cache-Control"] = "no-store"
        return response


class QCEvidenceDownloadView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, evidence_id):
        item = QCEvidence.objects.select_related("order__destination").filter(pk=evidence_id).first()
        if item is None:
            return Response({"detail": "Không tìm thấy bằng chứng."}, status=404)
        if item.order_id is None or not _allowed_read(request.user, item.order.destination):
            return Response({"detail": "Không có quyền xem bằng chứng."}, status=403)
        if not item.file:
            return Response({"detail": "Tệp bằng chứng đã hết thời hạn lưu."}, status=404)
        try:
            stream = item.file.open("rb")
        except OSError:
            return Response({"detail": "Tệp bằng chứng không còn trên nơi lưu."}, status=404)
        response = FileResponse(stream, as_attachment=True, filename=item.original_name,
                                content_type=item.content_type)
        response["Cache-Control"] = "no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response
