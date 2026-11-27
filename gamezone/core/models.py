from decimal import Decimal
from urllib.parse import parse_qs, urlparse

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.urls import reverse


hex_color_validator = RegexValidator(
    regex=r"^#[0-9A-Fa-f]{6}$",
    message="Enter a valid 6-digit hex color code (e.g. #FF5A36).",
)


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Genre(TimeStampedModel):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(unique=True)
    accent_color = models.CharField(
        max_length=7,
        default="#FF5A36",
        validators=[hex_color_validator],
    )
    icon = models.CharField(max_length=40, default="spark")
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Platform(TimeStampedModel):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(unique=True)
    icon = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Game(TimeStampedModel):
    title = models.CharField(max_length=140)
    slug = models.SlugField(unique=True)
    tagline = models.CharField(max_length=180)
    short_description = models.TextField()
    description = models.TextField()
    studio = models.CharField(max_length=120)
    release_year = models.PositiveIntegerField()
    playtime = models.CharField(max_length=60, default="20+ hrs")
    age_rating = models.CharField(max_length=20, default="16+")
    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    discount_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    critic_score = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(100)]
    )
    player_rating = models.DecimalField(
        max_digits=3,
        decimal_places=1,
        validators=[MinValueValidator(Decimal("0.0")), MaxValueValidator(Decimal("5.0"))],
    )
    is_featured = models.BooleanField(default=False)
    is_trending = models.BooleanField(default=False)
    is_new_release = models.BooleanField(default=False)
    is_editors_pick = models.BooleanField(default=False)
    hero_badge = models.CharField(max_length=60, default="Featured Drop")
    cover_url = models.URLField()
    banner_url = models.URLField()
    trailer_url = models.URLField(blank=True)
    genres = models.ManyToManyField(Genre, related_name="games")
    platforms = models.ManyToManyField(Platform, related_name="games")

    class Meta:
        ordering = ["-is_featured", "-critic_score", "title"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("game-detail", kwargs={"slug": self.slug})

    @property
    def active_price(self):
        return self.discount_price if self.discount_price is not None else self.price

    @property
    def embed_trailer_url(self):
        """Return a safe embed URL for supported trailer hosts, or empty string."""
        raw = (self.trailer_url or "").strip()
        if not raw:
            return ""
        parsed = urlparse(raw)
        if parsed.scheme != "https":
            return ""
        host = parsed.netloc.lower()
        if host in {"www.youtube.com", "youtube.com", "m.youtube.com"}:
            if parsed.path.startswith("/embed/"):
                video_id = parsed.path.split("/embed/")[-1].split("/")[0]
            else:
                video_id = parse_qs(parsed.query).get("v", [""])[0]
            return f"https://www.youtube-nocookie.com/embed/{video_id}" if video_id else ""
        if host == "www.youtube-nocookie.com" and parsed.path.startswith("/embed/"):
            return raw
        if host == "youtu.be":
            video_id = parsed.path.strip("/").split("/")[0]
            return f"https://www.youtube-nocookie.com/embed/{video_id}" if video_id else ""
        if host in {"vimeo.com", "www.vimeo.com"}:
            video_id = parsed.path.strip("/").split("/")[0]
            return f"https://player.vimeo.com/video/{video_id}" if video_id.isdigit() else ""
        if host == "player.vimeo.com" and parsed.path.startswith("/video/"):
            return raw
        return ""


class GalleryImage(TimeStampedModel):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="gallery")
    image_url = models.URLField()
    caption = models.CharField(max_length=120, blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.game.title} gallery"


class Review(TimeStampedModel):
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="reviews")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=120)
    body = models.TextField()
    score = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )

    class Meta:
        ordering = ["-created_at"]
        unique_together = ("game", "user")

    def __str__(self):
        return f"{self.game.title} review by {self.user}"


class Wishlist(TimeStampedModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wishlist_items",
    )
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="wishlisted_by")

    class Meta:
        ordering = ["-created_at"]
        unique_together = ("user", "game")

    def __str__(self):
        return f"{self.user} -> {self.game}"


class GamingStation(TimeStampedModel):
    STATION_TYPES = [
        ("PC", "PC Gaming Station"),
        ("PS5", "PlayStation 5 Console"),
        ("PS4", "PlayStation 4 Console"),
        ("CAR_SIM", "Formula Car Simulator"),
        ("BIKE_SIM", "Superbike Simulator"),
    ]
    name = models.CharField(max_length=100, unique=True)
    station_type = models.CharField(max_length=20, choices=STATION_TYPES)
    price_per_hour = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("100.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    is_available = models.BooleanField(default=True)

    class Meta:
        ordering = ["station_type", "name"]

    def __str__(self):
        return f"{self.name} ({self.get_station_type_display()}) - Rs. {self.price_per_hour}/hr"


class GameBooking(TimeStampedModel):
    STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("CONFIRMED", "Confirmed"),
        ("COMPLETED", "Completed"),
        ("CANCELLED", "Cancelled"),
    ]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings")
    game = models.ForeignKey(Game, on_delete=models.SET_NULL, null=True, blank=True, related_name="bookings")
    station = models.ForeignKey(GamingStation, on_delete=models.CASCADE, related_name="bookings")
    booking_date = models.DateField()
    start_time = models.TimeField()
    duration_hours = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(12)],
    )
    total_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="CONFIRMED")

    class Meta:
        ordering = ["-booking_date", "-start_time"]

    def __str__(self):
        return f"{self.user.username} - {self.station.name} on {self.booking_date} at {self.start_time}"

    @property
    def can_cancel(self):
        return self.status in {"PENDING", "CONFIRMED"}


class FoodItem(TimeStampedModel):
    CATEGORY_CHOICES = [
        ("SNACKS", "Snacks"),
        ("DRINKS", "Drinks"),
        ("MAINS", "Mains"),
        ("DESSERTS", "Desserts"),
    ]
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(unique=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    description = models.TextField(blank=True)
    image_url = models.URLField(
        default="https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=600&q=80"
    )
    is_available = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.name} - Rs. {self.price}"


class FoodOrder(TimeStampedModel):
    STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("PREPARING", "Preparing"),
        ("COMPLETED", "Completed"),
        ("CANCELLED", "Cancelled"),
    ]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="food_orders")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="PENDING")
    table_or_station = models.CharField(max_length=100, help_text="e.g. Table 5 or PC Cabin Seat 1")
    total_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order #{self.id} by {self.user.username} - Status: {self.status}"

    @property
    def can_cancel(self):
        return self.status == "PENDING"


class FoodOrderItem(TimeStampedModel):
    order = models.ForeignKey(FoodOrder, on_delete=models.CASCADE, related_name="items")
    food_item = models.ForeignKey(FoodItem, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(50)],
    )
    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    def __str__(self):
        return f"{self.quantity}x {self.food_item.name} for Order #{self.order.id}"
