from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Genre(TimeStampedModel):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(unique=True)
    accent_color = models.CharField(max_length=7, default="#FF5A36")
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
    price = models.DecimalField(max_digits=8, decimal_places=2)
    discount_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
    )
    critic_score = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(100)]
    )
    player_rating = models.DecimalField(max_digits=3, decimal_places=1)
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
        return self.discount_price or self.price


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
    price_per_hour = models.DecimalField(max_digits=8, decimal_places=2, default=100.00)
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
    duration_hours = models.PositiveIntegerField(default=1)
    total_price = models.DecimalField(max_digits=8, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="CONFIRMED")

    class Meta:
        ordering = ["-booking_date", "-start_time"]

    def __str__(self):
        return f"{self.user.username} - {self.station.name} on {self.booking_date} at {self.start_time}"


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
    price = models.DecimalField(max_digits=8, decimal_places=2)
    description = models.TextField(blank=True)
    image_url = models.URLField(default="https://images.unsplash.com/photo-1568901346375-23c9450c58cd?auto=format&fit=crop&w=600&q=80")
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
    total_price = models.DecimalField(max_digits=8, decimal_places=2, default=0.00)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order #{self.id} by {self.user.username} - Status: {self.status}"


class FoodOrderItem(TimeStampedModel):
    order = models.ForeignKey(FoodOrder, on_delete=models.CASCADE, related_name="items")
    food_item = models.ForeignKey(FoodItem, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)
    price = models.DecimalField(max_digits=8, decimal_places=2)

    def __str__(self):
        return f"{self.quantity}x {self.food_item.name} for Order #{self.order.id}"
