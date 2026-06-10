from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db import OperationalError, ProgrammingError
from django.db.models import Avg, Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

import datetime
from .forms import ReviewForm
from .models import Game, Genre, Platform, Review, Wishlist, GamingStation, GameBooking, FoodItem, FoodOrder, FoodOrderItem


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
        "database_ready": True,
    }

    try:
        games = (
            Game.objects.prefetch_related("genres", "platforms")
            .annotate(review_average=Avg("reviews__score"), review_count=Count("reviews"))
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
            }
        )
    except (OperationalError, ProgrammingError):
        context["database_ready"] = False

    return render(request, "core/home.html", context)


def health_check(request):
    return JsonResponse({"status": "ok"})


def browse_games(request):
    games = Game.objects.prefetch_related("genres", "platforms").all()
    genres = Genre.objects.all()
    platforms = Platform.objects.all()

    query = request.GET.get("q", "").strip()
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
        "rating": ["-critic_score", "-player_rating"],
        "latest": ["-release_year", "title"],
        "price-low": ["active_price", "title"],
        "price-high": ["-price", "title"],
    }

    if sort == "price-low":
        games = sorted(games, key=lambda game: game.active_price)
    else:
        games = games.order_by(*sort_map.get(sort, sort_map["featured"])).distinct()

    context = {
        "games": games,
        "genres": genres,
        "platforms": platforms,
        "filters": {
            "q": query,
            "genre": selected_genre,
            "platform": selected_platform,
            "sort": sort,
        },
    }
    return render(request, "core/browse.html", context)


def game_detail(request, slug):
    game = get_object_or_404(
        Game.objects.prefetch_related("genres", "platforms", "gallery", "reviews__user"),
        slug=slug,
    )
    review_form = ReviewForm()

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect(f"{'/login/'}?next={request.path}")
        review_form = ReviewForm(request.POST)
        if review_form.is_valid():
            Review.objects.update_or_create(
                game=game,
                user=request.user,
                defaults=review_form.cleaned_data,
            )
            messages.success(request, "Your review has been published.")
            return redirect(game.get_absolute_url())

    related_games = (
        Game.objects.filter(genres__in=game.genres.all())
        .exclude(pk=game.pk)
        .distinct()[:3]
    )
    in_wishlist = (
        request.user.is_authenticated
        and Wishlist.objects.filter(user=request.user, game=game).exists()
    )

    return render(
        request,
        "core/game_detail.html",
        {
            "game": game,
            "related_games": related_games,
            "review_form": review_form,
            "in_wishlist": in_wishlist,
        },
    )


@login_required
def wishlist(request):
    items = Wishlist.objects.filter(user=request.user).select_related("game")
    return render(request, "core/wishlist.html", {"items": items})


@login_required
def dashboard(request):
    items = Wishlist.objects.filter(user=request.user).select_related("game")[:4]
    reviews = Review.objects.filter(user=request.user).select_related("game")[:4]
    bookings = GameBooking.objects.filter(user=request.user).select_related("station", "game")[:10]
    food_orders = FoodOrder.objects.filter(user=request.user).prefetch_related("items__food_item")[:10]
    return render(
        request,
        "core/dashboard.html",
        {
            "items": items,
            "reviews": reviews,
            "bookings": bookings,
            "food_orders": food_orders,
        },
    )


def signup(request):
    form = UserCreationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Welcome to GameZone.")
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
    return redirect(request.POST.get("next") or game.get_absolute_url())


@login_required
def book_station(request):
    stations = GamingStation.objects.filter(is_available=True)
    games = Game.objects.all()
    
    if request.method == "POST":
        station_id = request.POST.get("station")
        game_id = request.POST.get("game")
        booking_date_str = request.POST.get("booking_date")
        start_time_str = request.POST.get("start_time")
        duration_hours_str = request.POST.get("duration_hours", "1")
        
        if not station_id or not booking_date_str or not start_time_str:
            messages.error(request, "Please fill in all required fields.")
            return redirect("book-station")
            
        try:
            station = GamingStation.objects.get(id=station_id)
            duration_hours = int(duration_hours_str)
            booking_date = datetime.datetime.strptime(booking_date_str, "%Y-%m-%d").date()
            start_time = datetime.datetime.strptime(start_time_str, "%H:%M").time()
            
            start_dt = datetime.datetime.combine(booking_date, start_time)
            end_dt = start_dt + datetime.timedelta(hours=duration_hours)
            
            existing_bookings = GameBooking.objects.filter(
                station=station,
                booking_date=booking_date,
                status="CONFIRMED"
            )
            
            overlap = False
            for b in existing_bookings:
                b_start = datetime.datetime.combine(b.booking_date, b.start_time)
                b_end = b_start + datetime.timedelta(hours=b.duration_hours)
                if (start_dt < b_end) and (end_dt > b_start):
                    overlap = True
                    break
            
            if overlap:
                messages.error(request, f"Sorry, {station.name} is already booked during that time slot.")
                return render(request, "core/book_station.html", {
                    "stations": stations,
                    "games": games,
                    "selected_station": int(station_id),
                    "booking_date": booking_date_str,
                    "start_time": start_time_str,
                    "duration_hours": duration_hours_str
                })
            
            total_price = station.price_per_hour * duration_hours
            game = Game.objects.get(id=game_id) if game_id else None
            
            GameBooking.objects.create(
                user=request.user,
                station=station,
                game=game,
                booking_date=booking_date,
                start_time=start_time,
                duration_hours=duration_hours,
                total_price=total_price,
                status="CONFIRMED"
            )
            
            messages.success(request, f"Slot booked successfully for {station.name}! Total: Rs. {total_price:.2f}")
            return redirect("dashboard")
            
        except Exception as e:
            messages.error(request, f"An error occurred: {e}")
            return redirect("book-station")
            
    return render(request, "core/book_station.html", {
        "stations": stations,
        "games": games
    })


def cafeteria(request):
    food_items = FoodItem.objects.filter(is_available=True)
    selected_category = request.GET.get("category", "").strip()
    
    if selected_category:
        food_items = food_items.filter(category=selected_category)
        
    categories = [choice[0] for choice in FoodItem.CATEGORY_CHOICES]
    cart = request.session.get("cart", {})
    cart_total_items = sum(cart.values())
    
    return render(request, "core/cafeteria.html", {
        "food_items": food_items,
        "categories": categories,
        "selected_category": selected_category,
        "cart_total_items": cart_total_items
    })


@login_required
def cart_add(request, item_id):
    food_item = get_object_or_404(FoodItem, id=item_id, is_available=True)
    cart = request.session.get("cart", {})
    
    cart_id_str = str(item_id)
    cart[cart_id_str] = cart.get(cart_id_str, 0) + 1
    request.session["cart"] = cart
    request.session.modified = True
    
    messages.success(request, f"{food_item.name} added to your food order.")
    return redirect("cafeteria")


@login_required
def cart_remove(request, item_id):
    cart = request.session.get("cart", {})
    cart_id_str = str(item_id)
    
    if cart_id_str in cart:
        if cart[cart_id_str] > 1:
            cart[cart_id_str] -= 1
        else:
            del cart[cart_id_str]
        request.session["cart"] = cart
        request.session.modified = True
        messages.info(request, "Item updated in your food order.")
        
    return redirect("cart")


@login_required
def cart_view(request):
    cart = request.session.get("cart", {})
    cart_items = []
    total_price = 0.00
    
    for item_id_str, qty in cart.items():
        try:
            food_item = FoodItem.objects.get(id=int(item_id_str))
            item_total = float(food_item.price) * qty
            total_price += item_total
            cart_items.append({
                "food_item": food_item,
                "quantity": qty,
                "total_price": item_total
            })
        except FoodItem.DoesNotExist:
            continue
            
    return render(request, "core/cart.html", {
        "cart_items": cart_items,
        "total_price": total_price
    })


@login_required
def checkout(request):
    if request.method == "POST":
        table_or_station = request.POST.get("table_or_station", "").strip()
        cart = request.session.get("cart", {})
        
        if not table_or_station:
            messages.error(request, "Please enter your station name or table number.")
            return redirect("cart")
            
        if not cart:
            messages.error(request, "Your cafeteria cart is empty.")
            return redirect("cafeteria")
            
        try:
            order = FoodOrder.objects.create(
                user=request.user,
                status="PENDING",
                table_or_station=table_or_station,
                total_price=0.00
            )
            
            calculated_total = 0.00
            for item_id_str, qty in cart.items():
                food_item = FoodItem.objects.get(id=int(item_id_str))
                price = food_item.price
                calculated_total += float(price) * qty
                
                FoodOrderItem.objects.create(
                    order=order,
                    food_item=food_item,
                    quantity=qty,
                    price=price
                )
                
            order.total_price = calculated_total
            order.save()
            
            request.session["cart"] = {}
            request.session.modified = True
            
            messages.success(request, f"Cafeteria order placed successfully! Delivered to {table_or_station} shortly. Total: Rs. {calculated_total:.2f}")
            return redirect("dashboard")
            
        except Exception as e:
            messages.error(request, f"Failed to place order: {e}")
            return redirect("cart")
            
    return redirect("cart")
