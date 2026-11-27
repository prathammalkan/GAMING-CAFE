def cart_context(request):
    """Expose sanitized cafeteria cart item count across all templates."""
    cart = request.session.get("cart", {})
    if not isinstance(cart, dict):
        return {"cart_total_items": 0}
    total = 0
    for qty in cart.values():
        if isinstance(qty, int) and qty > 0:
            total += qty
    return {"cart_total_items": total}
