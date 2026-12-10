"""Scoped CRM contact-card endpoints and Telegram's authenticated callback."""

import hmac
import re

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdminOrActiveAdminRole

from .contact_cards import (
    ManualContactCardSerializer, _actor_can, _problem, card_data, card_history, claim_invite,
    create_card, refresh_card_sms_receipt,
)
from .mobile_api import IsMobileCRMUser, _customer_scope
from .models import CrmContactCardDelivery, CrmContactCardRequest, Customer


class CustomerContactCardView(APIView):
    permission_classes = [IsAdminOrActiveAdminRole]
    admin_sections = ("crm", "crm-sales")

    def get_customer(self, pk, *, lock=False):
        queryset = self.customer_queryset()
        if lock:
            queryset = queryset.select_for_update()
        customer = get_object_or_404(queryset, pk=pk)
        if not _actor_can(self.request.user, customer):
            raise PermissionDenied()
        return customer

    def customer_queryset(self):
        return Customer.objects.all()

    def get(self, request, pk):
        return Response(card_history(self.get_customer(pk), request.user))

    @transaction.atomic
    def post(self, request, pk):
        customer = self.get_customer(pk, lock=True)
        serializer = ManualContactCardSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        card = create_card(key=f"manual:{request.user.pk}:{data['request_key']}", actor=request.user, payload=data, customer=customer)
        return Response(card_data(card), status=201)

    def patch(self, request, pk):
        if type(request.data.get("id")) is not int:
            raise ValidationError({"id": "شناسهٔ کارت معتبر نیست."})
        action = request.data.get("action")
        if action == "check_sms":
            customer = self.get_customer(pk)
            card = get_object_or_404(CrmContactCardRequest, pk=request.data["id"], customer=customer)
            return Response(refresh_card_sms_receipt(card))
        if action not in (None, "mark_whatsapp_sent", "mark_sent"):
            raise ValidationError({"action": "عملیات درخواست‌شده معتبر نیست."})
        channel = request.data.get("channel") if action == "mark_sent" else "whatsapp"
        if channel not in ("whatsapp", "telegram", "bale", "rubika"):
            raise ValidationError({"channel": "کانال دستی معتبر نیست."})
        return self._mark_sent(pk, request.data["id"], channel)

    @transaction.atomic
    def _mark_sent(self, pk, card_id, channel):
        customer = self.get_customer(pk, lock=True)
        row = get_object_or_404(
            CrmContactCardDelivery.objects.select_for_update(), request_id=card_id,
            request__customer=customer, channel=channel,
        )
        if row.status == "manual_sent":
            return Response(card_data(row.request))
        problem = _problem(customer, {row.phone} - {''}, {row.channel})
        if row.status != "draft" or problem:
            raise ValidationError({"contact_card": problem or "این کارت پیش‌نویس قابل ارسال ندارد."})
        row.status = "manual_sent"
        row.save(update_fields=["status", "updated_at"])
        return Response(card_data(row.request))


class MobileCustomerContactCardView(CustomerContactCardView):
    permission_classes = [IsMobileCRMUser]

    def customer_queryset(self):
        return _customer_scope(self.request.user)


class ContactCardTelegramWebhook(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        expected = getattr(settings, "CRM_CARD_TELEGRAM_WEBHOOK_SECRET", "")
        actual = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not expected or not hmac.compare_digest(expected.encode(), actual.encode()):
            raise PermissionDenied()
        payload = request.data if isinstance(request.data, dict) else {}
        message = payload.get("message") or {}
        if isinstance(message, dict):
            chat, sender = message.get("chat") or {}, message.get("from") or {}
            text = message.get("text")
            match = re.fullmatch(r"/start (card_[A-Za-z0-9_-]{32})", text) if isinstance(text, str) else None
            if isinstance(chat, dict) and isinstance(sender, dict) and match and chat.get("type") == "private":
                chat_id = chat.get("id")
                if type(chat_id) is int and 0 < chat_id < 2**52 and sender.get("id") == chat_id:
                    claim_invite(match[1], chat_id)
        return Response({"ok": True})
