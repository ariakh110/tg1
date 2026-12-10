from datetime import datetime, time, timedelta

from django.db.models import F, Min, OuterRef, Prefetch, Q, Subquery
from django.utils import timezone
from rest_framework import viewsets, filters as drf_filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from django_filters.rest_framework import DjangoFilterBackend
from .market_hierarchy import MarketTaxonomy
from .market import TEHRAN_TZ, tehran_localdate
from .models import PricingTier, Product, ProductSpecification
from .serializers import ProductSummarySerializer  # فقط برای الهام، اینجا خلاصه می‌سازیم
from .filters import ProductFilter
from accounts.permissions import IsAdminOrActiveAdminRole


class SummaryPagination(PageNumberPagination):
    page_size = 24
    page_size_query_param = "page_size"
    max_page_size = 1000


def current_storefront_tiers():
    today_start = datetime.combine(tehran_localdate(), time.min, tzinfo=TEHRAN_TZ)
    return PricingTier.objects.filter(
        offer__is_active=True,
        offer__product__is_active=True,
        offer__product__availability_status=Product.AVAILABILITY_IN_STOCK,
        unit_price__gt=0,
        price_verified_at__gte=today_start,
        price_verified_at__lt=today_start + timedelta(days=1),
    ).order_by("unit_price", "offer_id", "pk")


class ProductSummaryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Product.objects.all().prefetch_related("offers", "images")
    serializer_class = ProductSummarySerializer  # ✅ این مهمه
    pagination_class = SummaryPagination

    # enable filtering via django-filter and DRF SearchFilter
    filter_backends = [DjangoFilterBackend, drf_filters.SearchFilter, drf_filters.OrderingFilter]
    filterset_class = ProductFilter
    # fields to be searched by ?search=...
    search_fields = ["name", "short_description", "description", "slug", "category__name"]

    # allow ordering by these fields
    ordering_fields = ["id", "name", "min_price"]
    ordering = ["id"]

    def get_queryset(self):
        queryset = (
            Product.objects.annotate(
                min_price=Min("offers__pricing_tiers__unit_price")
            )
            .select_related("category", "specifications")
            .prefetch_related(
                "offers",
                "images",
                "offers__delivery_options",
                Prefetch(
                    "offers__pricing_tiers", queryset=current_storefront_tiers(), to_attr="storefront_tiers",
                ),
                Prefetch(
                    "offers__pricing_tiers",
                    queryset=PricingTier.objects.filter(offer__is_active=True, unit_price__gt=0)
                    .filter(Q(price_verified_at__isnull=True) | Q(price_verified_at__lte=timezone.now()))
                    .order_by(F("price_verified_at").desc(nulls_last=True), "unit_price", "offer_id", "pk"),
                    to_attr="recorded_storefront_tiers",
                ),
            )
        )
        if not IsAdminOrActiveAdminRole().has_permission(self.request, self):
            queryset = queryset.filter(is_active=True)
        return queryset



    @action(detail=False, methods=["get"])
    def ticker(self, request):
        eligible_tiers = current_storefront_tiers().filter(offer__product_id=OuterRef("pk"))
        products = list(
            Product.objects.filter(is_active=True, availability_status=Product.AVAILABILITY_IN_STOCK)
            .annotate(
                min_price=Subquery(eligible_tiers.values("unit_price")[:1]),
                price_basis=Subquery(eligible_tiers.values("price_basis")[:1]),
                price_verified_at=Subquery(eligible_tiers.values("price_verified_at")[:1]),
            )
            .filter(min_price__gt=0)
            .select_related("specifications")
            .order_by("-updated_at", "-pk")[:16]
        )
        if not products:
            return Response([])
        taxonomy = MarketTaxonomy()
        rows = []
        for product in products:
            try:
                spec = product.specifications
            except ProductSpecification.DoesNotExist:
                spec = None
            groups = taxonomy.describe(product, spec)
            size = next(
                (value for value in (
                    getattr(spec, "thickness_mm", None),
                    getattr(spec, "diameter_mm", None),
                    getattr(spec, "height_mm", None),
                    getattr(spec, "width_mm", None),
                ) if value is not None and value > 0),
                None,
            )
            rows.append({
                "id": product.pk,
                "name": product.name,
                "min_price": product.min_price,
                "price_basis": product.price_basis,
                "price_verified_at": product.price_verified_at,
                "factory": groups["factory"],
                "factory_label": groups["factory_label"],
                "product_kind": groups["product_kind_label"],
                "subtype": groups["subtype_label"],
                "size_mm": size,
            })
        return Response(rows)
