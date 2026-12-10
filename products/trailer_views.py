from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from core.models import SiteSettings

from .models import TrailerListing


# فقط فیلدهای عمومی آگهی تریلر یا کفی را برای نمایش در سایت آماده می‌کند.
class TrailerListingSerializer(serializers.ModelSerializer):
    class Meta:
        model = TrailerListing
        fields = (
            "reference", "title", "kind", "condition", "availability",
            "manufacturer", "model_year", "city", "deck_length_mm", "deck_width_mm",
            "tare_kg", "gross_weight_kg", "axle_count", "running_gear", "coupling",
            "load_securing", "inspection", "photo", "updated_at",
        )


# فهرست عمومی آگهی‌های منتشرشده را صفحه‌بندی می‌کند.
class TrailerListingView(ListAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = TrailerListingSerializer

    # در هر صفحه حداکثر ۱۲ آگهی برمی‌گرداند.
    class Pagination(PageNumberPagination):
        page_size = 12

    pagination_class = Pagination

    # اگر بخش از تنظیمات خاموش باشد، پاسخ ۴۰۴ می‌دهد. در حالت فعال، فهرست را بر اساس نوع و وضعیت کالا فیلتر می‌کند.
    def get_queryset(self):
        if not SiteSettings.load().trailers_enabled:
            raise NotFound()
        queryset = TrailerListing.objects.filter(is_published=True)
        for field in ("kind", "condition"):
            value = self.request.query_params.get(field)
            if value:
                queryset = queryset.filter(**{field: value})
        return queryset
