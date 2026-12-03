import datetime
import json
import os
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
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

    def test_csp_removes_unsafe_inline_style_on_public_pages(self):
        response = self.client.get(reverse("home"))
        csp = response.headers["Content-Security-Policy"]
        style_directive = csp.split("style-src")[1].split(";")[0]
        self.assertNotIn("'unsafe-inline'", style_directive)

    @patch("core.views.connection.cursor", side_effect=OperationalError("db down"))
    def test_health_check_returns_503_on_db_failure(self, _mock_cursor):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 503)
        self.assertJSONEqual(response.content, {"status": "error"})

    def test_overnight_booking_overlap_next_day_and_model_clean(self):
        self.client.force_login(self.user)
        day1 = timezone.localdate() + datetime.timedelta(days=3)
        day2 = day1 + datetime.timedelta(days=1)

        # Existing booking on day2 01:00 - 03:00
        GameBooking.objects.create(
            user=self.other_user,
            station=self.station,
            booking_date=day2,
            start_time=datetime.time(1, 0),
            duration_hours=2,
            total_price=Decimal("240.00"),
            status="CONFIRMED",
        )

        # Overnight booking on day1 23:00 for 4 hours (23:00 -> day2 03:00) must be blocked
        res = self.client.post(
            reverse("book-station"),
            {
                "station": self.station.id,
                "booking_date": day1.strftime("%Y-%m-%d"),
                "start_time": "23:00",
                "duration_hours": "4",
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(GameBooking.objects.count(), 1)

        # Model.clean() must also reject the overlapping booking (e.g. from Django /admin/)
        bad_booking = GameBooking(
            user=self.user,
            station=self.station,
            booking_date=day1,
            start_time=datetime.time(23, 0),
            duration_hours=4,
            total_price=Decimal("480.00"),
            status="CONFIRMED",
        )
        with self.assertRaises(ValidationError):
            bad_booking.full_clean()

    def test_booking_60_day_horizon_and_max_3_active_cap(self):
        cache.clear()
        self.client.force_login(self.user)
        too_far = (timezone.localdate() + datetime.timedelta(days=61)).strftime("%Y-%m-%d")
        res_far = self.client.post(
            reverse("book-station"),
            {
                "station": self.station.id,
                "booking_date": too_far,
                "start_time": "12:00",
                "duration_hours": "1",
            },
        )
        self.assertEqual(res_far.status_code, 200)
        self.assertEqual(GameBooking.objects.count(), 0)

        # Create 3 valid non-overlapping bookings
        for offset in (4, 5, 6):
            d = (timezone.localdate() + datetime.timedelta(days=offset)).strftime("%Y-%m-%d")
            r = self.client.post(
                reverse("book-station"),
                {
                    "station": self.station.id,
                    "booking_date": d,
                    "start_time": "12:00",
                    "duration_hours": "1",
                },
            )
            self.assertRedirects(r, reverse("dashboard"))

        # 4th active booking must be blocked
        d4 = (timezone.localdate() + datetime.timedelta(days=7)).strftime("%Y-%m-%d")
        r4 = self.client.post(
            reverse("book-station"),
            {
                "station": self.station.id,
                "booking_date": d4,
                "start_time": "12:00",
                "duration_hours": "1",
            },
        )
        self.assertEqual(r4.status_code, 200)
        self.assertEqual(GameBooking.objects.filter(user=self.user).count(), 3)

    def test_can_cancel_blocks_started_or_past_bookings(self):
        self.client.force_login(self.user)
        yesterday = timezone.localdate() - datetime.timedelta(days=1)
        past_booking = GameBooking.objects.create(
            user=self.user,
            station=self.station,
            booking_date=yesterday,
            start_time=datetime.time(10, 0),
            duration_hours=2,
            total_price=Decimal("240.00"),
            status="CONFIRMED",
        )
        self.assertFalse(past_booking.can_cancel)
        res = self.client.post(reverse("cancel-booking", kwargs={"booking_id": past_booking.id}))
        self.assertRedirects(res, reverse("dashboard"))
        past_booking.refresh_from_db()
        self.assertEqual(past_booking.status, "CONFIRMED")

    def test_post_login_wishlist_and_cart_add_avoid_405(self):
        # Anonymous POST to toggle-wishlist redirects to login?next=<game_detail>, NOT /wishlist/
        wish_url = reverse("toggle-wishlist", kwargs={"slug": self.game.slug})
        res_wish = self.client.post(wish_url, {"next": self.game.get_absolute_url()})
        expected_wish_login = f"{reverse('login')}?next={self.game.get_absolute_url()}"
        self.assertRedirects(res_wish, expected_wish_login, fetch_redirect_response=False)

        # Anonymous POST to cart-add redirects to login?next=/cafeteria/, NOT /cart/add/...
        cart_url = reverse("cart-add", kwargs={"item_id": self.burger.id})
        res_cart = self.client.post(cart_url, {"next": reverse("cafeteria")})
        expected_cart_login = f"{reverse('login')}?next={reverse('cafeteria')}"
        self.assertRedirects(res_cart, expected_cart_login, fetch_redirect_response=False)

        # Following the login flow lands safely on originating page with 200 (never 405)
        cache.clear()
        login_res = self.client.post(
            f"{reverse('login')}?next={reverse('cafeteria')}",
            {"username": "player1", "password": "StrongPass!123"},
            follow=True,
        )
        self.assertEqual(login_res.status_code, 200)

        # Authenticated GET on toggle-wishlist still returns 405
        self.assertEqual(self.client.get(wish_url).status_code, 405)

    def test_youtube_video_id_regex_enforced(self):
        bad_game = Game(
            title="Bad YT",
            slug="bad-yt",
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
            trailer_url="https://www.youtube.com/watch?v=../../evil",
        )
        self.assertEqual(bad_game.embed_trailer_url, "")

        nocookie_bad = Game(
            title="Bad NoCookie",
            slug="bad-nc",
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
            trailer_url="https://www.youtube-nocookie.com/embed/short",
        )
        self.assertEqual(nocookie_bad.embed_trailer_url, "")

    def test_signup_dpdp_consent_and_rate_limiting(self):
        cache.clear()
        # Missing accept_terms rejected
        res_no_consent = self.client.post(
            reverse("signup"),
            {
                "username": "newgamer1",
                "email": "new@example.com",
                "password1": "StrongPass!999",
                "password2": "StrongPass!999",
            },
        )
        self.assertEqual(res_no_consent.status_code, 200)
        self.assertFalse(User.objects.filter(username="newgamer1").exists())

        # Valid signup with consent succeeds
        res_ok = self.client.post(
            reverse("signup"),
            {
                "username": "newgamer1",
                "email": "new@example.com",
                "password1": "StrongPass!999",
                "password2": "StrongPass!999",
                "accept_terms": "on",
            },
        )
        self.assertRedirects(res_ok, reverse("dashboard"))
        self.assertTrue(User.objects.filter(username="newgamer1").exists())

        # Exhaust signup rate limit (>10 POSTs)
        self.client.logout()
        for _ in range(10):
            last = self.client.post(reverse("signup"), {"username": "x"})
        self.assertEqual(last.status_code, 429)
        cache.clear()

    def test_dpdp_account_export_and_delete(self):
        temp_user = User.objects.create_user(
            username="dpdpuser",
            email="dpdp@example.com",
            password="StrongPass!321",
        )
        self.client.force_login(temp_user)

        export_res = self.client.get(reverse("account-export"))
        self.assertEqual(export_res.status_code, 200)
        self.assertIn("attachment;", export_res.headers.get("Content-Disposition", ""))
        payload = json.loads(export_res.content.decode("utf-8"))
        self.assertEqual(payload["account"]["username"], "dpdpuser")

        # Wrong password does not delete
        bad_del = self.client.post(reverse("account-delete"), {"password": "wrong"})
        self.assertRedirects(bad_del, reverse("dashboard"))
        self.assertTrue(User.objects.filter(username="dpdpuser").exists())

        # Correct password deletes user
        ok_del = self.client.post(reverse("account-delete"), {"password": "StrongPass!321"})
        self.assertRedirects(ok_del, reverse("home"))
        self.assertFalse(User.objects.filter(username="dpdpuser").exists())

    def test_seo_aeo_endpoints_and_public_pages(self):
        robots = self.client.get(reverse("robots-txt"))
        self.assertEqual(robots.status_code, 200)
        self.assertContains(robots, "Sitemap:")

        llms = self.client.get(reverse("llms-txt"))
        self.assertEqual(llms.status_code, 200)
        self.assertContains(llms, "DEMON ZONE")
        self.assertContains(llms, self.station.name)

        sm = self.client.get(reverse("django.contrib.sitemaps.views.sitemap"))
        self.assertEqual(sm.status_code, 200)
        self.assertContains(sm, self.game.get_absolute_url())

        self.assertEqual(self.client.get(reverse("stations")).status_code, 200)
        self.assertEqual(self.client.get(reverse("privacy")).status_code, 200)
        self.assertEqual(self.client.get(reverse("terms")).status_code, 200)
        self.assertEqual(self.client.get(reverse("password_reset")).status_code, 200)

        login_page = self.client.get(reverse("login"))
        self.assertContains(login_page, '<meta name="robots" content="noindex, nofollow">')

        home_page = self.client.get(reverse("home"))
        self.assertContains(home_page, '"@type": "EntertainmentBusiness"')

    def test_ensure_superuser_preserves_password_unless_reset_flag(self):
        env_patch = {
            "DJANGO_SUPERUSER_USERNAME": "bossadmin",
            "DJANGO_SUPERUSER_EMAIL": "boss@example.com",
            "DJANGO_SUPERUSER_PASSWORD": "InitialStrongPassword!1",
        }
        with patch.dict(os.environ, env_patch):
            call_command("ensure_superuser", stdout=StringIO())
            admin_user = User.objects.get(username="bossadmin")
            self.assertTrue(admin_user.check_password("InitialStrongPassword!1"))

        # Running again with a different env password does NOT overwrite without --reset-password
        env_patch["DJANGO_SUPERUSER_PASSWORD"] = "NewStrongPassword!2"
        with patch.dict(os.environ, env_patch):
            call_command("ensure_superuser", stdout=StringIO())
            admin_user.refresh_from_db()
            self.assertTrue(admin_user.check_password("InitialStrongPassword!1"))

            # With --reset-password it explicitly updates
            call_command("ensure_superuser", "--reset-password", stdout=StringIO())
            admin_user.refresh_from_db()
            self.assertTrue(admin_user.check_password("NewStrongPassword!2"))
