import datetime
import json
import logging
from decimal import Decimal
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import OperationalError, ProgrammingError, connection, transaction
from django.db.models import Avg, Count, Q
from django.db.models.functions import Coalesce
from django.http import HttpResponse, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_GET, require_POST

from .forms import BookingForm, CheckoutForm, DeleteAccountForm, ReviewForm, SignUpForm
from .models import (
    FoodItem,
    FoodOrder,
    FoodOrderItem,
    Game,
    GameBooking,
    GamingStation,
    Genre,
    Platform,
    Review,
    Wishlist,
)

MAX_CART_ITEM_QTY = 50
MAX_ACTIVE_BOOKINGS_PER_USER = 3

audit_logger = logging.getLogger("core.audit")

PLATFORM_SLUG_TO_STATION_TYPE = {
    "pc": "PC",
    "pc-games": "PC",
    "ps5": "PS5",
    "ps5-console": "PS5",
    "ps4": "PS4",
    "ps4-console": "PS4",
    "car-simulator": "CAR_SIM",
    "car-sim": "CAR_SIM",
    "bike-simulator": "BIKE_SIM",
    "bike-sim": "BIKE_SIM",
}


def _safe_json_ld(payload):
    """Serialize a Schema.org dict into HTML-safe JSON-LD."""
    raw = json.dumps(payload, ensure_ascii=False)
    escaped = raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return mark_safe(escaped)


def _client_ip(request):
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        return xff.split(",")[0].strip()[:64]
    return (request.META.get("REMOTE_ADDR") or "unknown")[:64]


def _is_rate_limited(request, scope, limit, window_seconds):
    actor = f"user:{request.user.pk}" if request.user.is_authenticated else f"ip:{_client_ip(request)}"
    key = f"rl:{scope}:{actor}"
    if cache.add(key, 1, timeout=window_seconds):
        return False
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=window_seconds)
        return False
    if count > limit:
        audit_logger.warning("rate_limit_exceeded scope=%s actor=%s", scope, actor)
        return True
    return False


def _safe_redirect_url(request, candidate, fallback):
    """Prevent open redirects by allowing only same-host URLs."""
    target = (candidate or "").strip()
    if target and url_has_allowed_host_and_scheme(
        target,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return target
    return fallback


def _get_clean_cart(request):
    """Return a sanitized {str(item_id): int(qty)} dict from session."""
    raw = request.session.get("cart", {})
    if not isinstance(raw, dict):
        return {}
    cleaned = {}
    for key, val in raw.items():
        try:
            item_id = int(key)
            qty = int(val)
        except (TypeError, ValueError):
            continue
        if item_id > 0 and 1 <= qty <= MAX_CART_ITEM_QTY:
            cleaned[str(item_id)] = qty
    return cleaned


def _overlapping_bookings(station, target_date):
    """Return active bookings for station that touch target_date (including overnight)."""
    return GameBooking.overlapping_candidates(station, target_date)


def _compatible_station_types_for_game(game):
    """Map a game's platforms/genres to compatible GamingStation types."""
    if not game:
        return []
    slugs = [p.slug.lower() for p in game.platforms.all()] + [g.slug.lower() for g in game.genres.all()]
    matched = []
    for slug in slugs:
        stype = PLATFORM_SLUG_TO_STATION_TYPE.get(slug)
        if stype and stype not in matched:
            matched.append(stype)
    return matched


class RateLimitedLoginView(auth_views.LoginView):
    template_name = "registration/login.html"

    def post(self, request, *args, **kwargs):
        if _is_rate_limited(request, "login", 15, 600):
            form = self.get_form()
            messages.error(request, "Too many login attempts. Please wait a few minutes and try again.")
            return self.render_to_response(self.get_context_data(form=form), status=429)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        audit_logger.info("login_success user=%s ip=%s", form.get_user().username, _client_ip(self.request))
        return super().form_valid(form)

    def form_invalid(self, form):
        username = (self.request.POST.get("username") or "")[:64]
        audit_logger.warning("login_failed username=%s ip=%s", username, _client_ip(self.request))
        return super().form_invalid(form)


def home(request):
    context = {
        "featured_game": None,
        "trending_games": [],
        "new_releases": [],
        "editors_picks": [],
        "genres": [],
        "total_games": 0,
        "total_reviews": 0,
        "total_platforms": 0,
        "total_stations": 0,
        "total_food_items": 0,
        "database_ready": True,
    }

    try:
        games = (
            Game.objects.prefetch_related("genres", "platforms")
            .annotate(
                review_average=Avg("reviews__score"),
                review_count=Count("reviews", distinct=True),
            )
        )
        context.update(
            {
                "featured_game": games.filter(is_featured=True).first() or games.first(),
                "trending_games": games.filter(is_trending=True)[:4],
                "new_releases": games.filter(is_new_release=True)[:4],
                "editors_picks": games.filter(is_editors_pick=True)[:3],
                "genres": Genre.objects.annotate(game_count=Count("games"))[:6],
                "total_games": Game.objects.count(),
                "total_reviews": Review.objects.count(),
                "total_platforms": Platform.objects.count(),
                "total_stations": GamingStation.objects.filter(is_available=True).count(),
                "total_food_items": FoodItem.objects.filter(is_available=True).count(),
            }
        )
    except (OperationalError, ProgrammingError):
        context["database_ready"] = False

    base_url = f"{request.scheme}://{request.get_host()}"
    context["local_business_json_ld"] = _safe_json_ld(
        {
            "@context": "https://schema.org",
            "@type": "EntertainmentBusiness",
            "name": "DEMON ZONE",
            "description": (
                "High-refresh PC gaming lounges, PS5/PS4 console arenas, "
                "formula car & superbike simulators, and seat-side cafeteria."
            ),
            "url": base_url,
            "priceRange": "Rs. 80 - Rs. 250 / hr",
            "openingHours": "Mo-Su 10:00-23:59",
            "servesCuisine": "Cafeteria Snacks, Burgers, Pizza, Beverages",
        }
    )

    return render(request, "core/home.html", context)


def health_check(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except (OperationalError, ProgrammingError):
        return JsonResponse({"status": "error"}, status=503)
    return JsonResponse({"status": "ok"})


def stations_list(request):
    stations = GamingStation.objects.filter(is_available=True)
    return render(
        request,
        "core/stations.html",
        {
            "stations": stations,
            "station_types": GamingStation.STATION_TYPES,
        },
    )


def browse_games(request):
    games = (
        Game.objects.prefetch_related("genres", "platforms")
        .annotate(
            effective_price=Coalesce("discount_price", "price"),
            review_average=Avg("reviews__score"),
            review_count=Count("reviews", distinct=True),
        )
        .all()
    )
    genres = Genre.objects.all()
    platforms = Platform.objects.all()

    query = request.GET.get("q", "").strip()[:100]
    selected_genre = request.GET.get("genre", "").strip()
    selected_platform = request.GET.get("platform", "").strip()
    sort = request.GET.get("sort", "featured").strip()

    if query:
        games = games.filter(
            Q(title__icontains=query)
            | Q(tagline__icontains=query)
            | Q(studio__icontains=query)
            | Q(genres__name__icontains=query)
        )

    if selected_genre:
        games = games.filter(genres__slug=selected_genre)

    if selected_platform:
        games = games.filter(platforms__slug=selected_platform)

    sort_map = {
        "featured": ["-is_featured", "-critic_score", "title"],
        "rating": ["-critic_score", "-player_rating", "title"],
        "latest": ["-release_year", "title"],
        "price-low": ["effective_price", "title"],
        "price-high": ["-effective_price", "title"],
    }

    order_fields = sort_map.get(sort, sort_map["featured"])
    games = games.order_by(*order_fields).distinct()

    paginator = Paginator(games, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "games": page_obj,
        "page_obj": page_obj,
        "total_results": paginator.count,
        "genres": genres,
        "platforms": platforms,
        "filters": {
            "q": query,
            "genre": selected_genre,
            "platform": selected_platform,
            "sort": sort if sort in sort_map else "featured",
        },
    }
    return render(request, "core/browse.html", context)


def game_detail(request, slug):
    game = get_object_or_404(
        Game.objects.prefetch_related("genres", "platforms", "gallery", "reviews__user"),
        slug=slug,
    )
    existing_review = None
    if request.user.is_authenticated:
        existing_review = Review.objects.filter(game=game, user=request.user).first()

    review_form = ReviewForm(instance=existing_review)

    if request.method == "POST":
        if not request.user.is_authenticated:
            login_url = reverse("login")
            return redirect(f"{login_url}?next={request.path}")
        review_form = ReviewForm(request.POST, instance=existing_review)
        if review_form.is_valid():
            Review.objects.update_or_create(
                game=game,
                user=request.user,
                defaults={
                    "title": review_form.cleaned_data["title"],
                    "score": review_form.cleaned_data["score"],
                    "body": review_form.cleaned_data["body"],
                },
            )
            messages.success(
                request,
                "Your review has been updated." if existing_review else "Your review has been published.",
            )
            return redirect(game.get_absolute_url())

    related_games = (
        Game.objects.filter(genres__in=game.genres.all())
        .exclude(pk=game.pk)
        .prefetch_related("genres")
        .distinct()[:3]
    )
    in_wishlist = (
        request.user.is_authenticated
        and Wishlist.objects.filter(user=request.user, game=game).exists()
    )
    review_stats = game.reviews.aggregate(
        average=Avg("score"),
        count=Count("id"),
    )

    game_ld = {
        "@context": "https://schema.org",
        "@type": "VideoGame",
        "name": game.title,
        "description": game.short_description,
        "genre": [g.name for g in game.genres.all()],
        "gamePlatform": [p.name for p in game.platforms.all()],
        "publisher": {"@type": "Organization", "name": game.studio},
        "image": game.cover_url,
        "url": f"{request.scheme}://{request.get_host()}{game.get_absolute_url()}",
    }
    if review_stats["count"]:
        game_ld["aggregateRating"] = {
            "@type": "AggregateRating",
            "ratingValue": round(float(review_stats["average"]), 1),
            "ratingCount": review_stats["count"],
            "bestRating": 5,
            "worstRating": 1,
        }

    return render(
        request,
        "core/game_detail.html",
        {
            "game": game,
            "related_games": related_games,
            "review_form": review_form,
            "existing_review": existing_review,
            "review_stats": review_stats,
            "in_wishlist": in_wishlist,
            "game_json_ld": _safe_json_ld(game_ld),
        },
    )


@require_POST
@login_required
def delete_review(request, slug):
    game = get_object_or_404(Game, slug=slug)
    deleted_count, _ = Review.objects.filter(game=game, user=request.user).delete()
    if deleted_count:
        messages.info(request, "Your review has been removed.")
    return redirect(game.get_absolute_url())


@login_required
def wishlist(request):
    items = (
        Wishlist.objects.filter(user=request.user)
        .select_related("game")
        .prefetch_related("game__genres")
    )
    return render(request, "core/wishlist.html", {"items": items})


@login_required
def dashboard(request):
    wishlist_qs = Wishlist.objects.filter(user=request.user).select_related("game")
    reviews_qs = Review.objects.filter(user=request.user).select_related("game")
    bookings = GameBooking.objects.filter(user=request.user).select_related("station", "game")[:10]
    food_orders = FoodOrder.objects.filter(user=request.user).prefetch_related("items__food_item")[:10]
    return render(
        request,
        "core/dashboard.html",
        {
            "items": wishlist_qs[:4],
            "wishlist_count": wishlist_qs.count(),
            "reviews": reviews_qs[:4],
            "review_count": reviews_qs.count(),
            "bookings": bookings,
            "food_orders": food_orders,
            "delete_form": DeleteAccountForm(),
        },
    )


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST" and _is_rate_limited(request, "signup", 10, 600):
        form = SignUpForm(request.POST)
        messages.error(request, "Too many signup attempts. Please try again in a few minutes.")
        return render(request, "registration/signup.html", {"form": form}, status=429)

    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        audit_logger.info("user_signup user=%s ip=%s", user.username, _client_ip(request))
        messages.success(request, f"Welcome to DEMON ZONE, {user.username}.")
        return redirect("dashboard")
    return render(request, "registration/signup.html", {"form": form})


def toggle_wishlist(request, slug):
    game = get_object_or_404(Game, slug=slug)
    target = _safe_redirect_url(
        request,
        request.POST.get("next") or request.GET.get("next"),
        game.get_absolute_url(),
    )
    if not request.user.is_authenticated:
        messages.info(request, "Please log in to save games to your wishlist.")
        return redirect(f"{reverse('login')}?next={quote(target, safe='/')}")
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    item, created = Wishlist.objects.get_or_create(user=request.user, game=game)
    if created:
        messages.success(request, f"{game.title} added to your wishlist.")
    else:
        item.delete()
        messages.info(request, f"{game.title} removed from your wishlist.")
    return redirect(target)


@login_required
def book_station(request):
    stations = GamingStation.objects.filter(is_available=True)
    games = Game.objects.prefetch_related("genres", "platforms").all()

    selected_station = request.GET.get("station", "")
    selected_game = request.GET.get("game", "")
    booking_date_str = request.GET.get("booking_date", "")
    start_time_str = request.GET.get("start_time", "")
    duration_hours_str = request.GET.get("duration_hours", "1")
    form = None

    if request.method == "POST":
        selected_station = request.POST.get("station", "")
        selected_game = request.POST.get("game", "")
        booking_date_str = request.POST.get("booking_date", "")
        start_time_str = request.POST.get("start_time", "")
        duration_hours_str = request.POST.get("duration_hours", "1")

        if _is_rate_limited(request, "book_station", 20, 600):
            messages.error(request, "Too many booking requests. Please wait a moment before trying again.")
            return render(
                request,
                "core/book_station.html",
                {
                    "stations": stations,
                    "station_types": GamingStation.STATION_TYPES,
                    "games": games,
                    "selected_station": str(selected_station),
                    "selected_game": str(selected_game),
                    "booking_date": booking_date_str,
                    "start_time": start_time_str,
                    "duration_hours": str(duration_hours_str),
                    "form": BookingForm(request.POST),
                    "compatible_types": [],
                    "selected_game_obj": None,
                },
                status=429,
            )

        form = BookingForm(request.POST)
        if form.is_valid():
            station_choice = form.cleaned_data["station"]
            game = form.cleaned_data["game"]
            booking_date = form.cleaned_data["booking_date"]
            start_time = form.cleaned_data["start_time"]
            duration_hours = form.cleaned_data["duration_hours"]

            with transaction.atomic():
                try:
                    station = GamingStation.objects.select_for_update().get(
                        pk=station_choice.pk,
                        is_available=True,
                    )
                except GamingStation.DoesNotExist:
                    messages.error(request, "That gaming station is currently unavailable.")
                    return redirect("book-station")

                active_user_bookings = [
                    b
                    for b in GameBooking.objects.filter(
                        user=request.user,
                        status__in=["PENDING", "CONFIRMED"],
                        booking_date__gte=timezone.localdate() - datetime.timedelta(days=1),
                    )
                    if b.is_upcoming_or_active
                ]
                if len(active_user_bookings) >= MAX_ACTIVE_BOOKINGS_PER_USER:
                    messages.error(
                        request,
                        f"You can hold at most {MAX_ACTIVE_BOOKINGS_PER_USER} active station bookings at a time.",
                    )
                else:
                    total_price = station.price_per_hour * Decimal(duration_hours)
                    booking = GameBooking(
                        user=request.user,
                        station=station,
                        game=game,
                        booking_date=booking_date,
                        start_time=start_time,
                        duration_hours=duration_hours,
                        total_price=total_price,
                        status="CONFIRMED",
                    )
                    try:
                        booking.clean()
                    except ValidationError as exc:
                        for err in exc.messages:
                            messages.error(request, err)
                    else:
                        booking.save()
                        audit_logger.info(
                            "booking_created id=%s user=%s station=%s date=%s",
                            booking.id,
                            request.user.username,
                            station.name,
                            booking_date,
                        )
                        messages.success(
                            request,
                            f"Slot booked successfully for {station.name}! Total: Rs. {total_price:.2f}",
                        )
                        return redirect("dashboard")
        else:
            for field_errors in form.errors.values():
                for err in field_errors:
                    messages.error(request, err)

    selected_game_obj = None
    compatible_types = []
    if str(selected_game).isdigit():
        selected_game_obj = games.filter(pk=int(selected_game)).first()
        compatible_types = _compatible_station_types_for_game(selected_game_obj)

    station_types = GamingStation.STATION_TYPES
    return render(
        request,
        "core/book_station.html",
        {
            "stations": stations,
            "station_types": station_types,
            "games": games,
            "selected_station": str(selected_station),
            "selected_game": str(selected_game),
            "selected_game_obj": selected_game_obj,
            "compatible_types": compatible_types,
            "booking_date": booking_date_str,
            "start_time": start_time_str,
            "duration_hours": str(duration_hours_str),
            "form": form,
        },
    )


@require_GET
@login_required
def station_availability(request):
    if _is_rate_limited(request, "station_availability", 60, 60):
        return JsonResponse({"error": "Too many requests. Please slow down."}, status=429)

    station_id = request.GET.get("station", "").strip()
    date_str = request.GET.get("date", "").strip()

    if not station_id.isdigit() or not date_str:
        return JsonResponse({"error": "Invalid parameters."}, status=400)

    try:
        target_date = datetime.datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return JsonResponse({"error": "Invalid date format."}, status=400)

    station = GamingStation.objects.filter(id=int(station_id), is_available=True).first()
    if not station:
        return JsonResponse({"error": "Station not found."}, status=404)

    day_start = datetime.datetime.combine(target_date, datetime.time.min)
    day_end = day_start + datetime.timedelta(days=1)

    slots = []
    for booking in _overlapping_bookings(station, target_date):
        b_start = datetime.datetime.combine(booking.booking_date, booking.start_time)
        b_end = b_start + datetime.timedelta(hours=booking.duration_hours)
        if b_start < day_end and b_end > day_start:
            clamped_start = max(b_start, day_start)
            clamped_end = min(b_end, day_end)
            end_label = "24:00" if clamped_end == day_end else clamped_end.strftime("%H:%M")
            slots.append(
                {
                    "start": clamped_start.strftime("%H:%M"),
                    "end": end_label,
                    "status": booking.get_status_display(),
                }
            )

    return JsonResponse({"station": station.name, "date": date_str, "slots": slots})


@require_POST
@login_required
def cancel_booking(request, booking_id):
    booking = get_object_or_404(GameBooking, id=booking_id, user=request.user)
    if not booking.can_cancel:
        messages.error(request, "This booking can no longer be cancelled.")
    else:
        booking.status = "CANCELLED"
        booking.save(update_fields=["status", "updated_at"])
        audit_logger.info("booking_cancelled id=%s user=%s", booking.id, request.user.username)
        messages.info(request, f"Booking for {booking.station.name} has been cancelled.")
    return redirect("dashboard")


def cafeteria(request):
    food_items = FoodItem.objects.filter(is_available=True)
    selected_category = request.GET.get("category", "").strip().upper()
    query = request.GET.get("q", "").strip()[:80]

    valid_categories = {choice[0] for choice in FoodItem.CATEGORY_CHOICES}
    if selected_category not in valid_categories:
        selected_category = ""

    if selected_category:
        food_items = food_items.filter(category=selected_category)

    if query:
        food_items = food_items.filter(
            Q(name__icontains=query) | Q(description__icontains=query)
        )

    cart = _get_clean_cart(request)
    cart_total_items = sum(cart.values())

    menu_items_ld = [
        {
            "@type": "MenuItem",
            "name": item.name,
            "description": item.description,
            "offers": {
                "@type": "Offer",
                "price": str(item.price),
                "priceCurrency": "INR",
            },
        }
        for item in food_items[:20]
    ]
    menu_json_ld = _safe_json_ld(
        {
            "@context": "https://schema.org",
            "@type": "Menu",
            "name": "DEMON ZONE Cafeteria Menu",
            "hasMenuItem": menu_items_ld,
        }
    )

    return render(
        request,
        "core/cafeteria.html",
        {
            "food_items": food_items,
            "categories": FoodItem.CATEGORY_CHOICES,
            "selected_category": selected_category,
            "search_query": query,
            "cart": cart,
            "cart_total_items": cart_total_items,
            "menu_json_ld": menu_json_ld,
        },
    )


def cart_add(request, item_id):
    food_item = get_object_or_404(FoodItem, id=item_id, is_available=True)
    target = _safe_redirect_url(
        request,
        request.POST.get("next") or request.GET.get("next"),
        reverse("cafeteria"),
    )
    if not request.user.is_authenticated:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse(
                {
                    "ok": False,
                    "login_url": f"{reverse('login')}?next={quote(target, safe='/')}",
                    "error": "Please log in to add items to your tray.",
                },
                status=401,
            )
        messages.info(request, "Please log in to add items to your cafeteria tray.")
        return redirect(f"{reverse('login')}?next={quote(target, safe='/')}")
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    cart = _get_clean_cart(request)
    cart_id_str = str(food_item.id)
    current_qty = cart.get(cart_id_str, 0)

    if current_qty >= MAX_CART_ITEM_QTY:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse(
                {"ok": False, "error": f"Maximum {MAX_CART_ITEM_QTY} per item reached."},
                status=400,
            )
        messages.warning(request, f"Maximum quantity ({MAX_CART_ITEM_QTY}) reached for {food_item.name}.")
    else:
        cart[cart_id_str] = current_qty + 1
        request.session["cart"] = cart
        request.session.modified = True
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse(
                {
                    "ok": True,
                    "item_id": food_item.id,
                    "item_name": food_item.name,
                    "item_qty": cart[cart_id_str],
                    "cart_total_items": sum(cart.values()),
                }
            )
        messages.success(request, f"{food_item.name} added to your cafeteria tray.")

    return redirect(target)


@require_POST
@login_required
def cart_remove(request, item_id):
    cart = _get_clean_cart(request)
    cart_id_str = str(item_id)
    remove_all = request.POST.get("action") == "delete"

    if cart_id_str in cart:
        if remove_all or cart[cart_id_str] <= 1:
            del cart[cart_id_str]
        else:
            cart[cart_id_str] -= 1
        request.session["cart"] = cart
        request.session.modified = True
        messages.info(request, "Tray updated.")

    target = _safe_redirect_url(request, request.POST.get("next"), reverse("cart"))
    return redirect(target)


@require_POST
@login_required
def cart_clear(request):
    request.session["cart"] = {}
    request.session.modified = True
    messages.info(request, "Your cafeteria tray has been cleared.")
    return redirect("cafeteria")


@login_required
def cart_view(request):
    cart = _get_clean_cart(request)
    item_ids = [int(k) for k in cart.keys()]
    available_items = FoodItem.objects.in_bulk(item_ids)

    cart_items = []
    total_price = Decimal("0.00")
    cleaned_cart = {}
    removed_unavailable = False

    for item_id_str, qty in cart.items():
        food_item = available_items.get(int(item_id_str))
        if not food_item or not food_item.is_available:
            removed_unavailable = True
            continue
        item_total = food_item.price * Decimal(qty)
        total_price += item_total
        cleaned_cart[item_id_str] = qty
        cart_items.append(
            {
                "food_item": food_item,
                "quantity": qty,
                "total_price": item_total,
            }
        )

    if cleaned_cart != request.session.get("cart", {}):
        request.session["cart"] = cleaned_cart
        request.session.modified = True
    if removed_unavailable:
        messages.warning(request, "Unavailable items were removed from your tray.")

    candidate_bookings = (
        GameBooking.objects.filter(
            user=request.user,
            status="CONFIRMED",
            booking_date__gte=timezone.localdate() - datetime.timedelta(days=1),
        )
        .select_related("station")
    )
    active_bookings = [b for b in candidate_bookings if b.is_upcoming_or_active][:3]

    return render(
        request,
        "core/cart.html",
        {
            "cart_items": cart_items,
            "total_price": total_price,
            "active_bookings": active_bookings,
        },
    )


@require_POST
@login_required
def checkout(request):
    if _is_rate_limited(request, "checkout", 20, 600):
        messages.error(request, "Too many checkout requests. Please wait a moment.")
        return redirect("cart")

    cart = _get_clean_cart(request)
    if not cart:
        messages.error(request, "Your cafeteria tray is empty.")
        return redirect("cafeteria")

    form = CheckoutForm(request.POST)
    if not form.is_valid():
        for field_errors in form.errors.values():
            for err in field_errors:
                messages.error(request, err)
        return redirect("cart")

    table_or_station = form.cleaned_data["table_or_station"]
    item_ids = [int(k) for k in cart.keys()]

    with transaction.atomic():
        items_by_id = FoodItem.objects.filter(id__in=item_ids, is_available=True).in_bulk()
        if len(items_by_id) != len(item_ids):
            messages.error(
                request,
                "One or more items in your tray are no longer available. Please review your tray.",
            )
            return redirect("cart")

        order = FoodOrder.objects.create(
            user=request.user,
            status="PENDING",
            table_or_station=table_or_station,
            total_price=Decimal("0.00"),
        )

        calculated_total = Decimal("0.00")
        order_items = []
        for item_id_str, qty in cart.items():
            food_item = items_by_id[int(item_id_str)]
            line_price = food_item.price
            calculated_total += line_price * Decimal(qty)
            order_items.append(
                FoodOrderItem(
                    order=order,
                    food_item=food_item,
                    quantity=qty,
                    price=line_price,
                )
            )

        FoodOrderItem.objects.bulk_create(order_items)
        order.total_price = calculated_total
        order.save(update_fields=["total_price", "updated_at"])

    request.session["cart"] = {}
    request.session.modified = True
    audit_logger.info(
        "order_created id=%s user=%s total=%s",
        order.id,
        request.user.username,
        calculated_total,
    )

    messages.success(
        request,
        f"Cafeteria order #{order.id} placed! Delivering to {table_or_station} shortly. Total: Rs. {calculated_total:.2f}",
    )
    return redirect("dashboard")


@require_POST
@login_required
def cancel_order(request, order_id):
    order = get_object_or_404(FoodOrder, id=order_id, user=request.user)
    if not order.can_cancel:
        messages.error(request, "This order is already being prepared or completed and cannot be cancelled.")
    else:
        order.status = "CANCELLED"
        order.save(update_fields=["status", "updated_at"])
        audit_logger.info("order_cancelled id=%s user=%s", order.id, request.user.username)
        messages.info(request, f"Cafeteria order #{order.id} has been cancelled.")
    return redirect("dashboard")


def privacy_policy(request):
    return render(request, "core/privacy.html")


def terms_of_service(request):
    return render(request, "core/terms.html")


@require_GET
@login_required
def export_account_data(request):
    user = request.user
    payload = {
        "exported_at": timezone.now().isoformat(),
        "account": {
            "username": user.username,
            "email": user.email,
            "date_joined": user.date_joined.isoformat(),
        },
        "bookings": [
            {
                "id": b.id,
                "station": b.station.name,
                "game": b.game.title if b.game else None,
                "booking_date": b.booking_date.isoformat(),
                "start_time": b.start_time.strftime("%H:%M"),
                "duration_hours": b.duration_hours,
                "total_price": str(b.total_price),
                "status": b.status,
            }
            for b in GameBooking.objects.filter(user=user).select_related("station", "game")
        ],
        "food_orders": [
            {
                "id": o.id,
                "table_or_station": o.table_or_station,
                "total_price": str(o.total_price),
                "status": o.status,
                "created_at": o.created_at.isoformat(),
                "items": [
                    {
                        "name": item.food_item.name,
                        "quantity": item.quantity,
                        "unit_price": str(item.price),
                    }
                    for item in o.items.all()
                ],
            }
            for o in FoodOrder.objects.filter(user=user).prefetch_related("items__food_item")
        ],
        "reviews": [
            {
                "game": r.game.title,
                "title": r.title,
                "score": r.score,
                "body": r.body,
                "created_at": r.created_at.isoformat(),
            }
            for r in Review.objects.filter(user=user).select_related("game")
        ],
        "wishlist": [
            w.game.title
            for w in Wishlist.objects.filter(user=user).select_related("game")
        ],
    }
    audit_logger.info("account_data_exported user=%s", user.username)
    response = HttpResponse(
        json.dumps(payload, indent=2, ensure_ascii=False),
        content_type="application/json; charset=utf-8",
    )
    response["Content-Disposition"] = 'attachment; filename="demonzone-account-data.json"'
    return response


@require_POST
@login_required
def delete_account(request):
    form = DeleteAccountForm(request.POST)
    if not form.is_valid() or not request.user.check_password(form.cleaned_data["password"]):
        messages.error(request, "Password confirmation failed. Account was not deleted.")
        return redirect("dashboard")

    username = request.user.username
    user = request.user
    logout(request)
    user.delete()
    audit_logger.info("account_deleted user=%s", username)
    messages.info(request, "Your account and personal data have been permanently deleted.")
    return redirect("home")


@require_GET
def robots_txt(request):
    base_url = f"{request.scheme}://{request.get_host()}"
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin/",
        "Disallow: /dashboard/",
        "Disallow: /cart/",
        "Disallow: /wishlist/",
        "Disallow: /api/",
        "Disallow: /login/",
        "Disallow: /signup/",
        "Disallow: /accounts/",
        f"Sitemap: {base_url}/sitemap.xml",
        "",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


@require_GET
def llms_txt(request):
    base_url = f"{request.scheme}://{request.get_host()}"
    station_lines = []
    menu_lines = []
    try:
        for st in GamingStation.objects.filter(is_available=True):
            station_lines.append(
                f"- {st.name} ({st.get_station_type_display()}): Rs. {st.price_per_hour}/hr"
            )
        for item in FoodItem.objects.filter(is_available=True)[:15]:
            menu_lines.append(
                f"- {item.name} ({item.get_category_display()}): Rs. {item.price}"
            )
    except (OperationalError, ProgrammingError):
        pass

    sections = [
        "# DEMON ZONE",
        "",
        "> High-refresh PC gaming lounges, PS5/PS4 console arenas, formula car & superbike simulators, and seat-side cafeteria ordering.",
        "",
        "## Key Pages",
        f"- Home: {base_url}/",
        f"- Game Catalog: {base_url}/browse/",
        f"- Gaming Stations & Hourly Pricing: {base_url}/stations/",
        f"- Cafeteria Menu: {base_url}/cafeteria/",
        f"- Book a Slot (login required): {base_url}/book/",
        f"- Privacy Policy: {base_url}/privacy/",
        f"- Terms & Cancellation Policy: {base_url}/terms/",
        "",
        "## Gaming Stations & Rates",
        *(station_lines or ["- PC, PS5, PS4, Formula Car & Superbike simulators (Rs. 80 - Rs. 250/hr)"]),
        "",
        "## Cafeteria Highlights",
        *(menu_lines or ["- Burgers, Fries, Pizzas, Cold Coffee, Energy Drinks, Desserts"]),
        "",
    ]
    return HttpResponse("\n".join(sections), content_type="text/plain; charset=utf-8")
