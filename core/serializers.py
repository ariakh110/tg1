from . import models
from django.conf import settings
from rest_framework import serializers
from rest_framework.fields import CharField, EmailField



class ContactSerializer(serializers.ModelSerializer):

	name = CharField(source="title", required=True)
	message = CharField(source="description", required=True)
	email = EmailField(required=True)
	
	class Meta:
		model = models.Contact
		fields = (
			'name',
			'email',
			'message'
		)


class SiteSettingsSerializer(serializers.ModelSerializer):
	sections = serializers.SerializerMethodField()
	openai_configured = serializers.SerializerMethodField()
	global_metals = serializers.SerializerMethodField()
	commodity_exchange = serializers.SerializerMethodField()
	contact_card_links = serializers.SerializerMethodField()

	class Meta:
		model = models.SiteSettings
		fields = ('sms_login_enabled', 'site_name', 'google_oauth_client_id', 'google_tag_manager_id', 'openai_content_model', 'openai_configured', 'head_scripts', 'footer_scripts', 'sections', 'global_metals', 'commodity_exchange', 'contact_card_links')

	def get_contact_card_links(self, obj):
		from customers.contact_cards import public_links
		return public_links()

	def get_commodity_exchange(self, obj):
		return {'auto_refresh': obj.ime_auto_refresh, 'refresh_minutes': obj.ime_refresh_minutes}

	def get_openai_configured(self, obj):
		return bool(obj.openai_api_key)

	def get_global_metals(self, obj):
		from products.external_markets import available_global_metals
		return {
			'enabled': obj.global_metals_enabled,
			'auto_refresh': obj.global_metals_auto_refresh,
			'provider': obj.global_metals_provider,
			'provider_label': obj.get_global_metals_provider_display(),
			'api_key_configured': bool(obj.global_metals_api_key or getattr(settings, 'METALS_DEV_API_KEY', '')),
			'refresh_hours': obj.global_metals_refresh_hours,
			'visible_codes': obj.global_metals_visible_codes,
			'available_instruments': available_global_metals(),
		}

	# کلیدهای نمایش بخش‌ها را در پاسخ تنظیمات عمومی سایت قرار می‌دهد.
	def get_sections(self, obj):
		return {
			'marketplace': obj.marketplace_enabled,
			'featured_loads': obj.featured_loads_enabled,
			'export': obj.export_enabled,
			'offers': obj.offers_enabled,
			'blog': obj.blog_enabled,
			'trailers': obj.trailers_enabled,
		}
