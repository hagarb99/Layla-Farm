from django.db.models import Q
from django.shortcuts import get_object_or_404, render

from apps.core.pagination import paginate_queryset

from .models import Category, Product


def product_list(request):
    """Display active storefront products with category filtering, search, and pagination."""
    categories = Category.objects.filter(is_active=True)
    products = Product.objects.select_related("category", "unit").filter(
        is_active=True,
        category__is_active=True,
    )

    selected_category_slug = request.GET.get("category", "").strip()
    search_query = request.GET.get("q", "").strip()
    in_stock_only = request.GET.get("available") == "1"

    selected_category = None
    if selected_category_slug:
        selected_category = get_object_or_404(Category, slug=selected_category_slug, is_active=True)
        products = products.filter(category=selected_category)

    if search_query:
        products = products.filter(
            Q(name_en__icontains=search_query)
            | Q(name_ar__icontains=search_query)
            | Q(description_en__icontains=search_query)
            | Q(description_ar__icontains=search_query)
        )

    if in_stock_only:
        products = products.filter(stock_quantity__gt=0, is_coming_soon=False)

    page_obj, page_range = paginate_queryset(request, products, per_page=12)

    context = {
        "categories": categories,
        "products": page_obj,
        "page_obj": page_obj,
        "page_range": page_range,
        "selected_category": selected_category,
        "search_query": search_query,
        "in_stock_only": in_stock_only,
    }
    return render(request, "public/shop.html", context)


def product_detail(request, slug):
    """Display full bilingual product details and stock-based Add to Cart form."""
    product = get_object_or_404(
        Product.objects.select_related("category", "unit"),
        slug=slug,
        is_active=True,
        category__is_active=True,
    )
    related_products = (
        Product.objects.select_related("category", "unit")
        .filter(category=product.category, is_active=True)
        .exclude(pk=product.pk)[:4]
    )
    return render(
        request,
        "public/product_detail.html",
        {
            "product": product,
            "related_products": related_products,
        },
    )
