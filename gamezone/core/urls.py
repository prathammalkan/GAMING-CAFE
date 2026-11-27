from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("health/", views.health_check, name="health"),
    path("browse/", views.browse_games, name="browse"),
    path("games/<slug:slug>/", views.game_detail, name="game-detail"),
    path("games/<slug:slug>/wishlist/", views.toggle_wishlist, name="toggle-wishlist"),
    path("games/<slug:slug>/review/delete/", views.delete_review, name="delete-review"),
    path("wishlist/", views.wishlist, name="wishlist"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("signup/", views.signup, name="signup"),
    path("book/", views.book_station, name="book-station"),
    path("api/station-availability/", views.station_availability, name="station-availability"),
    path("bookings/<int:booking_id>/cancel/", views.cancel_booking, name="cancel-booking"),
    path("cafeteria/", views.cafeteria, name="cafeteria"),
    path("cart/", views.cart_view, name="cart"),
    path("cart/add/<int:item_id>/", views.cart_add, name="cart-add"),
    path("cart/remove/<int:item_id>/", views.cart_remove, name="cart-remove"),
    path("cart/clear/", views.cart_clear, name="cart-clear"),
    path("cart/checkout/", views.checkout, name="checkout"),
    path("orders/<int:order_id>/cancel/", views.cancel_order, name="cancel-order"),
]
