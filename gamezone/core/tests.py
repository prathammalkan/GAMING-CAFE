import datetime
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import OperationalError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    FoodItem,
    FoodOrder,
    Game,
    GameBooking,
    GamingStation,
    Genre,
    Platform,
    Review,
    Wishlist,
)

User = get_user_model()


class CoreViewsAndSecurityTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="player1", password="StrongPass!123")
        cls.other_user = User.objects.create_user(username="player2", password="StrongPass!456")

        cls.genre_action = Genre.objects.create(name="Action", slug="action", accent_color="#FF5A36")
        cls.genre_rpg = Genre.objects.create(name="RPG", slug="rpg", accent_color="#47D7AC")
        cls.platform_pc = Platform.objects.create(name="PC", slug="pc")

        cls.game = Game.objects.create(
            title="Neon Rift",
            slug="neon-rift",
            tagline="A pulse-racing cyber arena.",
            short_description="Fast tactical combat in a luminous city.",
            description="Detailed description for testing page rendering.",
            studio="Pulse Forge",
            release_year=2026,
            playtime="18 hrs",
            age_rating="16+",
            price=Decimal("100.00"),
            discount_price=Decimal("49.99"),
            critic_score=92,
            player_rating=Decimal("4.8"),
            is_featured=True,
            is_trending=True,
            trailer_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            cover_url="https://images.unsplash.com/photo-1511512578047-dfb367046420?auto=format&fit=crop&w=900&q=80",
            banner_url="https://images.unsplash.com/photo-1542751371-adc38448a05e?auto=format&fit=crop&w=1400&q=80",
        )
        cls.game.genres.add(cls.genre_action, cls.genre_rpg)
        cls.game.platforms.add(cls.platform_pc)

        cls.station = GamingStation.objects.create(
            name="VIP PC Seat 1",
            station_type="PC",
            price_per_hour=Decimal("120.00"),
            is_available=True,
        )
        cls.disabled_station = GamingStation.objects.create(
            name="Maintenance Rig",
            station_type="PC",
            price_per_hour=Decimal("120.00"),
            is_available=False,
        )
        cls.burger = FoodItem.objects.create(
            name="Loaded Cheese Burger",
            slug="loaded-cheese-burger",
            category="MAINS",
            price=Decimal("149.00"),
            description="Double cheddar burger.",
            is_available=True,
        )
        cls.unavailable_food = FoodItem.objects.create(
            name="Sold Out Shake",
            slug="sold-out-shake",
            category="DRINKS",
            price=Decimal("99.00"),
            is_available=False,
        )

    def test_home_page_and_security_headers(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "DEMON ZONE")
        self.assertIn("Content-Security-Policy", response.headers)
        self.assertIn("script-src 'self'", response.headers["Content-Security-Policy"])
        self.assertNotIn("'unsafe-inline'", response.headers["Content-Security-Policy"].split("script-src")[1].split(";")[0])
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertIn("Permissions-Policy", response.headers)

    def test_health_check(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 200)
        self.assertJSONEqual(response.content, {"status": "ok"})

    @patch("core.views.Game.objects.count", side_effect=OperationalError("db not ready"))
    def test_home_page_handles_database_startup_error(self, _mock_count):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Database setup is not complete yet")

    def test_browse_price_low_no_duplicates_across_multiple_genres(self):
        response = self.client.get(reverse("browse"), {"q": "Neon", "sort": "price-low"})
        self.assertEqual(response.status_code, 200)
        games = list(response.context["games"])
        self.assertEqual(len(games), 1)
        self.assertEqual(games[0], self.game)

    def test_detail_page_and_safe_trailer_embed(self):
        response = self.client.get(self.game.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pulse Forge")
        self.assertContains(response, "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ")

        unsafe_game = Game(
            title="Unsafe",
            slug="unsafe",
            tagline="t",
            short_description="s",
            description="d",
            studio="st",
            release_year=2026,
            price=Decimal("10.00"),
            critic_score=80,
            player_rating=Decimal("4.0"),
            cover_url="https://example.com/c.jpg",
            banner_url="https://example.com/b.jpg",
            trailer_url="http://evil.example.com/payload",
        )
        self.assertEqual(unsafe_game.embed_trailer_url, "")

    def test_genre_hex_color_validation(self):
        bad_genre = Genre(name="Bad", slug="bad", accent_color="red;background:url(x)")
        with self.assertRaises(ValidationError):
            bad_genre.full_clean()

    def test_open_redirect_prevented_on_wishlist(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("toggle-wishlist", kwargs={"slug": self.game.slug}),
            {"next": "https://evil.example.com/phish"},
        )
        self.assertRedirects(response, self.game.get_absolute_url(), fetch_redirect_response=False)
        self.assertTrue(Wishlist.objects.filter(user=self.user, game=self.game).exists())

    def test_review_create_update_and_delete(self):
        self.client.force_login(self.user)
        url = self.game.get_absolute_url()
        res = self.client.post(
            url,
            {"title": "Incredible arena", "score": 5, "body": "Super responsive gameplay and awesome graphics."},
        )
        self.assertRedirects(res, url)
        self.assertEqual(Review.objects.filter(user=self.user, game=self.game).count(), 1)

        del_res = self.client.post(reverse("delete-review", kwargs={"slug": self.game.slug}))
        self.assertRedirects(del_res, url)
        self.assertFalse(Review.objects.filter(user=self.user, game=self.game).exists())

    def test_booking_validation_overlap_availability_and_idor_cancel(self):
        self.client.force_login(self.user)
        future_date = (timezone.localdate() + datetime.timedelta(days=2)).strftime("%Y-%m-%d")
        past_date = (timezone.localdate() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")

        # Reject negative duration
        res_neg = self.client.post(
            reverse("book-station"),
            {
                "station": self.station.id,
                "booking_date": future_date,
                "start_time": "14:00",
                "duration_hours": "-2",
            },
        )
        self.assertEqual(res_neg.status_code, 200)
        self.assertEqual(GameBooking.objects.count(), 0)

        # Reject past date
        res_past = self.client.post(
            reverse("book-station"),
            {
                "station": self.station.id,
                "booking_date": past_date,
                "start_time": "14:00",
                "duration_hours": "2",
            },
        )
        self.assertEqual(res_past.status_code, 200)
        self.assertEqual(GameBooking.objects.count(), 0)

        # Reject unavailable station
        res_disabled = self.client.post(
            reverse("book-station"),
            {
                "station": self.disabled_station.id,
                "booking_date": future_date,
                "start_time": "14:00",
                "duration_hours": "2",
            },
        )
        self.assertEqual(res_disabled.status_code, 200)
        self.assertEqual(GameBooking.objects.count(), 0)

        # Valid booking succeeds
        res_ok = self.client.post(
            reverse("book-station"),
            {
                "station": self.station.id,
                "game": self.game.id,
                "booking_date": future_date,
                "start_time": "14:00",
                "duration_hours": "2",
            },
        )
        self.assertRedirects(res_ok, reverse("dashboard"))
        booking = GameBooking.objects.get()
        self.assertEqual(booking.total_price, Decimal("240.00"))

        # Availability API reports booked slot
        avail = self.client.get(
            reverse("station-availability"),
            {"station": self.station.id, "date": future_date},
        )
        self.assertEqual(avail.status_code, 200)
        self.assertEqual(avail.json()["slots"][0]["start"], "14:00")
        self.assertEqual(avail.json()["slots"][0]["end"], "16:00")

        # Overlapping booking rejected
        res_overlap = self.client.post(
            reverse("book-station"),
            {
                "station": self.station.id,
                "booking_date": future_date,
                "start_time": "15:00",
                "duration_hours": "2",
            },
        )
        self.assertEqual(res_overlap.status_code, 200)
        self.assertEqual(GameBooking.objects.count(), 1)

        # IDOR: other user cannot cancel user's booking
        self.client.force_login(self.other_user)
        idor_res = self.client.post(reverse("cancel-booking", kwargs={"booking_id": booking.id}))
        self.assertEqual(idor_res.status_code, 404)
        booking.refresh_from_db()
        self.assertEqual(booking.status, "CONFIRMED")

        # Owner can cancel
        self.client.force_login(self.user)
        cancel_res = self.client.post(reverse("cancel-booking", kwargs={"booking_id": booking.id}))
        self.assertRedirects(cancel_res, reverse("dashboard"))
        booking.refresh_from_db()
        self.assertEqual(booking.status, "CANCELLED")

    def test_cafeteria_cart_post_only_checkout_and_idor_cancel(self):
        self.client.force_login(self.user)

        # GET must be rejected on state-changing endpoints
        self.assertEqual(self.client.get(reverse("cart-add", kwargs={"item_id": self.burger.id})).status_code, 405)
        self.assertEqual(self.client.get(reverse("cart-remove", kwargs={"item_id": self.burger.id})).status_code, 405)
        self.assertEqual(self.client.get(reverse("checkout")).status_code, 405)

        # AJAX add
        ajax_res = self.client.post(
            reverse("cart-add", kwargs={"item_id": self.burger.id}),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(ajax_res.status_code, 200)
        self.assertTrue(ajax_res.json()["ok"])
        self.assertEqual(ajax_res.json()["cart_total_items"], 1)

        # Add one more via standard POST staying on cart
        add_res = self.client.post(
            reverse("cart-add", kwargs={"item_id": self.burger.id}),
            {"next": reverse("cart")},
        )
        self.assertRedirects(add_res, reverse("cart"))

        # Checkout creates FoodOrder with Decimal math
        checkout_res = self.client.post(
            reverse("checkout"),
            {"table_or_station": "VIP PC Seat 1"},
        )
        self.assertRedirects(checkout_res, reverse("dashboard"))
        order = FoodOrder.objects.get()
        self.assertEqual(order.total_price, Decimal("298.00"))
        self.assertEqual(order.items.count(), 1)
        self.assertEqual(self.client.session.get("cart"), {})

        # IDOR: other user cannot cancel order
        self.client.force_login(self.other_user)
        self.assertEqual(
            self.client.post(reverse("cancel-order", kwargs={"order_id": order.id})).status_code,
            404,
        )

        # Owner can cancel pending order
        self.client.force_login(self.user)
        self.assertRedirects(
            self.client.post(reverse("cancel-order", kwargs={"order_id": order.id})),
            reverse("dashboard"),
        )
        order.refresh_from_db()
        self.assertEqual(order.status, "CANCELLED")
