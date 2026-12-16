from django.core.paginator import Paginator


def paginate_queryset(request, queryset, per_page=12):
    """Paginate any queryset/list cleanly and return (page_obj, elided_page_range)."""
    paginator = Paginator(queryset, per_page)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)
    page_range = paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1)
    return page_obj, page_range
