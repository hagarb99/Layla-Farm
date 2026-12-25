from django.db import models

from .validators import (
    contains_placeholder_marker,
    parse_video_embed_url,
    validate_cms_url,
    validate_uploaded_image,
    validate_video_embed_url,
)


class SiteSettings(models.Model):
    """Singleton global site settings editable from Website Content dashboard."""

    site_name_en = models.CharField(max_length=120, default="Layla Farm")
    site_name_ar = models.CharField(max_length=120, default="مزرعة ليلى")
    tagline_en = models.CharField(max_length=180, default="Organic • Sustainable • Local")
    tagline_ar = models.CharField(max_length=180, default="عضوية • مستدامة • محلية")
    mission_quote_en = models.CharField(
        max_length=240,
        default="Growing Nature. Empowering Women. Nurturing Communities.",
    )
    mission_quote_ar = models.CharField(
        max_length=240,
        default="نزرع الطبيعة. نُمكّن المرأة. نرعى المجتمعات.",
    )
    location_en = models.CharField(max_length=180, default="Nuweiba, South Sinai, Egypt")
    location_ar = models.CharField(max_length=180, default="نويبع، جنوب سيناء، مصر")
    whatsapp_number = models.CharField(max_length=30, default="201061015541")
    whatsapp_display = models.CharField(max_length=40, default="+20 106 101 5541")
    contact_email = models.CharField(max_length=160, blank=True, default="[Placeholder]")
    facebook_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    google_maps_url = models.URLField(blank=True)
    footer_about_en = models.TextField(blank=True)
    footer_about_ar = models.TextField(blank=True)
    is_placeholder = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Site Settings"
        verbose_name_plural = "Site Settings"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def detected_placeholder_fields(self):
        """Return list of field labels that contain placeholder markers or await client data."""
        flagged = []
        checks = (
            ("contact_email", self.contact_email),
            ("footer_about_en", self.footer_about_en),
            ("footer_about_ar", self.footer_about_ar),
        )
        for name, val in checks:
            if contains_placeholder_marker(val):
                flagged.append(name)
        if not self.facebook_url:
            flagged.append("facebook_url")
        if not self.instagram_url:
            flagged.append("instagram_url")
        if not self.google_maps_url:
            flagged.append("google_maps_url")
        return flagged

    @property
    def has_pending_placeholders(self):
        return self.is_placeholder or bool(self.detected_placeholder_fields())

    def __str__(self):
        return self.site_name_en


class CmsPage(models.Model):
    """Structured CMS page (no raw HTML or page builder)."""

    slug = models.SlugField(max_length=80, unique=True)
    title_en = models.CharField(max_length=180)
    title_ar = models.CharField(max_length=180)
    eyebrow_en = models.CharField(max_length=140, blank=True)
    eyebrow_ar = models.CharField(max_length=140, blank=True)
    subtitle_en = models.TextField(blank=True)
    subtitle_ar = models.TextField(blank=True)
    meta_description_en = models.CharField(max_length=320, blank=True)
    meta_description_ar = models.CharField(max_length=320, blank=True)
    hero_image = models.ImageField(
        upload_to="cms/pages/",
        blank=True,
        null=True,
        validators=[validate_uploaded_image],
    )
    hero_image_alt_en = models.CharField(max_length=200, blank=True)
    hero_image_alt_ar = models.CharField(max_length=200, blank=True)
    hero_video_url = models.URLField(
        blank=True,
        validators=[validate_video_embed_url],
    )
    is_published = models.BooleanField(default=False)
    show_in_nav = models.BooleanField(default=False)
    show_in_footer = models.BooleanField(default=False)
    display_order = models.PositiveIntegerField(default=0)
    has_placeholder = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "slug"]

    @property
    def hero_video_embed_url(self):
        try:
            return parse_video_embed_url(self.hero_video_url)
        except Exception:
            return ""

    def detected_placeholder_fields(self):
        flagged = []
        for field_name in (
            "title_en",
            "title_ar",
            "eyebrow_en",
            "eyebrow_ar",
            "subtitle_en",
            "subtitle_ar",
            "meta_description_en",
            "meta_description_ar",
            "hero_image_alt_en",
            "hero_image_alt_ar",
        ):
            if contains_placeholder_marker(getattr(self, field_name, "")):
                flagged.append(field_name)
        return flagged

    @property
    def has_pending_placeholders(self):
        return self.has_placeholder or bool(self.detected_placeholder_fields())

    def __str__(self):
        return f"{self.title_en} ({self.slug})"


class PageSection(models.Model):
    """Reusable structured section inside a CMS page."""

    class LayoutType(models.TextChoices):
        SPLIT_STORY = "split_story", "Split Story & Media"
        VISION_BAND = "vision_band", "Full-Width Deep Green Vision Band"
        MISSION_SPLIT = "mission_split", "Light Mission Split with Photo"
        VALUES_ROWS = "values_rows", "Two-Column Values Planting Rows"
        PILLAR_CARDS = "pillar_cards", "Pillar / Value Cards"
        ACTIVITY_CARDS = "activity_cards", "Activity Cards with Bullet List"
        RICH_TEXT = "rich_text", "Single-Column Text & Media"
        CTA_BAND = "cta_band", "Call-to-Action Band"

    page = models.ForeignKey(
        CmsPage,
        on_delete=models.CASCADE,
        related_name="sections",
    )
    section_key = models.SlugField(max_length=80)
    layout_type = models.CharField(
        max_length=32,
        choices=LayoutType.choices,
        default=LayoutType.SPLIT_STORY,
    )
    eyebrow_en = models.CharField(max_length=140, blank=True)
    eyebrow_ar = models.CharField(max_length=140, blank=True)
    heading_en = models.CharField(max_length=200, blank=True)
    heading_ar = models.CharField(max_length=200, blank=True)
    body_en = models.TextField(blank=True)
    body_ar = models.TextField(blank=True)
    image = models.ImageField(
        upload_to="cms/sections/",
        blank=True,
        null=True,
        validators=[validate_uploaded_image],
    )
    image_alt_en = models.CharField(max_length=200, blank=True)
    image_alt_ar = models.CharField(max_length=200, blank=True)
    secondary_image = models.ImageField(
        upload_to="cms/sections/",
        blank=True,
        null=True,
        validators=[validate_uploaded_image],
    )
    secondary_image_alt_en = models.CharField(max_length=200, blank=True)
    secondary_image_alt_ar = models.CharField(max_length=200, blank=True)
    video_url = models.URLField(
        blank=True,
        validators=[validate_video_embed_url],
    )
    cta_label_en = models.CharField(max_length=100, blank=True)
    cta_label_ar = models.CharField(max_length=100, blank=True)
    cta_url = models.CharField(
        max_length=240,
        blank=True,
        validators=[validate_cms_url],
    )
    display_order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=True)
    has_placeholder = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["page", "section_key"], name="uniq_page_section_key"),
        ]

    @property
    def video_embed_url(self):
        try:
            return parse_video_embed_url(self.video_url)
        except Exception:
            return ""

    def detected_placeholder_fields(self):
        flagged = []
        for field_name in (
            "eyebrow_en",
            "eyebrow_ar",
            "heading_en",
            "heading_ar",
            "body_en",
            "body_ar",
            "image_alt_en",
            "image_alt_ar",
            "secondary_image_alt_en",
            "secondary_image_alt_ar",
            "cta_label_en",
            "cta_label_ar",
        ):
            if contains_placeholder_marker(getattr(self, field_name, "")):
                flagged.append(field_name)
        return flagged

    @property
    def has_pending_placeholders(self):
        return self.has_placeholder or bool(self.detected_placeholder_fields())

    def __str__(self):
        return f"{self.page.slug} :: {self.heading_en or self.section_key}"


class SectionItem(models.Model):
    """Reusable item card inside a PageSection (values, crops, R&D points, etc.)."""

    ICON_CHOICES = [
        ("bi-flower1", "Flower / Botanical"),
        ("bi-flower3", "Leaf & Blossom"),
        ("bi-tree", "Tree & Palms"),
        ("bi-droplet-half", "Water & Sustainability"),
        ("bi-lightbulb", "Innovation"),
        ("bi-journal-richtext", "Research & Documentation"),
        ("bi-people-fill", "Community"),
        ("bi-globe-europe-africa", "Biodiversity & Nature"),
        ("bi-book", "Education & Learning"),
        ("bi-patch-check", "Quality & Authenticity"),
        ("bi-stars", "Superfoods & Specialty"),
        ("bi-hexagon", "Honeycomb / Beekeeping"),
    ]

    section = models.ForeignKey(
        PageSection,
        on_delete=models.CASCADE,
        related_name="items",
    )
    title_en = models.CharField(max_length=200)
    title_ar = models.CharField(max_length=200)
    subtitle_en = models.CharField(max_length=200, blank=True)
    subtitle_ar = models.CharField(max_length=200, blank=True)
    body_en = models.TextField(blank=True)
    body_ar = models.TextField(blank=True)
    badge_en = models.CharField(max_length=80, blank=True)
    badge_ar = models.CharField(max_length=80, blank=True)
    icon_class = models.CharField(
        max_length=60,
        choices=ICON_CHOICES,
        default="bi-flower1",
        blank=True,
    )
    image = models.ImageField(
        upload_to="cms/items/",
        blank=True,
        null=True,
        validators=[validate_uploaded_image],
    )
    image_alt_en = models.CharField(max_length=200, blank=True)
    image_alt_ar = models.CharField(max_length=200, blank=True)
    video_url = models.URLField(
        blank=True,
        validators=[validate_video_embed_url],
    )
    link_url = models.CharField(
        max_length=240,
        blank=True,
        validators=[validate_cms_url],
    )
    display_order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=True)
    has_placeholder = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "id"]

    @property
    def video_embed_url(self):
        try:
            return parse_video_embed_url(self.video_url)
        except Exception:
            return ""

    def body_lines_en(self):
        return [line.lstrip("-• ").strip() for line in (self.body_en or "").splitlines() if line.strip()]

    def body_lines_ar(self):
        return [line.lstrip("-• ").strip() for line in (self.body_ar or "").splitlines() if line.strip()]

    def detected_placeholder_fields(self):
        flagged = []
        for field_name in (
            "title_en",
            "title_ar",
            "subtitle_en",
            "subtitle_ar",
            "body_en",
            "body_ar",
            "badge_en",
            "badge_ar",
            "image_alt_en",
            "image_alt_ar",
        ):
            if contains_placeholder_marker(getattr(self, field_name, "")):
                flagged.append(field_name)
        return flagged

    @property
    def has_pending_placeholders(self):
        return self.has_placeholder or bool(self.detected_placeholder_fields())

    def __str__(self):
        return self.title_en
