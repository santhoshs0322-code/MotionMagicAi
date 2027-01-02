import uuid
from django.db import models
from django.utils import timezone
from .limits import CREATION_PROMPT_MAX_LENGTH
from django.db.models import Q


class WebVisitorDay(models.Model):
    day = models.DateField()
    visitor_hash = models.CharField(max_length=64)
    views = models.PositiveIntegerField(default=0)
    admitted_views = models.PositiveIntegerField(default=0)
    new_browser = models.BooleanField(default=False)
    source = models.CharField(max_length=30, default="unknown")
    device = models.CharField(max_length=12, default="unknown")
    landing = models.CharField(max_length=30, default="/")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["day", "visitor_hash"], name="web_visitor_day_unique")]


class WebUserProfile(models.Model):
    account = models.OneToOneField("Account", on_delete=models.PROTECT, primary_key=True)
    registered_on_web = models.BooleanField(default=False)
    first_seen = models.DateTimeField(default=timezone.now, db_index=True)
    last_login = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(default=timezone.now, db_index=True)


class WebUserDay(models.Model):
    account = models.ForeignKey("Account", on_delete=models.PROTECT)
    day = models.DateField(db_index=True)
    logins = models.PositiveIntegerField(default=0)
    visits = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["account", "day"], name="web_user_day_unique")]


class WebGeneration(models.Model):
    job = models.OneToOneField("Job", on_delete=models.PROTECT, primary_key=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    testing = models.BooleanField(default=False)


class WebFeedback(models.Model):
    account = models.ForeignKey("Account", on_delete=models.PROTECT)
    job = models.OneToOneField("Job", null=True, on_delete=models.PROTECT)
    context = models.CharField(max_length=12)
    outcome = models.CharField(max_length=12)
    rating = models.CharField(max_length=12, blank=True)
    interest = models.CharField(max_length=12, blank=True)
    comment = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["account"], condition=Q(context="credits"), name="web_credit_feedback_once"),
            models.CheckConstraint(condition=(Q(context="generation", job__isnull=False) | Q(context="credits", job__isnull=True)), name="web_feedback_context"),
            models.CheckConstraint(condition=Q(outcome__in=("submitted", "dismissed")), name="web_feedback_outcome"),
            models.CheckConstraint(condition=Q(rating__in=("", "like", "dislike")), name="web_feedback_rating"),
            models.CheckConstraint(condition=Q(interest__in=("", "yes", "no", "maybe")), name="web_feedback_interest"),
        ]


class UserFeedback(models.Model):
    PLATFORM_CHOICES = [("web", "Web"), ("android", "Android")]
    TOPIC_CHOICES = [("bug", "Bug"), ("idea", "Feature idea"), ("experience", "Experience"), ("other", "Other")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey("Account", on_delete=models.PROTECT)
    platform = models.CharField(max_length=8, choices=PLATFORM_CHOICES)
    topic = models.CharField(max_length=16, choices=TOPIC_CHOICES)
    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    message = models.CharField(max_length=2000)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        indexes = [models.Index(fields=["-created_at", "platform"], name="uf_created_platform_idx"),
                   models.Index(fields=["account", "-created_at"], name="uf_account_created_idx")]
        constraints = [models.CheckConstraint(condition=Q(rating__isnull=True) | Q(rating__gte=1, rating__lte=5), name="user_feedback_rating_1_5")]


class WebVisitorInterest(models.Model):
    visitor_hash = models.CharField(max_length=64, unique=True)
    outcome = models.CharField(max_length=12)
    interest = models.CharField(max_length=12, blank=True)
    goal = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(outcome__in=("submitted", "dismissed")), name="web_visitor_outcome"),
            models.CheckConstraint(condition=Q(interest__in=("", "yes", "no", "maybe")), name="web_visitor_interest")]

class Account(models.Model):
    # String IDs preserve existing Mongo IDs when importing only MotionMagic accounts.
    id = models.CharField(primary_key=True, max_length=128, default=uuid.uuid4, editable=False)
    google_sub = models.CharField(max_length=255, unique=True)
    email = models.EmailField(max_length=320)
    name = models.CharField(max_length=200)
    picture = models.URLField(max_length=2048, blank=True)
    is_active = models.BooleanField(default=True)
    token_version = models.PositiveIntegerField(default=0)
    # Soft deletion blocks access; owner-approved recovery must remain possible.
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    allow_late_restore = models.BooleanField(default=False)
    restored_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    class Meta:
        constraints = [models.CheckConstraint(condition=Q(deleted_at__isnull=True) | Q(is_active=False), name="account_deleted_inactive")]
    @property
    def is_authenticated(self):
        return self.is_active and self.deleted_at is None


class AccountLifecycleEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    kind = models.CharField(max_length=30, choices=[("deleted", "Deletion requested"), ("restored", "Restored"),
        ("late_restore_allowed", "Late recovery allowed"), ("late_restore_denied", "Late recovery revoked")])
    channel = models.CharField(max_length=10)
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    class Meta:
        indexes = [models.Index(fields=["account", "-created_at"], name="account_lifecycle_history")]

class Revocation(models.Model):
    jti_hash = models.CharField(primary_key=True, max_length=64)
    expires_at = models.DateTimeField(db_index=True)

class RefreshSession(models.Model):
    token_hash = models.CharField(primary_key=True, max_length=64)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    token_version = models.PositiveIntegerField()
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Wallet(models.Model):
    account = models.OneToOneField(Account, on_delete=models.PROTECT, primary_key=True)
    # Legacy database names. Values are integer customer credits, never INR paise.
    # A store refund after spending may create debt; it never erases the audit trail.
    balance_paise = models.BigIntegerField(default=0)
    held_paise = models.PositiveBigIntegerField(default=0)
    monthly_balance_paise = models.PositiveBigIntegerField(default=0)
    monthly_held_paise = models.PositiveBigIntegerField(default=0)
    monthly_period_key = models.CharField(max_length=160, blank=True)
    monthly_expires_at = models.DateTimeField(null=True)
    topup_balance_paise = models.BigIntegerField(default=0)
    topup_held_paise = models.PositiveBigIntegerField(default=0)
    credit_buckets_version = models.PositiveSmallIntegerField(default=0)
    @property
    def available_paise(self):
        return self.balance_paise - self.held_paise
    @property
    def monthly_available_paise(self):
        return self.monthly_balance_paise - self.monthly_held_paise
    @property
    def topup_available_paise(self):
        return self.topup_balance_paise - self.topup_held_paise
    @property
    def free_available_paise(self):
        return self.available_paise - self.monthly_available_paise - self.topup_available_paise

class Ledger(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    kind = models.CharField(max_length=20)
    balance_delta = models.BigIntegerField(default=0)
    held_delta = models.BigIntegerField(default=0)
    balance_after = models.BigIntegerField()
    held_after = models.PositiveBigIntegerField()
    reference = models.CharField(max_length=160, unique=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    class Meta:
        indexes = [models.Index(fields=["account", "-created_at", "-id"])]

class Rate(models.Model):
    slug = models.SlugField(primary_key=True)
    title = models.CharField(max_length=100)
    kind = models.CharField(max_length=12, choices=[("image", "Image"), ("video", "Video"), ("voice", "Voice")])
    enabled = models.BooleanField(default=False)
    provider_model = models.CharField(max_length=120)
    config = models.JSONField(default=dict)
    # Unit = one image, one video second, or 1,000 voice characters (rounded up).
    # Legacy database names. These are raw provider USD-cent allowances; customer
    # charges are calculated in credits by services.price().
    unit_cost_paise = models.PositiveIntegerField()
    overhead_paise = models.PositiveIntegerField(default=0)
    max_units = models.PositiveIntegerField(default=1)
    revision = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)


class ShowcaseTemplate(models.Model):
    """Owner-curated example media; customers supply their own input for generation."""
    MODE_CHOICES = [
        ("image_to_video", "Image to Video"),
        ("text_to_video", "Text to Video"),
        ("create_image", "Create Image"),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=90)
    category = models.CharField(max_length=40)
    prompt = models.CharField(max_length=CREATION_PROMPT_MAX_LENGTH)
    mode = models.CharField(max_length=20, choices=MODE_CHOICES)
    rate = models.ForeignKey(Rate, on_delete=models.PROTECT)
    aspect_ratio = models.CharField(max_length=10, default="9:16")
    duration = models.PositiveSmallIntegerField(default=5)
    poster_key = models.CharField(max_length=300, blank=True)
    video_key = models.CharField(max_length=300, blank=True)
    example_input_key = models.CharField(max_length=300, blank=True)
    featured = models.BooleanField(default=False)
    requires_reference = models.BooleanField(default=False, db_default=False)
    published = models.BooleanField(default=False)
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["published", "category", "position", "-created_at"], name="showcase_feed_idx")]

class ShowcaseBanner(models.Model):
    DESTINATIONS = [("create_image", "Create Image"), ("image_to_video", "Image to Video"), ("text_to_video", "Text to Video"), ("templates", "Templates")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=90)
    image_key = models.CharField(max_length=300, blank=True)
    destination = models.CharField(max_length=20, choices=DESTINATIONS, default="templates")
    position = models.PositiveSmallIntegerField(default=0)
    display_seconds = models.PositiveSmallIntegerField(default=4)
    published = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("position", "id")


class Asset(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    key = models.CharField(max_length=300, unique=True)
    mime = models.CharField(max_length=64)
    size = models.PositiveBigIntegerField()
    ready = models.BooleanField(default=False)
    deleted = models.BooleanField(default=False)
    thumbnail_key = models.CharField(max_length=340, blank=True, default="", db_default="")
    thumbnail_size = models.PositiveIntegerField(default=0, db_default=0)
    thumbnail_state = models.CharField(max_length=12, default="none", db_default="none", choices=[(value, value) for value in ("none", "pending", "processing", "ready", "failed")])
    thumbnail_lease_until = models.DateTimeField(null=True)
    thumbnail_attempts = models.PositiveSmallIntegerField(default=0, db_default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes = [models.Index(fields=["account", "-created_at"]),
                   models.Index(fields=["thumbnail_state", "created_at", "id"], name="asset_thumbnail_queue_idx",
                                condition=Q(thumbnail_state__in=("pending", "processing")))]

class Quote(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    rate = models.ForeignKey(Rate, on_delete=models.PROTECT)
    payload = models.JSONField()
    payload_hash = models.CharField(max_length=64)
    provider_cost_paise = models.PositiveIntegerField()
    overhead_paise = models.PositiveIntegerField()
    markup_bps = models.PositiveIntegerField()
    fee_bps = models.PositiveIntegerField()
    charge_paise = models.PositiveIntegerField()
    expires_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

class Budget(models.Model):
    day = models.DateField()
    shard = models.PositiveSmallIntegerField()
    reserved_paise = models.PositiveBigIntegerField(default=0)
    spent_paise = models.PositiveBigIntegerField(default=0)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["day", "shard"], name="budget_day_shard"), models.CheckConstraint(condition=Q(shard__lt=64), name="budget_valid_shard")]

class Job(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    quote = models.OneToOneField(Quote, on_delete=models.PROTECT)
    idempotency_key = models.CharField(max_length=128)
    state = models.CharField(max_length=16, default="queued")
    provider_id = models.CharField(max_length=200, blank=True)
    provider_context = models.JSONField(default=dict)
    output = models.ForeignKey(Asset, on_delete=models.PROTECT, null=True)
    budget = models.ForeignKey(Budget, on_delete=models.PROTECT)
    actual_cost_paise = models.PositiveIntegerField(null=True)
    charged_paise = models.PositiveIntegerField(null=True)
    monthly_reserved_paise = models.PositiveIntegerField(default=0)
    topup_reserved_paise = models.PositiveIntegerField(default=0)
    monthly_period_key = models.CharField(max_length=160, blank=True)
    error_code = models.CharField(max_length=40, blank=True)
    next_attempt_at = models.DateTimeField(db_index=True)
    lease_until = models.DateTimeField(null=True)
    lease_id = models.UUIDField(null=True)
    attempts = models.PositiveIntegerField(default=0)
    settled_at = models.DateTimeField(null=True, db_index=True)
    cost_checked_at = models.DateTimeField(null=True, db_index=True)
    cost_record = models.ForeignKey("ProviderCost", on_delete=models.PROTECT, null=True, related_name="current_for_jobs")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["account", "idempotency_key"], name="job_account_idempotency"), models.CheckConstraint(condition=Q(state__in=("queued", "submitting", "running", "uncertain", "succeeded", "failed", "cancelled")), name="job_valid_state")]
        indexes = [models.Index(fields=["state", "next_attempt_at"]),
                   models.Index(fields=["account", "-created_at", "-id"]),
                   models.Index(fields=["account", "-created_at", "-id"], name="job_active_account_idx",
                                condition=Q(state__in=("queued", "submitting", "running", "uncertain"))),
                   models.Index(fields=["next_attempt_at", "lease_until"], name="job_claim_pending_idx",
                                condition=Q(state__in=("queued", "submitting", "running", "uncertain")))]

class ContentReport(models.Model):
    REASONS = [
        ("sexual", "Sexual or exploitative content"),
        ("violence", "Violence or dangerous content"),
        ("hate", "Hate or harassment"),
        ("deceptive", "Deceptive or impersonating content"),
        ("other", "Other offensive content"),
    ]
    reporter = models.ForeignKey(Account, null=True, on_delete=models.SET_NULL, related_name="+")
    asset = models.ForeignKey(Asset, null=True, on_delete=models.SET_NULL, related_name="+")
    target_id = models.UUIDField()
    job = models.ForeignKey(Job, null=True, on_delete=models.SET_NULL, related_name="+")
    reason = models.CharField(max_length=16, choices=REASONS)
    details = models.CharField(max_length=1000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["reporter", "target_id"], name="one_content_report_per_reporter")]
        indexes = [models.Index(fields=["reviewed_at", "-created_at"], name="content_report_review_idx")]


class ShareIdentity(models.Model):
    account = models.OneToOneField(Account, on_delete=models.CASCADE, primary_key=True)
    code = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)


class CreationShare(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sender = models.ForeignKey(Account, on_delete=models.CASCADE, related_name="+")
    recipient = models.ForeignKey(Account, null=True, on_delete=models.CASCADE, related_name="+")
    source = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="+")
    received_asset = models.OneToOneField(Asset, null=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    dismissed_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [models.Index(fields=["recipient", "-created_at", "-id"], name="creation_share_inbox_idx")]


class DailyInspirationSchedule(models.Model):
    DESTINATIONS = [
        ("home", "Home"), ("templates", "Templates"), ("template", "Selected template"),
        ("create_image", "Create Image"), ("image_to_video", "Image to Video"),
        ("text_to_video", "Text to Video"), ("continue_story", "Continue Story"), ("long_story", "Long Story"),
        ("projects", "My Projects"), ("photo_tools", "Photo Tools"),
        ("tool_upscale", "Photo Tools / Upscale"), ("tool_portrait", "Photo Tools / Restore Portrait"),
        ("tool_background", "Photo Tools / Remove Background"), ("tool_filter", "Photo Tools / AI Filters"),
        ("tool_object_remove", "Photo Tools / Remove Object"),
        ("tool_background_change", "Photo Tools / Change Background"),
    ]
    IMAGE_SOURCES = [("none", "Text only"), ("template", "Use selected template preview"), ("upload", "Upload an image")]
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    enabled = models.BooleanField(default=False)
    offer_enabled = models.BooleanField(default=False)
    rotate_presets = models.BooleanField(default=False)
    next_preset_number = models.PositiveSmallIntegerField(default=1, editable=False)
    send_time = models.TimeField(default="19:00")
    title = models.CharField(max_length=80, default="Try something new with MotionMagic AI")
    message = models.CharField(max_length=180, default="Pick a photo or a prompt and turn it into your next creation.")
    destination = models.CharField(max_length=30, choices=DESTINATIONS, default="home")
    template = models.ForeignKey(ShowcaseTemplate, on_delete=models.SET_NULL, null=True, blank=True)
    image_source = models.CharField(max_length=8, choices=IMAGE_SOURCES, default="none")
    artwork_id = models.UUIDField(null=True, editable=False)
    artwork = models.BinaryField(null=True, editable=False)
    last_attempt_on = models.DateField(null=True, editable=False)
    last_status = models.CharField(max_length=12, blank=True, editable=False)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(pk=1), name="one_daily_inspiration_schedule")]


class DailyInspirationInstallation(models.Model):
    id = models.UUIDField(primary_key=True, editable=False)
    account = models.ForeignKey(Account, on_delete=models.CASCADE)
    enabled = models.BooleanField(default=False)
    revision = models.PositiveBigIntegerField()
    last_reported_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["last_reported_at"], condition=Q(enabled=True), name="daily_inspiration_active_idx"),
        ]


class StoryWorkSlot(models.Model):
    """Database-wide limits, independent of worker count and customer account."""
    name = models.CharField(primary_key=True, max_length=80)
    job = models.ForeignKey(Job, null=True, on_delete=models.PROTECT)
    token = models.UUIDField(null=True)
    request_id = models.CharField(max_length=200, blank=True)
    acquired_at = models.DateTimeField(null=True)
    expires_at = models.DateTimeField(null=True)
    next_check_at = models.DateTimeField(default=timezone.now)


class Product(models.Model):
    sku = models.CharField(primary_key=True, max_length=150)
    title = models.CharField(max_length=100)
    # Legacy database name. This is the integer customer-credit grant.
    credit_paise = models.PositiveIntegerField()
    enabled = models.BooleanField(default=False)
    # Credit packs only. Subscriptions must not appear until their lifecycle is implemented.

class Purchase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    token_hash = models.CharField(max_length=64, unique=True)
    token_encrypted = models.TextField()
    order_id = models.CharField(max_length=200, unique=True)
    credit_paise = models.PositiveIntegerField()
    state = models.CharField(max_length=16, default="granted")
    consumed = models.BooleanField(default=False)
    checked_at = models.DateTimeField(null=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes = [models.Index(fields=["account", "-created_at", "-id"])]
        constraints = [models.CheckConstraint(condition=Q(state__in=("granted", "refunded")), name="purchase_valid_state")]


class Subscription(models.Model):
    """A server-verified Google Play subscription; never trust the device alone."""
    PLAN_CHOICES = [("creator", "Creator"), ("legend", "Legend"), ("starter", "Lite"),
                    ("pro", "Plus"), ("studio", "Premium"), ("max", "Ultimate")]
    studio_monthly = models.BooleanField(default=False)
    pending_product_id = models.CharField(max_length=150, null=True, blank=True)
    replaced = models.BooleanField(default=False)
    STATE_CHOICES = [("active", "Active"), ("grace", "Grace period"), ("cancelled", "Cancelled"),
                     ("on_hold", "On hold"), ("expired", "Expired"), ("revoked", "Revoked")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    product_id = models.CharField(max_length=150)
    # The product ID is not globally unique. The encrypted purchase token is.
    token_hash = models.CharField(max_length=64, unique=True)
    token_encrypted = models.TextField()
    plan = models.CharField(max_length=16, choices=PLAN_CHOICES)
    state = models.CharField(max_length=16, choices=STATE_CHOICES, default="active")
    auto_renewing = models.BooleanField(default=False)
    expires_at = models.DateTimeField(null=True, db_index=True)
    latest_order_id = models.CharField(max_length=200, blank=True)
    last_grant_key = models.CharField(max_length=260, blank=True, null=True, unique=True, default=None)
    checked_at = models.DateTimeField(null=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        indexes = [models.Index(fields=["account", "state", "expires_at"])]


class ProviderCost(models.Model):
    """Append-only revisions; never change customer charges when bills are reconciled."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.ForeignKey(Job, on_delete=models.PROTECT, related_name="cost_history")
    amount_paise = models.PositiveBigIntegerField()
    original_usd = models.DecimalField(max_digits=20, decimal_places=9, null=True)
    usd_inr = models.DecimalField(max_digits=14, decimal_places=6, null=True)
    source = models.CharField(max_length=16, choices=[("fal_billing", "fal billed USD"), ("invoice", "INR invoice")])
    evidence = models.CharField(max_length=250)
    fingerprint = models.CharField(max_length=64)
    recorded_by = models.ForeignKey("auth.User", on_delete=models.PROTECT, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes = [models.Index(fields=["job", "-created_at"])]


class CashEntry(models.Model):
    """Actual cash movements supplied from payment/bank statements, not wallet credits."""
    KINDS = [("receipt", "Customer payment (gross)"), ("refund", "Customer refund"), ("store_fee", "Store/payment fee"), ("expense", "Hosting, tax or other expense"), ("provider_topup", "Provider credit top-up")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    occurred_at = models.DateTimeField(db_index=True)
    kind = models.CharField(max_length=20, choices=KINDS)
    amount_paise = models.BigIntegerField()
    account = models.ForeignKey(Account, on_delete=models.PROTECT, null=True)
    purchase = models.ForeignKey(Purchase, on_delete=models.PROTECT, null=True)
    reference = models.CharField(max_length=160, unique=True)
    note = models.CharField(max_length=500)
    reversal_of = models.OneToOneField("self", on_delete=models.PROTECT, null=True, related_name="reversal")
    recorded_by = models.ForeignKey("auth.User", on_delete=models.PROTECT, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        indexes = [models.Index(fields=["account", "occurred_at"])]


class OwnerAudit(models.Model):
    owner = models.ForeignKey("auth.User", on_delete=models.PROTECT)
    action = models.CharField(max_length=40)
    reference = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class OwnerCreditGrant(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    credits = models.PositiveIntegerField()
    note = models.CharField(max_length=500)
    ledger = models.OneToOneField(Ledger, on_delete=models.PROTECT)
    recorded_by = models.ForeignKey("auth.User", on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(credits__gte=1, credits__lte=1_000_000), name="owner_credit_grant_amount_valid")]
        indexes = [models.Index(fields=["account", "-created_at", "-id"], name="owner_credit_grant_user_idx")]


class WebSession(models.Model):
    token_hash = models.CharField(primary_key=True, max_length=64)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    token_version = models.PositiveIntegerField()
    expires_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)


class WebCreditPack(models.Model):
    slug = models.SlugField(primary_key=True)
    title = models.CharField(max_length=80)
    credits = models.PositiveIntegerField()
    amount_paise = models.PositiveIntegerField(default=0)
    enabled = models.BooleanField(default=False)


class WebPayment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(Account, on_delete=models.PROTECT)
    pack = models.ForeignKey(WebCreditPack, on_delete=models.PROTECT)
    request_key = models.CharField(max_length=80)
    # Preserve the provider for old purchase history. Android billing is separate.
    provider = models.CharField(max_length=12, default="legacy", choices=[("legacy", "Legacy gateway"), ("razorpay", "Razorpay")])
    razorpay_order_id = models.CharField(max_length=64, null=True, blank=True)
    mode = models.CharField(max_length=4, choices=[("test", "Test"), ("live", "Live")])
    # Snapshot prices and credits; editing a pack never edits an existing order.
    amount_paise = models.PositiveIntegerField()
    credits = models.PositiveIntegerField()
    refunded_paise = models.PositiveIntegerField(default=0)
    revoked_credits = models.PositiveIntegerField(default=0)
    state = models.CharField(max_length=12, default="pending")
    payment_id = models.CharField(max_length=200, null=True)
    firstname = models.CharField(max_length=60)
    email = models.EmailField(max_length=320)
    phone = models.CharField(max_length=16)
    check_after = models.DateTimeField(default=timezone.now, db_index=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["account", "request_key"], name="web_payment_request_unique"),
                       models.UniqueConstraint(fields=["mode", "payment_id"], name="web_payment_identity_unique"),
                         models.UniqueConstraint(fields=["razorpay_order_id"], condition=Q(razorpay_order_id__isnull=False), name="web_razorpay_order_unique"),
                       models.CheckConstraint(condition=Q(state__in=("pending", "failed", "paid", "refunded")), name="web_payment_valid_state")]
        indexes = [models.Index(fields=["account", "-created_at", "-id"], name="web_payment_user_idx")]
