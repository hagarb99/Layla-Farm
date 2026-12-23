"""Dashboard Website Content (CMS) views gated strictly by `can_manage_cms`."""

from django.contrib import messages
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import get_language
from django.views.decorators.http import require_POST

from apps.core.models import CmsPage, PageSection, SectionItem, SiteSettings
from apps.core.pagination import paginate_queryset

from .decorators import module_permission_required
from .forms import CmsPageForm, PageSectionForm, SectionItemForm, SiteSettingsForm


def _is_arabic():
    return (get_language() or "en").startswith("ar")


@module_permission_required("can_manage_cms")
def cms_site_settings(request):
    """Edit global singleton SiteSettings (texts AR/EN, contact, social links)."""
    settings_obj = SiteSettings.get_solo()
    if request.method == "POST":
        form = SiteSettingsForm(request.POST, instance=settings_obj)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                "تم حفظ إعدادات الموقع بنجاح." if _is_arabic() else "Site settings updated successfully.",
            )
            return redirect("dashboard:cms_site_settings")
    else:
        form = SiteSettingsForm(instance=settings_obj)

    return render(
        request,
        "dashboard/cms/site_settings.html",
        {
            "form": form,
            "settings_obj": settings_obj,
            "pending_placeholders": settings_obj.detected_placeholder_fields(),
        },
    )


@module_permission_required("can_manage_cms")
def cms_page_list(request):
    """List CMS pages with search, visibility status, and placeholder flagging."""
    q = (request.GET.get("q") or "").strip()
    pages_qs = CmsPage.objects.prefetch_related(
        Prefetch("sections", queryset=PageSection.objects.prefetch_related("items"))
    ).order_by("display_order", "slug")

    if q:
        pages_qs = pages_qs.filter(
            Q(slug__icontains=q) | Q(title_en__icontains=q) | Q(title_ar__icontains=q)
        )

    page_rows = []
    for pg in pages_qs:
        sections_list = list(pg.sections.all())
        placeholder_count = (
            (1 if pg.has_pending_placeholders else 0)
            + sum(1 for sec in sections_list if sec.has_pending_placeholders)
            + sum(
                1
                for sec in sections_list
                for item in sec.items.all()
                if item.has_pending_placeholders
            )
        )
        page_rows.append(
            {
                "page": pg,
                "section_count": len(sections_list),
                "placeholder_count": placeholder_count,
            }
        )

    page_obj, pagination_query = paginate_queryset(request, page_rows, per_page=15)
    return render(
        request,
        "dashboard/cms/page_list.html",
        {
            "page_obj": page_obj,
            "pagination_query": pagination_query,
            "q": q,
            "site_settings": SiteSettings.get_solo(),
        },
    )


@module_permission_required("can_manage_cms")
def cms_page_create(request):
    """Create a new CMS page."""
    if request.method == "POST":
        form = CmsPageForm(request.POST, request.FILES)
        if form.is_valid():
            page = form.save()
            messages.success(
                request,
                "تم إنشاء الصفحة بنجاح." if _is_arabic() else "CMS page created successfully.",
            )
            return redirect("dashboard:cms_page_sections", pk=page.pk)
    else:
        form = CmsPageForm()

    return render(
        request,
        "dashboard/cms/page_form.html",
        {"form": form, "is_edit": False, "cms_page": None},
    )


@module_permission_required("can_manage_cms")
def cms_page_edit(request, pk):
    """Edit an existing CMS page."""
    cms_page = get_object_or_404(CmsPage, pk=pk)
    if request.method == "POST":
        form = CmsPageForm(request.POST, request.FILES, instance=cms_page)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                "تم تحديث الصفحة بنجاح." if _is_arabic() else "CMS page updated successfully.",
            )
            return redirect("dashboard:cms_page_list")
    else:
        form = CmsPageForm(instance=cms_page)

    return render(
        request,
        "dashboard/cms/page_form.html",
        {
            "form": form,
            "is_edit": True,
            "cms_page": cms_page,
            "pending_placeholders": cms_page.detected_placeholder_fields(),
        },
    )


@module_permission_required("can_manage_cms")
def cms_page_sections(request, pk):
    """Manage ordered sections and section items inside a CMS page."""
    cms_page = get_object_or_404(CmsPage, pk=pk)
    sections = list(
        cms_page.sections.prefetch_related(
            Prefetch("items", queryset=SectionItem.objects.order_by("display_order", "id"))
        ).order_by("display_order", "id")
    )
    return render(
        request,
        "dashboard/cms/section_list.html",
        {
            "cms_page": cms_page,
            "sections": sections,
        },
    )


@module_permission_required("can_manage_cms")
def cms_section_create(request, page_pk):
    """Add a new section to a CMS page."""
    cms_page = get_object_or_404(CmsPage, pk=page_pk)
    if request.method == "POST":
        form = PageSectionForm(request.POST, request.FILES, page=cms_page)
        if form.is_valid():
            section = form.save(commit=False)
            section.page = cms_page
            section.save()
            messages.success(
                request,
                "تمت إضافة القسم بنجاح." if _is_arabic() else "Section created successfully.",
            )
            return redirect("dashboard:cms_page_sections", pk=cms_page.pk)
    else:
        next_order = (cms_page.sections.order_by("-display_order").values_list("display_order", flat=True).first() or 0) + 1
        form = PageSectionForm(page=cms_page, initial={"display_order": next_order, "is_published": True})

    return render(
        request,
        "dashboard/cms/section_form.html",
        {"form": form, "cms_page": cms_page, "section": None, "is_edit": False},
    )


@module_permission_required("can_manage_cms")
def cms_section_edit(request, pk):
    """Edit an existing page section (texts AR/EN, images, YouTube/Vimeo link, order, visibility)."""
    section = get_object_or_404(PageSection.objects.select_related("page"), pk=pk)
    cms_page = section.page
    if request.method == "POST":
        form = PageSectionForm(request.POST, request.FILES, instance=section, page=cms_page)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                "تم تحديث القسم بنجاح." if _is_arabic() else "Section updated successfully.",
            )
            return redirect("dashboard:cms_page_sections", pk=cms_page.pk)
    else:
        form = PageSectionForm(instance=section, page=cms_page)

    return render(
        request,
        "dashboard/cms/section_form.html",
        {
            "form": form,
            "cms_page": cms_page,
            "section": section,
            "is_edit": True,
            "pending_placeholders": section.detected_placeholder_fields(),
        },
    )


@module_permission_required("can_manage_cms")
@require_POST
def cms_section_delete(request, pk):
    """Delete a page section via POST confirmation modal."""
    section = get_object_or_404(PageSection.objects.select_related("page"), pk=pk)
    page_pk = section.page_id
    section.delete()
    messages.success(
        request,
        "تم حذف القسم." if _is_arabic() else "Section deleted.",
    )
    return redirect("dashboard:cms_page_sections", pk=page_pk)


@module_permission_required("can_manage_cms")
def cms_item_create(request, section_pk):
    """Add a new child card/item inside a page section."""
    section = get_object_or_404(PageSection.objects.select_related("page"), pk=section_pk)
    if request.method == "POST":
        form = SectionItemForm(request.POST, request.FILES)
        if form.is_valid():
            item = form.save(commit=False)
            item.section = section
            item.save()
            messages.success(
                request,
                "تمت إضافة العنصر بنجاح." if _is_arabic() else "Section item created successfully.",
            )
            return redirect("dashboard:cms_page_sections", pk=section.page_id)
    else:
        next_order = (section.items.order_by("-display_order").values_list("display_order", flat=True).first() or 0) + 1
        form = SectionItemForm(initial={"display_order": next_order, "is_published": True})

    return render(
        request,
        "dashboard/cms/item_form.html",
        {"form": form, "section": section, "cms_page": section.page, "item": None, "is_edit": False},
    )


@module_permission_required("can_manage_cms")
def cms_item_edit(request, pk):
    """Edit an existing SectionItem card."""
    item = get_object_or_404(SectionItem.objects.select_related("section", "section__page"), pk=pk)
    section = item.section
    if request.method == "POST":
        form = SectionItemForm(request.POST, request.FILES, instance=item)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                "تم تحديث العنصر بنجاح." if _is_arabic() else "Section item updated successfully.",
            )
            return redirect("dashboard:cms_page_sections", pk=section.page_id)
    else:
        form = SectionItemForm(instance=item)

    return render(
        request,
        "dashboard/cms/item_form.html",
        {
            "form": form,
            "section": section,
            "cms_page": section.page,
            "item": item,
            "is_edit": True,
            "pending_placeholders": item.detected_placeholder_fields(),
        },
    )


@module_permission_required("can_manage_cms")
@require_POST
def cms_item_delete(request, pk):
    """Delete a SectionItem via POST confirmation modal."""
    item = get_object_or_404(SectionItem.objects.select_related("section"), pk=pk)
    page_pk = item.section.page_id
    item.delete()
    messages.success(
        request,
        "تم حذف العنصر." if _is_arabic() else "Section item deleted.",
    )
    return redirect("dashboard:cms_page_sections", pk=page_pk)
