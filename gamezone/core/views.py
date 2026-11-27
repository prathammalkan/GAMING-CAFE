import datetime
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import OperationalError, ProgrammingError, transaction
from django.db.models import Avg, Count, Q
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from .forms import BookingForm, CheckoutForm, ReviewForm, SignUpForm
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
    prev_date = target_date - datetime.timedelta(days=1)
    return GameBooking.objects.filter(
        station=station,
        booking_date__in=[prev_date, target_date],
        status__in=["CONFIRMED", "PENDING"],
    ).order_by("booking_date", "start_time")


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

    return render(request, "core/home.html", context)


def health_check(request):
    return JsonResponse({"status": "ok"})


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
        },
    )


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, f"Welcome to DEMON ZONE, {user.username}.")
        return redirect("dashboard")
    return render(request, "registration/signup.html", {"form": form})


@require_POST
@login_required
def toggle_wishlist(request, slug):
    game = get_object_or_404(Game, slug=slug)
    item, created = Wishlist.objects.get_or_create(user=request.user, game=game)
    if created:
        messages.success(request, f"{game.title} added to your wishlist.")
    else:
        item.delete()
        messages.info(request, f"{game.title} removed from your wishlist.")
    target = _safe_redirect_url(request, request.POST.get("next"), game.get_absolute_url())
    return redirect(target)


@login_required
def book_station(request):
    stations = GamingStation.objects.filter(is_available=True)
    games = Game.objects.prefetch_related("genres").all()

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

        form = BookingForm(request.POST)
        if form.is_valid():
            station_choice = form.cleaned_data["station"]
            game = form.cleaned_data["game"]
            booking_date = form.cleaned_data["booking_date"]
            start_time = form.cleaned_data["start_time"]
            duration_hours = form.cleaned_data["duration_hours"]

            start_dt = datetime.datetime.combine(booking_date, start_time)
            end_dt = start_dt + datetime.timedelta(hours=duration_hours)

            with transaction.atomic():
                try:
                    station = GamingStation.objects.select_for_update().get(
                        pk=station_choice.pk,
                        is_available=True,
                    )
                except GamingStation.DoesNotExist:
                    messages.error(request, "That gaming station is currently unavailable.")
                    return redirect("book-station")

                overlap = False
                for existing in _overlapping_bookings(station, booking_date):
                    b_start = datetime.datetime.combine(
                        existing.booking_date, existing.start_time
                    )
                    b_end = b_start + datetime.timedelta(hours=existing.duration_hours)
                    if start_dt < b_end and end_dt > b_start:
                        overlap = True
                        break

                if overlap:
                    messages.error(
                        request,
                        f"Sorry, {station.name} is already booked during that time slot.",
                    )
                else:
                    total_price = station.price_per_hour * Decimal(duration_hours)
                    GameBooking.objects.create(
                        user=request.user,
                        station=station,
                        game=game,
                        booking_date=booking_date,
                        start_time=start_time,
                        duration_hours=duration_hours,
                        total_price=total_price,
                        status="CONFIRMED",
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
            "booking_date": booking_date_str,
            "start_time": start_time_str,
            "duration_hours": str(duration_hours_str),
            "form": form,
        },
    )


@require_GET
@login_required
def station_availability(request):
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
        },
    )


@require_POST
@login_required
def cart_add(request, item_id):
    food_item = get_object_or_404(FoodItem, id=item_id, is_available=True)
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

    target = _safe_redirect_url(request, request.POST.get("next"), reverse("cafeteria"))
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

    active_bookings = (
        GameBooking.objects.filter(user=request.user, status="CONFIRMED")
        .select_related("station")[:3]
    )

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
        messages.info(request, f"Cafeteria order #{order.id} has been cancelled.")
    return redirect("dashboard")
