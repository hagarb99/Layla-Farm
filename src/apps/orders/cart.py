from decimal import Decimal

from apps.catalog.models import Product

CART_SESSION_KEY = "cart"


class SessionCart:
    """Session-backed shopping cart with no minimum quantity and live stock clamping."""

    def __init__(self, request):
        self.session = request.session
        cart = self.session.get(CART_SESSION_KEY)
        if not isinstance(cart, dict):
            cart = {}
            self.session[CART_SESSION_KEY] = cart
        self.cart = cart

    def save(self):
        self.session[CART_SESSION_KEY] = self.cart
        self.session.modified = True

    def add(self, product, quantity=1):
        """Add quantity of product to cart without exceeding available stock."""
        if not product.is_available:
            return False, 0

        key = str(product.pk)
        current_qty = int(self.cart.get(key, {}).get("quantity", 0))
        desired_qty = max(1, int(quantity))
        new_qty = min(current_qty + desired_qty, product.stock_quantity)
        self.cart[key] = {"quantity": new_qty}
        self.save()
        return True, new_qty

    def update(self, product, quantity):
        """Set exact quantity for a product; remove if quantity <= 0."""
        key = str(product.pk)
        qty = int(quantity)
        if qty <= 0:
            self.remove(product.pk)
            return 0
        if not product.is_available:
            self.remove(product.pk)
            return 0
        clamped_qty = min(qty, product.stock_quantity)
        self.cart[key] = {"quantity": clamped_qty}
        self.save()
        return clamped_qty

    def remove(self, product_id):
        key = str(product_id)
        if key in self.cart:
            del self.cart[key]
            self.save()

    def clear(self):
        self.session[CART_SESSION_KEY] = {}
        self.cart = {}
        self.session.modified = True

    def items(self):
        """Return resolved cart line items joined with live Product records."""
        if not self.cart:
            return []
        product_ids = [int(pid) for pid in self.cart.keys() if str(pid).isdigit()]
        products = Product.objects.select_related("category", "unit").in_bulk(product_ids)

        resolved = []
        stale_keys = []
        for pid_str, entry in self.cart.items():
            if not str(pid_str).isdigit():
                stale_keys.append(pid_str)
                continue
            product = products.get(int(pid_str))
            if not product or not product.is_active or not product.category.is_active:
                stale_keys.append(pid_str)
                continue
            qty = max(1, int(entry.get("quantity", 1)))
            exceeds_stock = qty > product.stock_quantity or product.stock_quantity == 0 or product.is_coming_soon
            line_total = product.price * qty
            resolved.append(
                {
                    "product": product,
                    "quantity": qty,
                    "unit_price": product.price,
                    "line_total": line_total,
                    "exceeds_stock": exceeds_stock,
                }
            )

        if stale_keys:
            for key in stale_keys:
                self.cart.pop(key, None)
            self.save()

        return resolved

    def total_quantity(self):
        return sum(int(entry.get("quantity", 0)) for entry in self.cart.values())

    def total_amount(self):
        return sum((item["line_total"] for item in self.items()), Decimal("0.00"))
