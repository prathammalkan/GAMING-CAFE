from django.contrib import admin

from .models import GalleryImage, Game, Genre, Platform, Review, Wishlist, GamingStation, GameBooking, FoodItem, FoodOrder, FoodOrderItem


class GalleryImageInline(admin.TabularInline):
    model = GalleryImage
    extra = 1


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "accent_color")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


@admin.register(Platform)
class PlatformAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


@admin.register(Game)
class GameAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "studio",
        "release_year",
        "critic_score",
        "is_featured",
        "is_trending",
    )
    list_filter = ("is_featured", "is_trending", "is_new_release", "genres", "platforms")
    search_fields = ("title", "studio", "tagline")
    prepopulated_fields = {"slug": ("title",)}
    filter_horizontal = ("genres", "platforms")
    inlines = [GalleryImageInline]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("game", "user", "score", "created_at")
    list_filter = ("score", "created_at")
    search_fields = ("game__title", "user__username", "title")


@admin.register(Wishlist)
class WishlistAdmin(admin.ModelAdmin):
    list_display = ("user", "game", "created_at")
    list_filter = ("created_at",)
    search_fields = ("user__username", "game__title")


@admin.register(GamingStation)
class GamingStationAdmin(admin.ModelAdmin):
    list_display = ("name", "station_type", "price_per_hour", "is_available")
    list_filter = ("station_type", "is_available")
    search_fields = ("name",)


class FoodOrderItemInline(admin.TabularInline):
    model = FoodOrderItem
    extra = 0
    readonly_fields = ("price",)


@admin.register(GameBooking)
class GameBookingAdmin(admin.ModelAdmin):
    list_display = ("user", "station", "game", "booking_date", "start_time", "duration_hours", "total_price", "status")
    list_filter = ("status", "booking_date", "station__station_type")
    search_fields = ("user__username", "station__name", "game__title")
    date_hierarchy = "booking_date"


@admin.register(FoodItem)
class FoodItemAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "price", "is_available")
    list_filter = ("category", "is_available")
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(FoodOrder)
class FoodOrderAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "table_or_station", "total_price", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("user__username", "table_or_station")
    inlines = [FoodOrderItemInline]
    date_hierarchy = "created_at"
