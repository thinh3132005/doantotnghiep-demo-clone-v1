"""Authenticated boundary for the counter-sale warehouse commands."""

from inspect import signature

from django.core.exceptions import ValidationError
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .counter_returns import open_counter_return, read_counter_return, receive_counter_return
from .counter_sales import CommandConflict, check_counter_cart, issue_counter_sale, read_counter_sale
from .delivery_return_receiving import _quantity
from .reservations import CartLine


def _reply(callback):
    status = 200
    try:
        data = callback()
        if data is None:
            data, status = {'detail': 'Không tìm thấy kết quả trong phạm vi thao tác.'}, 404
    except PermissionError as error:
        data, status = {'detail': str(error)}, 403
    except ValidationError as error:
        code = getattr(error, 'code', None)
        conflict = isinstance(error, CommandConflict) or code == 'insufficient_stock'
        data, status = {'detail': ' '.join(error.messages), 'code': code or (
            'command_conflict' if conflict else 'invalid_request'
        )}, 409 if conflict else 400
    return Response(data, status=status, headers={'Cache-Control': 'no-store'})


class _CommandView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]
    handler = None

    def post(self, request):
        def execute():
            data = request.data
            if not isinstance(data, dict) or 'actor' in data:
                raise ValidationError('Dữ liệu thao tác không hợp lệ.')
            data = dict(data)
            if 'lines' in data:
                rows = data['lines']
                if not isinstance(rows, list) or not 1 <= len(rows) <= 500 or not all(isinstance(r, dict) for r in rows):
                    raise ValidationError('Cần từ 1 đến 500 dòng.')
                data['lines'] = [CartLine(r.get('line_ref'), r.get('sku'), _quantity(r.get('quantity'))) for r in rows]
            try:
                arguments = signature(self.handler).bind(actor=request.user, **data)
            except TypeError as error:
                raise ValidationError('Thiếu hoặc sai trường dữ liệu của thao tác.') from error
            return self.handler(**arguments.arguments)
        return _reply(execute)


class CounterCartView(_CommandView):
    handler = staticmethod(check_counter_cart)


class CounterIssueView(_CommandView):
    handler = staticmethod(issue_counter_sale)

    def get(self, request):
        return _reply(lambda: read_counter_sale(
            actor=request.user, sale_ref=request.query_params.get('sale_ref'),
            store_code=request.query_params.get('store_code'), stock_location_code=request.query_params.get('stock_location_code'),
        ))


class CounterOpenReturnView(_CommandView):
    handler = staticmethod(open_counter_return)

    def get(self, request):
        return _reply(lambda: read_counter_return(
            actor=request.user, return_ref=request.query_params.get('return_ref'),
            stock_location_code=request.query_params.get('stock_location_code'),
        ))


class CounterReceiveReturnView(_CommandView):
    handler = staticmethod(receive_counter_return)
