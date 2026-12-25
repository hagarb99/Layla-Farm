from decimal import Decimal

from django.db import transaction

from apps.catalog.models import Product

from .models import Order, OrderItem


class OrderDomainError(Exception):
    """Raised when order creation or status transition violates stock/business rules."""


@transaction.atomic
def create_cod_order(
    *,
    cart,
    customer_name,
    customer_phone,
    delivery_address,
    notes="",
    customer=None,
):
    """
    Create a Cash on Delivery order inside an atomic transaction.
    Locks products and deducts stock immediately to prevent overselling.
    """
    raw_items = cart.items()
    if not raw_items:
        raise OrderDomainError("Your cart is empty.")

    product_ids = [item["product"].pk for item in raw_items]
    locked_products = {
        p.pk: p
        for p in Product.objects.select_for_update()
        .select_related("category", "unit")
        .filter(pk__in=product_ids)
    }

    order_items_to_create = []
    total_amount = Decimal("0.00")

    for entry in raw_items:
        requested_qty = int(entry["quantity"])
        product = locked_products.get(entry["product"].pk)
        if not product or not product.is_active or not product.category.is_active:
            raise OrderDomainError(f"Product '{entry['product'].name_en}' is no longer available.")
        if product.is_coming_soon:
            raise OrderDomainError(f"Product '{product.name_en}' is coming soon and cannot be ordered yet.")
        if requested_qty < 1:
            raise OrderDomainError("Quantity must be at least 1.")
        if product.stock_quantity < requested_qty:
            raise OrderDomainError(
                f"Insufficient stock for '{product.name_en}'. Available: {product.stock_quantity}."
            )

        line_total = product.price * requested_qty
        total_amount += line_total

        product.stock_quantity -= requested_qty
        product.save(update_fields=["stock_quantity", "updated_at"])

        order_items_to_create.append(
            OrderItem(
                product=product,
                product_name_en=product.name_en,
                product_name_ar=product.name_ar,
                unit_label_en=product.unit.symbol_en,
                unit_label_ar=product.unit.symbol_ar,
                unit_price=product.price,
                quantity=requested_qty,
                line_total=line_total,
            )
        )

    linked_customer = (
        customer
        if (
            customer is not None
            and getattr(customer, "is_authenticated", False)
            and not getattr(customer, "is_staff", False)
            and not getattr(customer, "is_superuser", False)
        )
        else None
    )

    order = Order.objects.create(
        customer=linked_customer,
        customer_name=customer_name.strip(),
        customer_phone=customer_phone.strip(),
        delivery_address=delivery_address.strip(),
        notes=notes.strip(),
        payment_method=Order.PaymentMethod.COD,
        status=Order.Status.PENDING,
        total_amount=total_amount,
        stock_deducted=True,
    )

    for item in order_items_to_create:
        item.order = order
    OrderItem.objects.bulk_create(order_items_to_create)

    cart.clear()
    return order


@transaction.atomic
def update_order_status(*, order_id, new_status, admin_notes=None):
    """
    Update order status atomically:
    - Automatically restores stock when moving to Cancelled (only once).
    - Re-deducts stock (with availability check) if an order is restored from Cancelled.
    """
    order = Order.objects.select_for_update().get(pk=order_id)
    valid_statuses = {choice[0] for choice in Order.Status.choices}
    if new_status not in valid_statuses:
        raise OrderDomainError("Invalid order status.")

    order_items = list(order.items.select_related("product"))
    product_ids = [item.product_id for item in order_items if item.product_id is not None]
    locked_products = {
        p.pk: p for p in Product.objects.select_for_update().filter(pk__in=product_ids)
    }

    if new_status == Order.Status.CANCELLED and order.stock_deducted:
        for item in order_items:
            if item.product_id and item.product_id in locked_products:
                product = locked_products[item.product_id]
                product.stock_quantity += item.quantity
                product.save(update_fields=["stock_quantity", "updated_at"])
        order.stock_deducted = False

    elif new_status != Order.Status.CANCELLED and not order.stock_deducted:
        for item in order_items:
            if not item.product_id or item.product_id not in locked_products:
                raise OrderDomainError(
                    f"Cannot reopen order: '{item.product_name_en}' no longer exists in catalog."
                )
            product = locked_products[item.product_id]
            if product.stock_quantity < item.quantity:
                raise OrderDomainError(
                    f"Insufficient stock to reactivate order for '{product.name_en}'."
                )
        for item in order_items:
            product = locked_products[item.product_id]
            product.stock_quantity -= item.quantity
            product.save(update_fields=["stock_quantity", "updated_at"])
        order.stock_deducted = True

    order.status = new_status
    if admin_notes is not None:
        order.admin_notes = admin_notes.strip()
    order.save(
        update_fields=["status", "stock_deducted", "admin_notes", "delivered_at", "updated_at"]
    )
    return order
