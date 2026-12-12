from django.conf import settings
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone


class Customer(models.Model):
    """مشتریِ CRM — عمدتاً مشتریِ تلفنی/حضوریِ فروشِ فولاد.

    جدا از کاربرِ سایت است (که ممکن است اصلاً حساب نداشته باشد)، ولی در صورت وجود
    می‌توان به یک کاربرِ سایت لینکش کرد. شمارهٔ موبایل کلیدِ یکتاست تا بعداً تماسِ
    ورودی به همین مشتری وصل شود.
    """

    # مراحلِ قیفِ فروشِ B2B (به‌ترتیبِ پیشروی)
    STAGE_NEW = "new"
    STAGE_NURTURING = "nurturing"
    STAGE_PROPOSAL = "proposal"
    STAGE_NEGOTIATION = "negotiation"
    STAGE_WON = "won"
    STAGE_LOYAL = "loyal"
    STAGE_LOST = "lost"
    STAGE_CHOICES = [
        (STAGE_NEW, "سرنخ"),
        (STAGE_NURTURING, "پرورش/اعتمادسازی"),
        (STAGE_PROPOSAL, "پیش‌فاکتور"),
        (STAGE_NEGOTIATION, "مذاکره/قرارداد"),
        (STAGE_WON, "مشتری فعال"),
        (STAGE_LOYAL, "وفادار"),
        (STAGE_LOST, "ازدست‌رفته"),
    ]
    # مراحلی که «بسته‌شدهٔ موفق» محسوب می‌شوند (برای نرخ تبدیل/CLV)
    STAGE_CLOSED_WON = (STAGE_WON, STAGE_LOYAL)

    SOURCE_INCOMING_CALL = "incoming_call"
    SOURCE_REFERRAL = "referral"
    SOURCE_WEBSITE = "website"
    SOURCE_STORE_PURCHASE = "store_purchase"
    SOURCE_CHAT = "chat"
    SOURCE_INSTAGRAM = "instagram"
    SOURCE_WALK_IN = "walk_in"
    SOURCE_ASSISTANT = "assistant"
    SOURCE_LINKEDIN = "linkedin"
    SOURCE_EXHIBITION = "exhibition"
    SOURCE_ASSOCIATION = "association"
    SOURCE_B2B_PLATFORM = "b2b_platform"
    SOURCE_COLD_CALL = "cold_call"
    SOURCE_FIELD_SALES = "field_sales"
    SOURCE_OTHER = "other"
    SOURCE_CHOICES = [
        (SOURCE_INCOMING_CALL, "تماس ورودی"),
        (SOURCE_REFERRAL, "معرفی"),
        (SOURCE_WEBSITE, "ثبت‌نام سایت"),
        (SOURCE_STORE_PURCHASE, "خرید از سایت"),
        (SOURCE_CHAT, "چت فروش"),
        (SOURCE_INSTAGRAM, "اینستاگرام"),
        (SOURCE_WALK_IN, "مراجعه حضوری"),
        (SOURCE_ASSISTANT, "دستیار"),
        (SOURCE_LINKEDIN, "لینکدین"),
        (SOURCE_EXHIBITION, "نمایشگاه"),
        (SOURCE_ASSOCIATION, "انجمن/سندیکا"),
        (SOURCE_B2B_PLATFORM, "پلتفرم B2B"),
        (SOURCE_COLD_CALL, "تماس سرد"),
        (SOURCE_FIELD_SALES, "بازاریابی میدانی"),
        (SOURCE_OTHER, "سایر"),
    ]

    class DecisionRole(models.TextChoices):
        UNKNOWN = "unknown", "نامشخص"
        YES = "yes", "تصمیم‌گیرندهٔ نهایی"
        NO = "no", "تصمیم‌گیرندهٔ نهایی نیست"

    name = models.CharField(max_length=160, verbose_name="نام")
    job_title = models.CharField(max_length=160, blank=True, default="", verbose_name="سمت در مجموعه")
    decision_role = models.CharField(
        max_length=7, choices=DecisionRole.choices, default=DecisionRole.UNKNOWN,
        verbose_name="نقش در تصمیم خرید",
    )
    phone = models.CharField(max_length=32, unique=True, db_index=True, verbose_name="موبایل")
    company = models.CharField(max_length=200, blank=True, default="", verbose_name="شرکت")
    business_sector = models.CharField(max_length=160, blank=True, default="", db_default="", verbose_name="رستهٔ کاری")
    city = models.CharField(max_length=100, blank=True, default="", verbose_name="شهر")
    province = models.CharField(max_length=100, blank=True, default="", verbose_name="استان")
    note = models.TextField(blank=True, default="", verbose_name="یادداشت")
    extra_phones = models.JSONField(default=list, blank=True, verbose_name="شماره‌های دیگر")
    product_interests = models.ManyToManyField(
        "products.ProductCategory",
        blank=True,
        related_name="crm_consumers",
        verbose_name="دسته‌های محصول مصرفی",
    )
    stage = models.CharField(
        max_length=12,
        choices=STAGE_CHOICES,
        default=STAGE_NEW,
        db_index=True,
        verbose_name="مرحله",
    )
    source = models.CharField(
        max_length=16,
        choices=SOURCE_CHOICES,
        default=SOURCE_OTHER,
        db_index=True,
        verbose_name="منبع",
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_customer",
        verbose_name="کاربر سایت (اختیاری)",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="ثبت‌کننده",
        help_text="کاربری که این مشتری را ثبت کرده؛ خالی یعنی به‌صورتِ خودکار (سیستم) ساخته شده.",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_crm_customers",
        verbose_name="کارشناس فروش",
    )
    is_active = models.BooleanField(default=True, db_index=True, verbose_name="فعال")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "مشتری"
        verbose_name_plural = "مشتریان"
        indexes = [
            models.Index(fields=["name"]),
            models.Index(fields=["company"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.phone})"

    @property
    def balance(self):
        """مانده (بدهی) به تومان = جمعِ خریدها − جمعِ پرداخت‌ها + جمعِ تعدیل‌ها.

        مثبت یعنی مشتری به ما بدهکار است.
        """
        agg = self.transactions.aggregate(
            purchase=Sum("amount", filter=Q(kind=CustomerTransaction.KIND_PURCHASE)),
            payment=Sum("amount", filter=Q(kind=CustomerTransaction.KIND_PAYMENT)),
            adjustment=Sum("amount", filter=Q(kind=CustomerTransaction.KIND_ADJUSTMENT)),
        )
        purchase = agg["purchase"] or 0
        payment = agg["payment"] or 0
        adjustment = agg["adjustment"] or 0
        return purchase - payment + adjustment


class CustomerAssignmentHistory(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="assignment_history")
    previous_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_assignment_history_from",
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_assignment_history_to",
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_assignment_changes",
    )
    reason = models.CharField(max_length=255, blank=True, default="")
    changed_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-changed_at", "-id"]
        verbose_name = "تاریخچهٔ واگذاری مشتری"
        verbose_name_plural = "تاریخچهٔ واگذاری مشتری"


class CustomerTransaction(models.Model):
    """دفترِ حساب مشتری: خرید (بدهکار)، پرداخت (بستانکار)، یا تعدیل/مانده اولیه."""

    KIND_PURCHASE = "purchase"
    KIND_PAYMENT = "payment"
    KIND_ADJUSTMENT = "adjustment"
    KIND_CHOICES = [
        (KIND_PURCHASE, "خرید"),
        (KIND_PAYMENT, "پرداخت"),
        (KIND_ADJUSTMENT, "تعدیل/مانده اولیه"),
    ]

    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="transactions",
        verbose_name="مشتری",
    )
    kind = models.CharField(
        max_length=12,
        choices=KIND_CHOICES,
        default=KIND_PURCHASE,
        db_index=True,
        verbose_name="نوع",
    )
    amount = models.BigIntegerField(
        verbose_name="مبلغ (تومان)",
        help_text="برای خرید/پرداخت مثبت؛ تعدیل می‌تواند منفی باشد.",
    )
    description = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="شرح",
        help_text="مثلاً «۲۰ تن میلگرد ۱۴ ذوب».",
    )
    occurred_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="تاریخ واقعی",
        help_text="تاریخِ واقعیِ خرید/پرداخت؛ خالی یعنی همین حالا.",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at", "-created_at"]
        verbose_name = "تراکنش مشتری"
        verbose_name_plural = "تراکنش‌های مشتری"
        indexes = [
            models.Index(fields=["customer", "kind"]),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} {self.amount:,} - {self.customer.name}"


class CustomerActivity(models.Model):
    """یک تعاملِ ثبت‌شده با مشتری (تماس/پیام/جلسه/یادداشت) که می‌تواند یک پیگیریِ آینده هم زمان‌بندی کند.

    هر ردیف هم «چه اتفاقی افتاد» را نگه می‌دارد و هم می‌تواند «قدمِ بعدی کِی است» را. پیگیریِ باز
    یعنی `follow_up_at` پر است و `follow_up_done` هنوز False؛ داشبوردِ روزانه روی همین کوئری می‌نشیند.
    """

    KIND_CALL = "call"
    KIND_MESSAGE = "message"
    KIND_MEETING = "meeting"
    KIND_NOTE = "note"
    KIND_STAGE = "stage"
    KIND_CHOICES = [
        (KIND_CALL, "تماس"),
        (KIND_MESSAGE, "پیام"),
        (KIND_MEETING, "جلسه"),
        (KIND_NOTE, "یادداشت"),
        (KIND_STAGE, "تغییر مرحله"),
    ]

    CHANNEL_PHONE = "phone"
    CHANNEL_WHATSAPP = "whatsapp"
    CHANNEL_TELEGRAM = "telegram"
    CHANNEL_BALE = "bale"
    CHANNEL_RUBIKA = "rubika"
    CHANNEL_OTHER = "other"
    CHANNEL_CHOICES = [
        (CHANNEL_PHONE, "تلفن"),
        (CHANNEL_WHATSAPP, "واتساپ"),
        (CHANNEL_TELEGRAM, "تلگرام"),
        (CHANNEL_BALE, "بله"),
        (CHANNEL_RUBIKA, "روبیکا"),
        (CHANNEL_OTHER, "سایر"),
    ]

    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="activities",
        verbose_name="مشتری",
    )
    opportunity = models.ForeignKey(
        "CrmOpportunity",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="activities",
        verbose_name="فرصت فروش",
    )
    kind = models.CharField(
        max_length=10,
        choices=KIND_CHOICES,
        default=KIND_CALL,
        db_index=True,
        verbose_name="نوع",
    )
    channel = models.CharField(
        max_length=16,
        choices=CHANNEL_CHOICES,
        blank=True,
        default="",
        verbose_name="کانال ارتباط",
    )
    body = models.TextField(
        blank=True,
        default="",
        verbose_name="شرح",
        help_text="چه گفته شد / نتیجه چه بود.",
    )
    direction = models.CharField(
        max_length=10,
        choices=[("inbound", "دریافتی"), ("outbound", "ارسالی"), ("internal", "داخلی")],
        default="internal",
        db_index=True,
        verbose_name="جهت تعامل",
    )
    result = models.CharField(max_length=120, blank=True, default="", verbose_name="نتیجه")
    external_message_key = models.CharField(
        max_length=180,
        blank=True,
        default="",
        db_index=True,
        verbose_name="شناسه پیام بیرونی",
    )
    mobile_event_uuid = models.UUIDField(
        null=True,
        blank=True,
        unique=True,
        verbose_name="شناسه ثبت موبایل",
    )
    occurred_at = models.DateTimeField(
        default=timezone.now,
        db_index=True,
        verbose_name="زمان تعامل",
    )

    # پیگیریِ آینده (اختیاری) روی همین ردیف
    follow_up_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        verbose_name="پیگیری بعدی",
        help_text="تاریخِ قدمِ بعدی؛ خالی یعنی پیگیری‌ای زمان‌بندی نشده.",
    )
    follow_up_note = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="شرحِ پیگیری",
        help_text="مثلاً «دوباره زنگ بزن و قیمت نهایی را بده».",
    )
    follow_up_done = models.BooleanField(default=False, db_index=True, verbose_name="پیگیری انجام شد")
    follow_up_done_at = models.DateTimeField(null=True, blank=True, verbose_name="زمان انجام پیگیری")

    # فقط برای نوعِ «تغییر مرحله» پر می‌شوند (تاریخچهٔ قیف برای KPI)
    stage_from = models.CharField(max_length=12, blank=True, default="", verbose_name="مرحلهٔ قبلی")
    stage_to = models.CharField(max_length=12, blank=True, default="", db_index=True, verbose_name="مرحلهٔ جدید")

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-occurred_at", "-id"]
        verbose_name = "فعالیت مشتری"
        verbose_name_plural = "فعالیت‌های مشتری"
        indexes = [
            models.Index(fields=["customer", "occurred_at"]),
            models.Index(fields=["follow_up_done", "follow_up_at"]),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} - {self.customer.name}"


class CrmCustomerMobilePreference(models.Model):
    """Per-user mobile CRM favorites and direct chat links."""

    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="mobile_preferences",
        verbose_name="مشتری",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="crm_mobile_customer_preferences",
        verbose_name="کاربر CRM",
    )
    is_favorite = models.BooleanField(default=False, db_index=True, verbose_name="مشتری ویژه")
    bale_chat_url = models.CharField(max_length=500, blank=True, default="", verbose_name="لینک چت بله")
    rubika_chat_url = models.CharField(max_length=500, blank=True, default="", verbose_name="لینک چت روبیکا")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "customer"], name="uniq_crm_mobile_customer_pref"),
        ]
        indexes = [
            models.Index(fields=["user", "is_favorite"], name="crm_mobile_favorite_idx"),
        ]
        verbose_name = "ترجیحات CRM موبایل"
        verbose_name_plural = "ترجیحات CRM موبایل"

    @property
    def has_open_follow_up(self):
        return bool(self.follow_up_at) and not self.follow_up_done


class CrmOpportunity(models.Model):
    """A sales need/deal tracked independently from the customer's lifecycle stage."""

    STAGE_NEW_INQUIRY = "new_inquiry"
    STAGE_QUALIFIED = "qualified"
    STAGE_PRICING = "pricing"
    STAGE_QUOTE_SENT = "quote_sent"
    STAGE_PAYMENT_PENDING = "payment_pending"
    STAGE_FULFILLMENT = "fulfillment"
    STAGE_WON = "won"
    STAGE_LOST = "lost"
    STAGE_CHOICES = [
        (STAGE_NEW_INQUIRY, "استعلام جدید"),
        (STAGE_QUALIFIED, "نیاز تکمیل‌شده"),
        (STAGE_PRICING, "قیمت‌گذاری و موجودی"),
        (STAGE_QUOTE_SENT, "پیشنهاد ارسال‌شده"),
        (STAGE_PAYMENT_PENDING, "در انتظار پرداخت"),
        (STAGE_FULFILLMENT, "اجرا، بارگیری و حمل"),
        (STAGE_WON, "فروش موفق"),
        (STAGE_LOST, "ازدست‌رفته"),
    ]
    OPEN_STAGES = (
        STAGE_NEW_INQUIRY,
        STAGE_QUALIFIED,
        STAGE_PRICING,
        STAGE_QUOTE_SENT,
        STAGE_PAYMENT_PENDING,
        STAGE_FULFILLMENT,
    )
    CLOSED_STAGES = (STAGE_WON, STAGE_LOST)
    DEFAULT_PROBABILITY = {
        STAGE_NEW_INQUIRY: 10,
        STAGE_QUALIFIED: 25,
        STAGE_PRICING: 40,
        STAGE_QUOTE_SENT: 55,
        STAGE_PAYMENT_PENDING: 75,
        STAGE_FULFILLMENT: 90,
        STAGE_WON: 100,
        STAGE_LOST: 0,
    }

    SOURCE_MANUAL = "manual"
    SOURCE_ASSISTANT_INQUIRY = "assistant_inquiry"
    SOURCE_STORE_ORDER = "store_order"
    SOURCE_BALE = "bale"
    SOURCE_CHOICES = [
        (SOURCE_MANUAL, "ثبت دستی"),
        (SOURCE_ASSISTANT_INQUIRY, "استعلام دستیار سایت"),
        (SOURCE_STORE_ORDER, "سفارش مستقیم سایت"),
        (SOURCE_BALE, "ربات بله"),
    ]

    customer = models.ForeignKey(
        Customer,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="opportunities",
        verbose_name="مشتری",
    )
    title = models.CharField(max_length=240, verbose_name="عنوان فرصت")
    stage = models.CharField(
        max_length=24,
        choices=STAGE_CHOICES,
        default=STAGE_NEW_INQUIRY,
        db_index=True,
        verbose_name="مرحله فرصت",
    )
    source_type = models.CharField(
        max_length=24,
        choices=SOURCE_CHOICES,
        default=SOURCE_MANUAL,
        db_index=True,
        verbose_name="منبع فرصت",
    )
    source_id = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_index=True,
        verbose_name="شناسه رکورد منبع",
    )
    source_status = models.CharField(max_length=32, blank=True, default="", verbose_name="وضعیت منبع")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_owned_opportunities",
        verbose_name="مسئول فروش",
    )
    expected_value_irr = models.BigIntegerField(default=0, verbose_name="ارزش مورد انتظار (ریال)")
    probability = models.PositiveSmallIntegerField(default=10, verbose_name="احتمال موفقیت")
    need_details = models.TextField(blank=True, default="", verbose_name="شرح نیاز")
    next_action = models.CharField(max_length=255, blank=True, default="", verbose_name="اقدام بعدی")
    next_follow_up_at = models.DateTimeField(null=True, blank=True, db_index=True, verbose_name="پیگیری بعدی")
    lost_reason = models.CharField(max_length=255, blank=True, default="", verbose_name="دلیل شکست")
    metadata = models.JSONField(default=dict, blank=True, verbose_name="اطلاعات منبع")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_created_opportunities",
        verbose_name="ثبت‌کننده",
    )
    is_active = models.BooleanField(default=True, db_index=True, verbose_name="فعال")
    closed_at = models.DateTimeField(null=True, blank=True, db_index=True, verbose_name="زمان بسته‌شدن")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        verbose_name = "فرصت فروش"
        verbose_name_plural = "فرصت‌های فروش"
        indexes = [
            models.Index(fields=["source_type", "source_id"]),
            models.Index(fields=["stage", "updated_at"]),
            models.Index(fields=["owner", "stage"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["source_type", "source_id"],
                condition=~Q(source_id=""),
                name="customers_unique_opportunity_source",
            ),
            models.CheckConstraint(
                check=Q(probability__gte=0, probability__lte=100),
                name="customers_opportunity_probability_0_100",
            ),
        ]

    def __str__(self):
        return f"{self.title} - {self.get_stage_display()}"


class CrmFollowUp(models.Model):
    """A durable, assignable customer follow-up, optionally linked to its timeline activity."""

    STATUS_PENDING = "pending"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_PENDING, "در انتظار"),
        (STATUS_COMPLETED, "انجام‌شده"),
        (STATUS_CANCELLED, "لغوشده"),
    ]
    CHANNEL_CALL = "call"
    CHANNEL_SMS = "sms"
    CHANNEL_WHATSAPP = "whatsapp"
    CHANNEL_TELEGRAM = "telegram"
    CHANNEL_BALE = "bale"
    CHANNEL_RUBIKA = "rubika"
    CHANNEL_MEETING = "meeting"
    CHANNEL_OTHER = "other"
    CHANNEL_CHOICES = [
        (CHANNEL_CALL, "تماس"),
        (CHANNEL_SMS, "پیامک"),
        (CHANNEL_WHATSAPP, "واتساپ"),
        (CHANNEL_TELEGRAM, "تلگرام"),
        (CHANNEL_BALE, "بله"),
        (CHANNEL_RUBIKA, "روبیکا"),
        (CHANNEL_MEETING, "جلسه"),
        (CHANNEL_OTHER, "سایر"),
    ]

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="crm_follow_ups")
    opportunity = models.ForeignKey(
        CrmOpportunity, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_follow_ups"
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_follow_ups"
    )
    source_activity = models.OneToOneField(
        CustomerActivity,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="crm_follow_up",
    )
    title = models.CharField(max_length=255, blank=True, default="", verbose_name="اقدام بعدی")
    channel = models.CharField(max_length=12, choices=CHANNEL_CHOICES, default=CHANNEL_CALL)
    due_at = models.DateTimeField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    result = models.TextField(blank=True, default="")
    reminder_metadata = models.JSONField(default=dict, blank=True)
    idempotency_key = models.CharField(max_length=180, unique=True, null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["due_at", "created_at", "id"]
        indexes = [models.Index(fields=["status", "due_at"]), models.Index(fields=["owner", "status", "due_at"])]
        verbose_name = "پیگیری CRM"
        verbose_name_plural = "پیگیری‌های CRM"


class CrmTask(models.Model):
    """Internal CRM work; only the responsible operator can receive due reminders."""

    STATUS_OPEN = "open"
    STATUS_COMPLETED = "completed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_OPEN, "باز"),
        (STATUS_COMPLETED, "انجام‌شده"),
        (STATUS_CANCELLED, "لغوشده"),
    ]

    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.CASCADE, related_name="crm_tasks"
    )
    opportunity = models.ForeignKey(
        CrmOpportunity, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_tasks"
    )
    source_order_id = models.CharField(max_length=64, blank=True, default="", db_index=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_tasks"
    )
    title = models.CharField(max_length=240)
    description = models.TextField(blank=True, default="")
    trigger = models.CharField(max_length=40, blank=True, default="", db_index=True)
    due_at = models.DateTimeField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_OPEN, db_index=True)
    result = models.TextField(blank=True, default="")
    idempotency_key = models.CharField(max_length=180, unique=True, null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["due_at", "created_at", "id"]
        indexes = [models.Index(fields=["status", "due_at"]), models.Index(fields=["owner", "status", "due_at"])]
        verbose_name = "کار CRM"
        verbose_name_plural = "کارهای CRM"


class CrmAutomationRun(models.Model):
    """Durable audit and retry record for the small CRM automation whitelist."""

    TRIGGER_CUSTOMER_CREATED = "customer.created"
    TRIGGER_OPPORTUNITY_STAGE_CHANGED = "opportunity.stage_changed"
    TRIGGER_CHOICES = [
        (TRIGGER_CUSTOMER_CREATED, "سرنخ جدید"),
        (TRIGGER_OPPORTUNITY_STAGE_CHANGED, "تغییر مرحله فرصت"),
    ]
    STATUS_PENDING = "pending"
    STATUS_PROCESSING = "processing"
    STATUS_SUCCEEDED = "succeeded"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_PENDING, "در انتظار"),
        (STATUS_PROCESSING, "در حال اجرا"),
        (STATUS_SUCCEEDED, "انجام‌شده"),
        (STATUS_FAILED, "ناموفق"),
    ]

    event_key = models.CharField(max_length=180, unique=True)
    trigger = models.CharField(max_length=40, choices=TRIGGER_CHOICES, db_index=True)
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_automation_runs"
    )
    opportunity = models.ForeignKey(
        CrmOpportunity, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_automation_runs"
    )
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True, default="")
    payload = models.JSONField(default=dict, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "updated_at"])]
        verbose_name = "اجرای اتوماسیون CRM"
        verbose_name_plural = "اجراهای اتوماسیون CRM"


class CrmContactChannel(models.Model):
    """وضعیت اجازهٔ ارتباط با مشتری در هر کانال، همراه با منبع ثبت."""

    CHANNEL_SMS = "sms"
    CHANNEL_BALE = "bale"
    CHANNEL_CHOICES = [(CHANNEL_SMS, "پیامک"), (CHANNEL_BALE, "بله")]
    CONSENT_UNKNOWN = "unknown"
    CONSENT_GRANTED = "granted"
    CONSENT_REVOKED = "revoked"
    SOURCE_PRIMARY_PHONE_CHANGED = "primary_phone_changed"
    CONSENT_CHOICES = [
        (CONSENT_UNKNOWN, "نامشخص"),
        (CONSENT_GRANTED, "مجاز"),
        (CONSENT_REVOKED, "لغوشده"),
    ]

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="contact_channels")
    channel = models.CharField(max_length=8, choices=CHANNEL_CHOICES)
    consent = models.CharField(max_length=8, choices=CONSENT_CHOICES, default=CONSENT_UNKNOWN, db_index=True)
    source = models.CharField(max_length=80, blank=True, default="manual")
    consented_at = models.DateTimeField(null=True, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def manual_send_allowed(self):
        """ارسال تکی را برای لغو اجازه یا شمارهٔ جدیدِ در انتظار بررسی مسدود می‌کند."""
        return self.consent == self.CONSENT_GRANTED or (
            self.consent == self.CONSENT_UNKNOWN and self.source != self.SOURCE_PRIMARY_PHONE_CHANGED
        )

    class Meta:
        ordering = ["channel", "id"]
        constraints = [
            models.UniqueConstraint(fields=["customer", "channel"], name="customers_unique_contact_channel")
        ]
        indexes = [models.Index(fields=["channel", "consent"])]
        verbose_name = "رضایت کانال ارتباطی"
        verbose_name_plural = "رضایت کانال‌های ارتباطی"


class CrmOpportunityStageHistory(models.Model):
    """Idempotent audit trail for automatic and manual opportunity transitions."""

    opportunity = models.ForeignKey(
        CrmOpportunity,
        on_delete=models.CASCADE,
        related_name="stage_history",
        verbose_name="فرصت",
    )
    from_stage = models.CharField(max_length=24, blank=True, default="", verbose_name="مرحله قبلی")
    to_stage = models.CharField(max_length=24, db_index=True, verbose_name="مرحله جدید")
    event = models.CharField(max_length=80, blank=True, default="", verbose_name="رویداد")
    event_key = models.CharField(
        max_length=180,
        null=True,
        blank=True,
        unique=True,
        verbose_name="کلید یکتای رویداد",
    )
    reason = models.CharField(max_length=255, blank=True, default="", verbose_name="دلیل")
    actor_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="کاربر عامل",
    )
    metadata = models.JSONField(default=dict, blank=True, verbose_name="اطلاعات رویداد")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "تاریخچه مرحله فرصت"
        verbose_name_plural = "تاریخچه مراحل فرصت‌ها"
        indexes = [models.Index(fields=["opportunity", "created_at"])]

    def __str__(self):
        return f"{self.opportunity_id}: {self.from_stage or '-'} -> {self.to_stage}"


class CrmSyncEvent(models.Model):
    """Retryable record of website-to-CRM synchronization attempts."""

    STATUS_PENDING = "pending"
    STATUS_PROCESSED = "processed"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_PENDING, "در انتظار"),
        (STATUS_PROCESSED, "انجام‌شده"),
        (STATUS_FAILED, "ناموفق"),
    ]

    source_type = models.CharField(max_length=24, choices=CrmOpportunity.SOURCE_CHOICES, db_index=True)
    source_id = models.CharField(max_length=64, db_index=True)
    event_key = models.CharField(max_length=180, unique=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True, default="")
    payload = models.JSONField(default=dict, blank=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "رویداد همگام‌سازی CRM"
        verbose_name_plural = "رویدادهای همگام‌سازی CRM"
        indexes = [models.Index(fields=["status", "updated_at"])]

    def __str__(self):
        return f"{self.source_type}:{self.source_id} ({self.status})"


class CrmMobileCallPolicy(models.Model):
    MODE_ASK = "ASK"
    MODE_OFF = "OFF"
    MODE_CHOICES = [(MODE_ASK, "پرسش"), (MODE_OFF, "خاموش")]
    ACTION_REGISTER = "REGISTER"
    ACTION_DISCARD = "DISCARD"
    ACTION_CHOICES = [(ACTION_REGISTER, "ثبت"), (ACTION_DISCARD, "ثبت نکن")]

    role_code = models.CharField(max_length=32, unique=True)
    mode = models.CharField(max_length=8, choices=MODE_CHOICES, default=MODE_ASK)
    default_action = models.CharField(max_length=8, choices=ACTION_CHOICES, default=ACTION_DISCARD)
    revision = models.PositiveIntegerField(default=1)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "سیاست ثبت تماس CRM موبایل"
        verbose_name_plural = "سیاست‌های ثبت تماس CRM موبایل"


class CrmMobileCallPolicyRevision(models.Model):
    policy = models.ForeignKey(CrmMobileCallPolicy, on_delete=models.PROTECT, related_name="history")
    revision = models.PositiveIntegerField()
    mode = models.CharField(max_length=8, choices=CrmMobileCallPolicy.MODE_CHOICES)
    default_action = models.CharField(max_length=8, choices=CrmMobileCallPolicy.ACTION_CHOICES)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-revision"]
        constraints = [
            models.UniqueConstraint(fields=["policy", "revision"], name="customers_mobile_policy_revision_unique")
        ]


class CrmMobileCallCapture(models.Model):
    STATUS_LINKED = "linked"
    STATUS_PENDING_REVIEW = "pending_review"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = [
        (STATUS_LINKED, "متصل"),
        (STATUS_PENDING_REVIEW, "در انتظار بررسی"),
        (STATUS_REJECTED, "ردشده و پاک‌سازی‌شده"),
    ]
    DIRECTION_CHOICES = [("inbound", "دریافتی"), ("outbound", "ارسالی")]

    event_uuid = models.UUIDField(unique=True)
    customer_profile = models.JSONField(default=dict, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="crm_mobile_call_captures"
    )
    role_code = models.CharField(max_length=32)
    policy_revision = models.ForeignKey(CrmMobileCallPolicyRevision, on_delete=models.PROTECT)
    source = models.CharField(max_length=12, default="MANUAL")
    phone = models.CharField(max_length=32, blank=True, default="")
    direction = models.CharField(max_length=10, choices=DIRECTION_CHOICES)
    outcome = models.CharField(max_length=32, blank=True, default="other")
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    call_at = models.DateTimeField()
    consented_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)
    summary = models.TextField()
    next_action = models.CharField(max_length=255, blank=True, default="")
    next_due_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING_REVIEW, db_index=True)
    customer = models.ForeignKey(
        Customer, null=True, blank=True, on_delete=models.SET_NULL, related_name="mobile_call_captures"
    )
    activity = models.OneToOneField(
        CustomerActivity, null=True, blank=True, on_delete=models.SET_NULL, related_name="mobile_call_capture"
    )
    task = models.OneToOneField(CrmTask, null=True, blank=True, on_delete=models.SET_NULL, related_name="mobile_call_capture")
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="crm_mobile_call_resolutions"
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["actor", "status", "created_at"])]
        verbose_name = "ثبت تماس CRM موبایل"
        verbose_name_plural = "ثبت‌های تماس CRM موبایل"


class CrmDueReminder(models.Model):
    """One private Bale delivery attempt per work item, responsible user and deadline."""

    kind = models.CharField(max_length=12)
    work_id = models.PositiveBigIntegerField()
    due_at = models.DateTimeField()
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    status = models.CharField(max_length=10, default="sending")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["kind", "work_id", "due_at", "recipient"],
                name="customers_unique_due_reminder",
            ),
        ]


class CrmContactCardRequest(models.Model):
    """The operator's explicit instruction to send one public contact card."""

    key = models.CharField(max_length=100, unique=True)
    customer = models.ForeignKey(Customer, null=True, on_delete=models.CASCADE, related_name="contact_cards")
    capture = models.OneToOneField(
        CrmMobileCallCapture, null=True, blank=True, on_delete=models.CASCADE, related_name="contact_card"
    )
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    text = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)


class CrmContactCardDelivery(models.Model):
    request = models.ForeignKey(CrmContactCardRequest, on_delete=models.CASCADE, related_name="deliveries")
    channel = models.CharField(max_length=12)
    phone = models.CharField(max_length=11)
    chat_url = models.URLField(max_length=350, blank=True, db_default='', default='')
    status = models.CharField(max_length=20, db_index=True)
    chat_id = models.CharField(max_length=24, blank=True)
    invite_digest = models.CharField(max_length=64, null=True, blank=True, unique=True)
    invite_expires_at = models.DateTimeField(null=True, blank=True)
    invite_for_sms = models.CharField(max_length=160, blank=True)
    reference = models.CharField(max_length=80, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["request", "channel"], name="customers_contact_card_channel_unique"),
        ]


class CrmContactCardTelegramBinding(models.Model):
    """An independently verified private chat, scoped to a specific CRM contact and line."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="contact_card_telegram_bindings")
    phone = models.CharField(max_length=11)
    chat_id = models.PositiveBigIntegerField()
    is_active = models.BooleanField(default=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    verified_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["customer", "phone"], name="customers_contact_card_binding_unique"),
            models.UniqueConstraint(fields=["chat_id"], condition=Q(is_active=True), name="customers_contact_card_chat_unique"),
        ]



class PerformanceGoal(models.Model):
    """هدف شخصی یا تیمی همراه با سابقهٔ تغییر و تأیید پاداش."""

    class Metric(models.TextChoices):
        COMPLETED = "completed", "کار نتیجه‌دار"
        NEW_OPPORTUNITIES = "new_opportunities", "فرصت جدید"
        WON = "won", "فروش موفق"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    period = models.CharField(max_length=8, choices=[("week", "هفته"), ("season", "فصل")])
    starts_on = models.DateField()
    metric = models.CharField(max_length=24, choices=Metric.choices, default=Metric.COMPLETED)
    title = models.CharField(max_length=120)
    target = models.PositiveIntegerField()
    reward = models.CharField(max_length=160, blank=True)
    revisions = models.JSONField(default=list, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    approved_count = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("owner", "period", "starts_on", "metric"), name="unique_person_performance_goal_metric"),
            models.UniqueConstraint(fields=("period", "starts_on", "metric"), condition=models.Q(owner__isnull=True), name="unique_team_performance_goal_metric"),
            models.CheckConstraint(condition=models.Q(target__gt=0), name="performance_goal_positive"),
        ]


class PerformanceReview(models.Model):
    """مرور خصوصی صاحب برنامه برای یک هفتهٔ شمسی."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    starts_on = models.DateField()
    win = models.TextField(blank=True)
    blocker = models.TextField(blank=True)
    next_action = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("owner", "starts_on"), name="unique_weekly_performance_review")]


class PerformanceCredit(models.Model):
    """اعتبار یکتای کار نتیجه‌دار با انتساب ثابت هنگام تکمیل."""

    kind = models.CharField(max_length=16)
    item_id = models.PositiveBigIntegerField()
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    occurred_at = models.DateTimeField(db_index=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=("kind", "item_id"), name="unique_performance_credit")]
        indexes = [models.Index(fields=("owner", "occurred_at"), name="performance_owner_date_idx")]


class PerformanceReschedule(models.Model):
    """موعد قبلی و جدید کار و دلیل جابه‌جایی ثبت می‌شوند."""

    kind = models.CharField(max_length=16)
    item_id = models.PositiveBigIntegerField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    previous_due_at = models.DateTimeField()
    due_at = models.DateTimeField()
    reason = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
