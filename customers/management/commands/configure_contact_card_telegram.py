import re

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from customers.contact_cards import telegram_ready
from messaging.providers import telegram


class Command(BaseCommand):
    help = "Register the webhook for the dedicated CRM contact card Telegram bot."

    def handle(self, *args, **options):
        secret = settings.CRM_CARD_TELEGRAM_WEBHOOK_SECRET
        if not telegram_ready() or not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", secret):
            raise CommandError("Configure the dedicated bot, username and webhook secret first.")
        result = telegram.set_webhook(
            settings.CRM_CARD_TELEGRAM_TOKEN,
            "https://kavehmetal.com/api/crm/contact-cards/telegram/",
            secret_token=secret,
        )
        if not result.ok:
            raise CommandError("Telegram did not confirm the contact card webhook.")
        self.stdout.write(self.style.SUCCESS("CRM contact card Telegram webhook registered."))
