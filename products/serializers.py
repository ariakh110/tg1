# products/serializers.py
import re

from rest_framework import serializers
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .document_validation import validate_product_document
from .content_sanitizer import sanitize_plain_text, sanitize_product_content_html
from .models import (
    Product, ProductCategory, ProductImage, ProductSpecification,
    ProductStandard, SpecificationAttribute, SpecificationValue,
    ProductAttributeOption, Offer, PricingTier, DeliveryLocation, ProductDocument, Seller
)


# -------------------------
# Category
# -------------------------
class ProductCategorySerializer(serializers.ModelSerializer):
    MAX_ICON_IMAGE_SIZE = 2 * 1024 * 1024
    ALLOWED_ICON_FORMATS = {"JPEG", "PNG", "WEBP"}

    children_count = serializers.SerializerMethodField()
    level = serializers.IntegerField(read_only=True)
    full_path = serializers.SerializerMethodField()
    resolved_product_kind = serializers.SerializerMethodField()
    merged_spec_defaults = serializers.SerializerMethodField()
    merged_required_spec_fields = serializers.SerializerMethodField()
    product_count = serializers.SerializerMethodField()
    active_product_count = serializers.SerializerMethodField()

    class Meta:
        model = ProductCategory
        fields = (
            "id",
            "name",
            "parent",
            "hscode",
            "code",
            "product_kind",
            "resolved_product_kind",
            "spec_defaults",
            "merged_spec_defaults",
            "required_spec_fields",
            "merged_required_spec_fields",
            "icon_key",
            "icon_image",
            "show_in_navigation",
            "sort_order",
            "is_active",
            "level",
            "children_count",
            "product_count",
            "active_product_count",
            "full_path",
        )
        # parent: وقتی write انجام می‌شود باید id ارسال شود؛ برای نمایش فقط id برمی‌گردد.
        extra_kwargs = {
            "parent": {"required": False, "allow_null": True}
        }

    def get_full_path(self, obj):
        return " / ".join(category.name for category in obj.get_ancestors(include_self=True))

    def get_children_count(self, obj):
        return obj.get_children().count()

    def get_product_count(self, obj):
        categories = obj.get_descendants(include_self=True)
        return Product.objects.filter(category__in=categories).count()

    def get_active_product_count(self, obj):
        categories = obj.get_descendants(include_self=True)
        return Product.objects.filter(category__in=categories, is_active=True).count()

    def get_resolved_product_kind(self, obj):
        return obj.resolved_product_kind()

    def get_merged_spec_defaults(self, obj):
        return obj.merged_spec_defaults()

    def get_merged_required_spec_fields(self, obj):
        return obj.merged_required_spec_fields()

    def validate_icon_image(self, value):
        if value is None:
            return value
        if value.size > self.MAX_ICON_IMAGE_SIZE:
            raise serializers.ValidationError("حجم تصویر دسته نباید بیشتر از ۲ مگابایت باشد.")
        image_format = str(getattr(getattr(value, "image", None), "format", "") or "").upper()
        if image_format not in self.ALLOWED_ICON_FORMATS:
            raise serializers.ValidationError("فرمت تصویر دسته باید PNG، JPEG یا WebP باشد.")
        return value

    def update(self, instance, validated_data):
        image_was_supplied = "icon_image" in validated_data
        old_image = instance.icon_image if image_was_supplied else None
        category = super().update(instance, validated_data)
        if old_image and old_image.name != getattr(category.icon_image, "name", ""):
            old_image.delete(save=False)
        return category

    def validate(self, attrs):
        attrs = super().validate(attrs)
        parent = attrs.get("parent", getattr(self.instance, "parent", None))
        product_kind = str(
            attrs.get("product_kind", getattr(self.instance, "product_kind", "")) or ""
        ).strip().lower()

        if parent:
            inherited_kind = parent.resolved_product_kind()
            if product_kind and inherited_kind and product_kind != inherited_kind:
                raise serializers.ValidationError(
                    {"product_kind": "نوع محصول زیر‌دسته باید با دسته والد یکسان باشد."}
                )
            product_kind = inherited_kind or product_kind

        if product_kind and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,49}", product_kind):
            raise serializers.ValidationError(
                {
                    "product_kind": (
                        "کد نوع محصول باید ۲ تا ۵۰ نویسه و فقط شامل حروف انگلیسی کوچک، "
                        "عدد، خط تیره یا زیرخط باشد."
                    )
                }
            )

        defaults = dict(attrs.get("spec_defaults", getattr(self.instance, "spec_defaults", {})) or {})
        material_type = str(defaults.get("material_type") or "").strip().lower()
        if product_kind and material_type and material_type != product_kind:
            raise serializers.ValidationError(
                {"spec_defaults": "material_type باید با نوع محصول دسته یکسان باشد."}
            )
        if product_kind:
            defaults["material_type"] = product_kind

        attrs["product_kind"] = product_kind
        attrs["spec_defaults"] = defaults
        return attrs


# -------------------------
# Seller
# -------------------------
class SellerSerializer(serializers.ModelSerializer):
    user_id = serializers.PrimaryKeyRelatedField(source="user", read_only=True)

    class Meta:
        model = Seller
        fields = ("id", "user_id", "company_name", "business_type", "location", "is_verified", "created_at")


# -------------------------
# Standards & Attributes
# -------------------------
class ProductStandardSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductStandard
        fields = ("id", "name", "description")


class SpecificationAttributeSerializer(serializers.ModelSerializer):
    class Meta:
        model = SpecificationAttribute
        fields = ("id", "name", "unit")


class ProductAttributeOptionSerializer(serializers.ModelSerializer):
    product_count = serializers.SerializerMethodField()
    active_product_count = serializers.SerializerMethodField()
    parent_label = serializers.SerializerMethodField()
    category_label = serializers.SerializerMethodField()

    class Meta:
        model = ProductAttributeOption
        fields = (
            "id",
            "group",
            "value",
            "label",
            "product_kind",
            "category",
            "category_label",
            "parent",
            "parent_label",
            "sort_order",
            "is_active",
            "product_count",
            "active_product_count",
        )
        # Validate uniqueness below so the admin gets a clear Persian error and
        # steel-grade codes can be compared without case differences.
        validators = []

    SPEC_FIELD_BY_GROUP = {
        "manufacturing_process": "manufacturing_process",
        "surface_finish": "surface_finish",
        "steel_grade": "steel_grade",
        "factory": "factory",
        "cut_type": "cut_type",
    }

    def _product_queryset_for_option(self, obj):
        spec_field = self.SPEC_FIELD_BY_GROUP.get(obj.group)
        if spec_field:
            return Product.objects.filter(**{f"specifications__{spec_field}__iexact": obj.value}).distinct()
        if obj.group == "province":
            return Product.objects.filter(offers__delivery_options__province__iexact=obj.label).distinct()
        if obj.group == "city":
            return Product.objects.filter(offers__delivery_options__city__iexact=obj.label).distinct()
        if obj.group == "delivery_place":
            return Product.objects.filter(offers__delivery_options__address__iexact=obj.label).distinct()
        return Product.objects.none()

    def get_product_count(self, obj):
        return self._product_queryset_for_option(obj).count()

    def get_active_product_count(self, obj):
        return self._product_queryset_for_option(obj).filter(is_active=True).count()

    def get_parent_label(self, obj):
        return obj.parent.label if obj.parent else ""

    def get_category_label(self, obj):
        return obj.category.name if obj.category else ""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        group = attrs.get("group", getattr(self.instance, "group", ""))
        product_kind = attrs.get("product_kind", getattr(self.instance, "product_kind", ""))
        parent = attrs.get("parent", getattr(self.instance, "parent", None))

        value = str(attrs.get("value", getattr(self.instance, "value", "")) or "").strip()
        if group == "steel_grade":
            value = value.upper().replace(" ", "")
        if "value" in attrs or self.instance is None:
            attrs["value"] = value

        duplicate_options = ProductAttributeOption.objects.filter(
            group=group,
            value__iexact=value,
            parent=parent,
        )
        if parent is None:
            # NULL-parent options are roots of independent product families.
            # Non-null parents retain the database's group/value/parent scope.
            duplicate_options = duplicate_options.filter(product_kind=product_kind)
        if self.instance is not None:
            duplicate_options = duplicate_options.exclude(pk=self.instance.pk)
        if duplicate_options.exists():
            raise serializers.ValidationError(
                {"non_field_errors": ["گزینه‌ای با همین نوع، کد داخلی و والد قبلاً ثبت شده است."]}
            )

        def require_parent(expected_group, message):
            if not parent:
                raise serializers.ValidationError({"parent": message})
            if parent.group != expected_group:
                raise serializers.ValidationError({"parent": f"والد باید از گروه {expected_group} باشد."})

        # Sheet factories are scoped to sheet/coil. Other product families
        # (billet, rebar, pipe, beam, etc.) can define a factory directly.
        if group == "factory" and product_kind == "sheet":
            require_parent("manufacturing_process", "برای کارخانه باید ورق یا رول را به عنوان والد انتخاب کنید.")
        if group == "city":
            require_parent("province", "برای شهر باید استان را به عنوان والد انتخاب کنید.")
        if group == "steel_grade" and product_kind == "sheet":
            require_parent("surface_finish", "برای گرید ورق باید نوع ورق را به عنوان والد انتخاب کنید.")

        return attrs


class SpecificationValueSerializer(serializers.ModelSerializer):
    # نمایش attribute به صورت nested کوچک
    attribute = SpecificationAttributeSerializer(read_only=True)
    attribute_id = serializers.PrimaryKeyRelatedField(source="attribute", queryset=SpecificationAttribute.objects.all(), write_only=True)

    class Meta:
        model = SpecificationValue
        fields = ("id", "product", "attribute", "attribute_id", "value")
        read_only_fields = ("product",)  # product را از مسیر parent یا view باید تعیین کرد (یا فرستادن product_id مجاز است)


# -------------------------
# ProductSpecification (one-to-one)
# -------------------------
class ProductSpecificationSerializer(serializers.ModelSerializer):
    standard = ProductStandardSerializer(read_only=True)
    standard_id = serializers.PrimaryKeyRelatedField(source="standard", queryset=ProductStandard.objects.all(), write_only=True, allow_null=True, required=False)
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    steel_grade_label = serializers.SerializerMethodField()
    surface_finish_label = serializers.SerializerMethodField()
    manufacturing_process_label = serializers.SerializerMethodField()
    factory_label = serializers.SerializerMethodField()
    cut_type_label = serializers.SerializerMethodField()

    class Meta:
        model = ProductSpecification
        fields = (
            "id",
            "product",
            "material_type",
            "steel_grade",
            "standard",
            "height_mm",
            "standard_id",
            "thickness_mm",
            "width_mm",
            "length_mm",
            "length_type",
            "weight_kg_per_unit",
            "surface_finish",
            "manufacturing_process",
            "factory",
            "cut_type",
            "sales_mode",
            "head_tail_policy",
            "steel_grade_label",
            "surface_finish_label",
            "manufacturing_process_label",
            "factory_label",
            "cut_type_label",
            "diameter_mm",
        )

    def _option_label(self, obj, group, value):
        if value in (None, ""):
            return ""
        option = ProductAttributeOption.objects.filter(
            group=group,
            value__iexact=value,
            is_active=True,
        ).first()
        return option.label if option else str(value)

    def get_steel_grade_label(self, obj):
        return self._option_label(obj, "steel_grade", obj.steel_grade)

    def get_surface_finish_label(self, obj):
        return self._option_label(obj, "surface_finish", obj.surface_finish)

    def get_manufacturing_process_label(self, obj):
        return self._option_label(obj, "manufacturing_process", obj.manufacturing_process)

    def get_factory_label(self, obj):
        return self._option_label(obj, "factory", obj.factory)

    def get_cut_type_label(self, obj):
        return self._option_label(obj, "cut_type", obj.cut_type)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance and "product" in attrs and attrs["product"].pk != self.instance.product_id:
            raise serializers.ValidationError({"product": "انتقال مشخصات به محصول دیگر مجاز نیست."})

        product = attrs.get("product") or getattr(self.instance, "product", None)
        category = getattr(product, "category", None)
        if not category:
            return attrs

        def current_value(field):
            if field in attrs:
                return attrs.get(field)
            if self.instance is not None:
                return getattr(self.instance, field, None)
            return None

        defaults = category.merged_spec_defaults()
        for field, value in defaults.items():
            if field in self.fields and current_value(field) in (None, "") and value not in (None, ""):
                attrs[field] = value

        if current_value("length_type") == "over":
            length = current_value("length_mm")
            if length is None or length <= 0:
                raise serializers.ValidationError({"length_mm": "برای ورق به طول، حد پایین طول باید عدد مثبت بر حسب میلی‌متر باشد."})
            if category.resolved_product_kind() != "sheet" or current_value("manufacturing_process") != "sheet":
                raise serializers.ValidationError({"length_type": "طول متغیر فقط برای ورق مجاز است."})

        required_fields = category.merged_required_spec_fields()
        missing = [
            field
            for field in required_fields
            if field in self.fields and current_value(field) in (None, "")
        ]
        if missing:
            raise serializers.ValidationError(
                {field: "این مشخصه برای این دسته‌بندی الزامی است." for field in missing}
            )

        if attrs.get("steel_grade"):
            attrs["steel_grade"] = str(attrs["steel_grade"]).upper().replace(" ", "")
        product_kind = category.resolved_product_kind()

        def ensure_option(field, group, *, parent_field=None, parent_group=None):
            value = current_value(field)
            if value in (None, ""):
                return
            queryset = ProductAttributeOption.objects.filter(group=group, is_active=True)
            if product_kind:
                queryset = queryset.filter(product_kind__in=["", product_kind])
            if not queryset.exists():
                return
            if parent_field and parent_group:
                parent_value = current_value(parent_field)
                if parent_value not in (None, ""):
                    parent_queryset = ProductAttributeOption.objects.filter(
                        group=parent_group,
                        value=parent_value,
                        is_active=True,
                    )
                    if product_kind:
                        parent_queryset = parent_queryset.filter(product_kind__in=["", product_kind])
                    parent_option = parent_queryset.first()
                    if parent_option:
                        scoped_queryset = queryset.filter(parent=parent_option)
                        if scoped_queryset.exists():
                            if not scoped_queryset.filter(value__iexact=value).exists():
                                raise serializers.ValidationError(
                                    {field: "این گزینه برای انتخاب قبلی مجاز نیست."}
                                )
                            return
            if not queryset.filter(value__iexact=value).exists():
                raise serializers.ValidationError({field: "این گزینه در مدیریت تعریف نشده است."})

        for field, group in (
            ("surface_finish", "surface_finish"),
            ("manufacturing_process", "manufacturing_process"),
            ("factory", "factory"),
            ("cut_type", "cut_type"),
        ):
            ensure_option(field, group)
        ensure_option(
            "steel_grade",
            "steel_grade",
            parent_field="surface_finish" if product_kind == "sheet" else None,
            parent_group="surface_finish" if product_kind == "sheet" else None,
        )

        if product_kind == "sheet":
            process = (current_value("manufacturing_process") or "").strip().lower()
            sales_mode = (current_value("sales_mode") or "").strip()
            if not sales_mode:
                attrs["sales_mode"] = "coil_full" if process == "coil" else "sheet"
            elif process == "coil" and sales_mode == "sheet":
                raise serializers.ValidationError({"sales_mode": "برای رول باید یکی از حالت‌های فروش رول انتخاب شود."})
            elif process != "coil" and sales_mode in {"coil_full", "coil_cuttable", "coil_must_cut"}:
                raise serializers.ValidationError({"sales_mode": "حالت فروش رول فقط برای فرایند رول مجاز است."})
            sheet_required = ["manufacturing_process", "surface_finish", "factory", "thickness_mm", "width_mm"]
            if process == "sheet":
                sheet_required.extend(["length_mm", "cut_type"])
            missing_sheet = [
                field
                for field in sheet_required
                if field in self.fields and current_value(field) in (None, "")
            ]
            if missing_sheet:
                raise serializers.ValidationError(
                    {field: "این مشخصه برای ورق/رول الزامی است." for field in missing_sheet}
                )
            if process == "coil":
                attrs["length_mm"] = None
        return attrs


# -------------------------
# Images & Documents
# -------------------------
class ProductImageSerializer(serializers.ModelSerializer):
    # برگرداندن URL کامل تصویر در صورت وجود request
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = ("id", "product", "image", "image_url", "is_featured")
        read_only_fields = ("image_url",)
        extra_kwargs = {
            "image": {"required": True}
        }

    def get_image_url(self, obj):
        request = self.context.get("request")
        if obj.image:
            try:
                url = obj.image.url
            except ValueError:
                return None
            if request:
                return request.build_absolute_uri(url)
            return url
        return None

    @transaction.atomic
    def create(self, validated_data):
        product = validated_data["product"]
        should_feature = bool(validated_data.get("is_featured")) or not ProductImage.objects.filter(
            product=product,
            is_featured=True,
        ).exists()
        if should_feature:
            ProductImage.objects.filter(product=product, is_featured=True).update(is_featured=False)
        validated_data["is_featured"] = should_feature
        return super().create(validated_data)

    @transaction.atomic
    def update(self, instance, validated_data):
        requested_product = validated_data.pop("product", None)
        if requested_product and requested_product.pk != instance.product_id:
            raise serializers.ValidationError({"product": "انتقال تصویر به محصول دیگر مجاز نیست."})

        if validated_data.get("is_featured") is True:
            ProductImage.objects.filter(
                product_id=instance.product_id,
                is_featured=True,
            ).exclude(pk=instance.pk).update(is_featured=False)
        elif validated_data.get("is_featured") is False and instance.is_featured:
            replacement = ProductImage.objects.filter(product_id=instance.product_id).exclude(pk=instance.pk).first()
            if replacement:
                ProductImage.objects.filter(pk=replacement.pk).update(is_featured=True)
            else:
                validated_data["is_featured"] = True
        return super().update(instance, validated_data)


class ProductDocumentSerializer(serializers.ModelSerializer):
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = ProductDocument
        fields = ("id", "product", "title", "file", "file_url")
        read_only_fields = ("file_url",)

    def validate_file(self, value):
        return validate_product_document(value)

    def validate_product(self, value):
        if self.instance and value.pk != self.instance.product_id:
            raise serializers.ValidationError("انتقال سند به محصول دیگر مجاز نیست.")
        return value

    def get_file_url(self, obj):
        request = self.context.get("request")
        if obj.file:
            try:
                url = obj.file.url
            except ValueError:
                return None
            if request:
                return request.build_absolute_uri(url)
            return url
        return None


# -------------------------
# PricingTier & DeliveryLocation (for Offer)
# -------------------------
class PricingTierSerializer(serializers.ModelSerializer):
    class Meta:
        model = PricingTier
        fields = (
            "id",
            "offer",
            "tier_name",
            "unit_price",
            "price_basis",
            "minimum_quantity",
            "maximum_quantity",
            "condition_label",
            "dimension_width_mm",
            "dimension_length_mm",
            "is_negotiable",
            "price_verified_at",
        )
        read_only_fields = ("offer", "price_verified_at")

    def update(self, instance, validated_data):
        if "unit_price" in validated_data:
            instance.price_verified_at = timezone.now()
        return super().update(instance, validated_data)


class DeliveryLocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryLocation
        fields = ("id", "offer", "incoterm", "country", "province", "city", "port", "address")
        read_only_fields = ("offer",)


# -------------------------
# Offer
# -------------------------
class OfferReadSerializer(serializers.ModelSerializer):
    # nested read serializers
    pricing_tiers = PricingTierSerializer(many=True, read_only=True)
    delivery_options = DeliveryLocationSerializer(many=True, read_only=True)
    seller = SellerSerializer(read_only=True)
    product_id = serializers.PrimaryKeyRelatedField(source="product", queryset=Product.objects.all(), write_only=True)

    class Meta:
        model = Offer
        fields = ("id", "product", "product_id", "seller", "is_active", "created_at", "pricing_tiers", "delivery_options")
        read_only_fields = ("created_at", "product")


class OfferWriteSerializer(serializers.ModelSerializer):
    # برای ایجاد/به‌روزرسانی: seller و product به صورت id ارسال می‌شوند
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    seller = serializers.PrimaryKeyRelatedField(queryset=Seller.objects.all())

    class Meta:
        model = Offer
        fields = ("id", "product", "seller", "is_active", "created_at")
        read_only_fields = ("created_at",)


# -------------------------
# Product (main serializer)
# -------------------------
class RelatedProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ("id", "name", "slug", "short_description", "availability_status", "is_active")


class ProductListSerializer(serializers.ModelSerializer):
    # نمایش خلاصه محصول (لیست)
    category = ProductCategorySerializer(read_only=True)
    specification = ProductSpecificationSerializer(source="specifications", read_only=True)
    dynamic_specs = SpecificationValueSerializer(many=True, read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    documents = ProductDocumentSerializer(many=True, read_only=True)
    offers = OfferReadSerializer(many=True, read_only=True)
    related_products = RelatedProductSerializer(many=True, read_only=True)
    min_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    description = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = (
            "id",
            "name",
            "slug",
            "short_description",
            "description",
            "seo_title",
            "meta_description",
            "page_h1",
            "seo_faqs",
            "seo_index_mode",
            "related_products",
            "category",
            "is_active",
            "availability_status",
            "purchase_terms",
            "created_at",
            "updated_at",
            "specification",
            "dynamic_specs",
            "images",
            "documents",
            "offers",
            "min_price",
        )

    def get_description(self, obj):
        return sanitize_product_content_html(obj.description)


class ProductDetailSerializer(ProductListSerializer):
    suggested_products = serializers.SerializerMethodField()

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + ("suggested_products",)

    def get_suggested_products(self, obj):
        explicit_ids = set(obj.related_products.values_list("id", flat=True))
        queryset = Product.objects.filter(is_active=True).exclude(pk=obj.pk).exclude(pk__in=explicit_ids)
        if obj.category_id:
            queryset = queryset.filter(category_id=obj.category_id)
        try:
            grade = (obj.specifications.steel_grade or "").strip()
        except ProductSpecification.DoesNotExist:
            grade = ""
        if grade:
            grade_matches = queryset.filter(specifications__steel_grade__iexact=grade)
            if grade_matches.exists():
                queryset = grade_matches
        return RelatedProductSerializer(queryset.order_by("name")[:4], many=True).data


# -------------------------
# Simple serializers for CRUD where client supplies IDs
# -------------------------
class ProductWriteSerializer(serializers.ModelSerializer):
    category = serializers.PrimaryKeyRelatedField(queryset=ProductCategory.objects.all(), allow_null=True, required=False)

    class Meta:
        model = Product
        fields = (
            "id",
            "name",
            "slug",
            "short_description",
            "description",
            "category",
            "is_active",
            "availability_status",
            "purchase_terms",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")
        extra_kwargs = {"slug": {"required": False, "allow_blank": True}}

    def validate_short_description(self, value):
        return sanitize_plain_text(value, 500)

    def validate_description(self, value):
        return sanitize_product_content_html(value)

    def validate_category(self, value):
        if value is not None and not value.is_active:
            raise serializers.ValidationError("این دسته‌بندی غیرفعال است.")
        return value

    def validate_purchase_terms(self, value):
        if value in (None, ""):
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("شروط محصول باید به صورت لیست ارسال شود.")
        normalized = []
        for item in value:
            text = str(item or "").strip()
            if text:
                normalized.append(text[:500])
        return normalized


class ProductPageContentWriteSerializer(serializers.ModelSerializer):
    related_product_ids = serializers.PrimaryKeyRelatedField(
        source="related_products",
        many=True,
        queryset=Product.objects.all(),
        required=False,
    )

    class Meta:
        model = Product
        fields = (
            "short_description",
            "description",
            "seo_title",
            "meta_description",
            "page_h1",
            "seo_faqs",
            "seo_index_mode",
            "related_product_ids",
        )
        extra_kwargs = {
            "short_description": {"required": False, "allow_blank": True},
            "description": {"required": False, "allow_blank": True},
            "seo_title": {"required": False, "allow_blank": True},
            "meta_description": {"required": False, "allow_blank": True},
            "page_h1": {"required": False, "allow_blank": True},
            "seo_faqs": {"required": False},
            "seo_index_mode": {"required": False},
        }

    def validate_short_description(self, value):
        return sanitize_plain_text(value, 500)

    def validate_description(self, value):
        return sanitize_product_content_html(value)

    def validate_seo_title(self, value):
        return sanitize_plain_text(value, 255)

    def validate_meta_description(self, value):
        return sanitize_plain_text(value, 320)

    def validate_page_h1(self, value):
        return sanitize_plain_text(value, 255)

    def validate_seo_faqs(self, value):
        if value in (None, ""):
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("FAQ must be a list of question and answer objects.")
        if len(value) > 20:
            raise serializers.ValidationError("A product can have at most 20 FAQ entries.")
        normalized = []
        for item in value:
            if not isinstance(item, dict):
                raise serializers.ValidationError("Each FAQ entry must contain question and answer.")
            question = sanitize_plain_text(item.get("question"), 300)
            answer = sanitize_plain_text(item.get("answer"), 2000)
            if not question and not answer:
                continue
            if not question or not answer:
                raise serializers.ValidationError("Both question and answer are required for each FAQ entry.")
            normalized.append({"question": question, "answer": answer})
        return normalized

    def validate_related_product_ids(self, value):
        if self.instance and any(product.pk == self.instance.pk for product in value):
            raise serializers.ValidationError("A product cannot be related to itself.")
        return value

class StorefrontPriceSerializer(serializers.ModelSerializer):
    city = serializers.SerializerMethodField()

    class Meta:
        model = PricingTier
        fields = ("unit_price", "price_basis", "price_verified_at", "city")

    def get_city(self, obj):
        delivery = next(iter(obj.offer.delivery_options.all()), None)
        return (delivery.city or "") if delivery else ""


class ProductSummarySerializer(serializers.ModelSerializer):
    min_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    public_price = serializers.SerializerMethodField()
    recorded_price = serializers.SerializerMethodField()
    thumbnail = serializers.SerializerMethodField()
    steel_grade = serializers.SerializerMethodField()
    city = serializers.SerializerMethodField()
    is_indexable = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ["id", "name", "slug", "min_price", "public_price", "recorded_price", "thumbnail", "steel_grade", "city", "is_indexable"]

    def get_public_price(self, obj):
        candidates = (offer.storefront_tiers[0] for offer in obj.offers.all() if offer.storefront_tiers)
        tier = min(candidates, key=lambda tier: (tier.unit_price, tier.offer_id, tier.pk), default=None)
        return StorefrontPriceSerializer(tier).data if tier else None

    def get_recorded_price(self, obj):
        candidates = (
            offer.recorded_storefront_tiers[0] for offer in obj.offers.all()
            if offer.recorded_storefront_tiers
        )
        latest = max(candidates, key=lambda tier: (
            tier.price_verified_at is not None, tier.price_verified_at,
            -tier.unit_price, -tier.offer_id, -tier.pk,
        ), default=None)
        return StorefrontPriceSerializer(latest).data if latest else None

    def get_thumbnail(self, obj):
        first_image = obj.images.first()
        return self.context["request"].build_absolute_uri(first_image.image.url) if first_image else None

    def get_steel_grade(self, obj):
        try:
            return obj.specifications.steel_grade or ""
        except ProductSpecification.DoesNotExist:
            return ""

    def get_city(self, obj):
        for offer in obj.offers.all():
            for delivery in offer.delivery_options.all():
                if delivery.city:
                    return delivery.city
        return ""

    def get_is_indexable(self, obj):
        return obj.is_search_indexable()
# -------------------------
# Utility: small factory mapping for views
# -------------------------
# در viewset ها می‌توانی برای list/create از serializer متفاوت استفاده کنی:
#   def get_serializer_class(self):
#       if self.action in ['list', 'retrieve']:
#           return ProductListSerializer
#       return ProductWriteSerializer
#
# برای Offer:
#   def get_serializer_class(self):
#       if self.action in ['list', 'retrieve']:
#           return OfferReadSerializer
#       return OfferWriteSerializer
#
