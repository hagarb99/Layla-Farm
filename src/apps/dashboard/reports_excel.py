"""Excel (.xlsx) export builder for Layla Farm Store Reports."""

from decimal import Decimal
import io

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from apps.core.labels import ORDER_STATUS_LABELS, get_order_status_label

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

_TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="174416")
_SECTION_FONT = Font(name="Calibri", size=11, bold=True, color="174416")
_HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_BODY_FONT = Font(name="Calibri", size=11, bold=False, color="1B2A17")
_BOLD_BODY_FONT = Font(name="Calibri", size=11, bold=True, color="1B2A17")
_NOTE_FONT = Font(name="Calibri", size=10, bold=False, color="1B2A17")

_HEADER_FILL = PatternFill(start_color="174416", end_color="174416", fill_type="solid")
_NOTE_FILL = PatternFill(start_color="F3E6C7", end_color="F3E6C7", fill_type="solid")
_SUBTLE_FILL = PatternFill(start_color="FAF7F2", end_color="FAF7F2", fill_type="solid")

_THIN_SIDE = Side(border_style="thin", color="D5DEC9")
_CELL_BORDER = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE)

_CURRENCY_FORMAT = "#,##0.00"
_INT_FORMAT = "#,##0"


def needs_formula_quote_prefix(text):
    """Return True if a text string starts with spreadsheet formula trigger characters."""
    if not text:
        return False
    stripped = text.lstrip()
    return text[0] in _FORMULA_PREFIXES or (bool(stripped) and stripped[0] in _FORMULA_PREFIXES)


def _alignment(is_ar, *, horizontal=None, vertical="center", wrap_text=False):
    if horizontal is None:
        horizontal = "right" if is_ar else "left"
    return Alignment(horizontal=horizontal, vertical=vertical, wrap_text=wrap_text)


def set_safe_text_cell(cell, value, *, is_ar=False, font=None, fill=None, border=None, wrap_text=False, horizontal=None):
    """
    Store user-provided or static text strictly as a string cell (`t="s"` / `inlineStr`)
    with number_format="@", using Excel's quotePrefix metadata when starting with formula chars
    so no leading apostrophe is added to the displayed text and formulas can never execute.
    """
    text = "" if value is None else str(value)
    cell.value = text
    cell.data_type = "s"
    cell.number_format = "@"
    if needs_formula_quote_prefix(text):
        cell.quotePrefix = True
    cell.font = font or _BODY_FONT
    if fill is not None:
        cell.fill = fill
    if border is not None:
        cell.border = border
    cell.alignment = _alignment(is_ar, horizontal=horizontal, wrap_text=wrap_text)
    return cell


def set_numeric_cell(cell, value, *, is_currency=False, is_ar=False, font=None, border=None):
    """Write an int or Decimal as a genuine Excel numeric cell."""
    if isinstance(value, Decimal):
        numeric_val = float(value)
        is_currency = True
    elif isinstance(value, float):
        numeric_val = value
    else:
        numeric_val = int(value or 0)

    cell.value = numeric_val
    cell.number_format = _CURRENCY_FORMAT if is_currency else _INT_FORMAT
    cell.font = font or _BODY_FONT
    if border is not None:
        cell.border = border
    cell.alignment = _alignment(is_ar, horizontal="left" if is_ar else "right")
    return cell


def _style_sheet_direction(ws, *, is_ar):
    ws.views.sheetView[0].rightToLeft = bool(is_ar)
    ws.views.sheetView[0].showGridLines = True


def _add_banner(ws, *, title, period_line, note_line, col_span, is_ar):
    last_col = get_column_letter(col_span)
    ws.merge_cells(f"A1:{last_col}1")
    c1 = ws["A1"]
    set_safe_text_cell(c1, title, is_ar=is_ar, font=_TITLE_FONT, wrap_text=True)
    ws.row_dimensions[1].height = 26

    ws.merge_cells(f"A2:{last_col}2")
    c2 = ws["A2"]
    set_safe_text_cell(c2, period_line, is_ar=is_ar, font=_BOLD_BODY_FONT, fill=_SUBTLE_FILL, wrap_text=True)
    ws.row_dimensions[2].height = 22

    ws.merge_cells(f"A3:{last_col}3")
    c3 = ws["A3"]
    set_safe_text_cell(c3, note_line, is_ar=is_ar, font=_NOTE_FONT, fill=_NOTE_FILL, wrap_text=True)
    ws.row_dimensions[3].height = 38


def _write_table_headers(ws, row_idx, headers, *, is_ar):
    ws.row_dimensions[row_idx].height = 26
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=row_idx, column=col_idx)
        set_safe_text_cell(
            cell,
            header,
            is_ar=is_ar,
            font=_HEADER_FONT,
            fill=_HEADER_FILL,
            border=_CELL_BORDER,
            wrap_text=True,
        )


def _apply_readable_column_widths(ws, *, start_row=4, min_widths=None):
    """Auto-size columns from table headers and data rows (skipping wide merged banners)."""
    min_widths = min_widths or {}
    merged_coords = set()
    for rng in ws.merged_cells.ranges:
        for r in range(rng.min_row, rng.max_row + 1):
            for c in range(rng.min_col, rng.max_col + 1):
                merged_coords.add((r, c))

    max_col = ws.max_column or 1
    max_row = ws.max_row or 1
    for col_idx in range(1, max_col + 1):
        longest = min_widths.get(col_idx, 12)
        for row_idx in range(start_row, max_row + 1):
            if (row_idx, col_idx) in merged_coords:
                continue
            cell = ws.cell(row=row_idx, column=col_idx)
            val = cell.value
            if val is None:
                continue
            if isinstance(val, (int, float)):
                length = len(f"{val:,.2f}") if cell.number_format == _CURRENCY_FORMAT else len(f"{val:,}")
            else:
                length = max((len(line) for line in str(val).splitlines()), default=0)
            if length > longest:
                longest = length
        ws.column_dimensions[get_column_letter(col_idx)].width = max(12, min(longest + 5, 48))


def build_store_report_workbook(report, *, is_ar=False):
    """
    Build a bilingual (.xlsx) workbook from build_store_report() output with 4 sheets:
    Summary, Top Products, Top Customers, and Stock.
    """
    wb = openpyxl.Workbook()
    period = report["period"]
    summary = report["summary"]
    stock = report["stock"]
    lang_code = "ar" if is_ar else "en"

    period_label = period.label_ar if is_ar else period.label_en
    mode_label = (
        ("شهري" if period.mode == "monthly" else "يومي")
        if is_ar
        else ("Monthly" if period.mode == "monthly" else "Daily")
    )
    period_line = (
        f"نوع التقرير: {mode_label} | الفترة: {period_label} | المنطقة الزمنية: Africa/Cairo"
        if is_ar
        else f"View: {mode_label} | Period: {period_label} | Timezone: Africa/Cairo"
    )
    full_note = (
        "ملاحظة: أعداد الطلبات وترتيب أكثر المنتجات والعملاء تُحسب حسب تاريخ إنشاء الطلب (created_at)، "
        "وتُستثنى الطلبات الملغاة من قوائم الأكثر طلبًا. الإيرادات والمبالغ المدفوعة تُحسب حسب تاريخ التسليم الفعلي (delivered_at) للطلبات المسلمة فقط. "
        "ورقة المخزون تعرض المخزون الحالي الآن ولا تتأثر بفلتر التاريخ."
        if is_ar
        else "Note: Order counts and Top Products / Top Customers order counts are calculated by order date (created_at); "
        "top rankings exclude Cancelled orders. Delivered Revenue and Customer Paid amounts are calculated by delivery date (delivered_at, Delivered orders only). "
        "The Stock sheet shows current live inventory and is unaffected by the date filter."
    )

    # ------------------------------------------------------------------
    # Sheet 1: Summary / الملخص
    # ------------------------------------------------------------------
    ws_summary = wb.active
    ws_summary.title = "الملخص" if is_ar else "Summary"
    _style_sheet_direction(ws_summary, is_ar=is_ar)
    _add_banner(
        ws_summary,
        title="مزرعة ليلى — تقرير المتجر" if is_ar else "Layla Farm — Store Report",
        period_line=period_line,
        note_line=full_note,
        col_span=3,
        is_ar=is_ar,
    )

    # KPI table (Row 5)
    _write_table_headers(
        ws_summary,
        5,
        ["المؤشر", "القيمة", "مرجع الحساب"] if is_ar else ["Metric", "Value", "Calculation Basis"],
        is_ar=is_ar,
    )
    kpi_rows = [
        (
            "الإيرادات المسلمة (ج.م)" if is_ar else "Delivered Revenue (EGP)",
            summary["revenue_total"],
            True,
            "الطلبات المسلمة فقط حسب تاريخ التسليم" if is_ar else "Delivered orders by delivery date",
        ),
        (
            "عدد الطلبات المسلمة (الإيرادات)" if is_ar else "Delivered Orders (Revenue Count)",
            summary["delivered_revenue_count"],
            False,
            "حسب تاريخ التسليم" if is_ar else "By delivery date",
        ),
        (
            "إجمالي الطلبات" if is_ar else "Total Orders",
            summary["total_orders"],
            False,
            "حسب تاريخ إنشاء الطلب" if is_ar else "By order date",
        ),
        (
            "منتجات نافذة الكمية" if is_ar else "Out-of-Stock Products",
            stock["out_of_stock_count"],
            False,
            "المخزون الحالي (لا يتأثر بالتاريخ)" if is_ar else "Current live stock (ignores date)",
        ),
        (
            f"منتجات منخفضة المخزون (≤ {report['low_stock_threshold']})"
            if is_ar
            else f"Low-Stock Products (<= {report['low_stock_threshold']})",
            stock["low_stock_count"],
            False,
            "المخزون الحالي (لا يتأثر بالتاريخ)" if is_ar else "Current live stock (ignores date)",
        ),
        (
            "حد تنبيه المخزون المنخفض" if is_ar else "Low-Stock Threshold",
            report["low_stock_threshold"],
            False,
            "الإعداد النشط للتصفية" if is_ar else "Active filter threshold",
        ),
    ]
    r_idx = 6
    for label, val, is_curr, basis in kpi_rows:
        set_safe_text_cell(ws_summary.cell(r_idx, 1), label, is_ar=is_ar, font=_BOLD_BODY_FONT, border=_CELL_BORDER)
        set_numeric_cell(ws_summary.cell(r_idx, 2), val, is_currency=is_curr, is_ar=is_ar, font=_BOLD_BODY_FONT, border=_CELL_BORDER)
        set_safe_text_cell(ws_summary.cell(r_idx, 3), basis, is_ar=is_ar, font=_NOTE_FONT, border=_CELL_BORDER)
        r_idx += 1

    r_idx += 1
    ws_summary.merge_cells(start_row=r_idx, start_column=1, end_row=r_idx, end_column=3)
    set_safe_text_cell(
        ws_summary.cell(r_idx, 1),
        "توزيع الطلبات حسب الحالة (حسب تاريخ إنشاء الطلب)"
        if is_ar
        else "Orders by Status (calculated by order date)",
        is_ar=is_ar,
        font=_SECTION_FONT,
    )
    r_idx += 1
    _write_table_headers(
        ws_summary,
        r_idx,
        ["الحالة", "الرمز", "عدد الطلبات (بتاريخ الطلب)"] if is_ar else ["Status", "Code", "Orders Count (by order date)"],
        is_ar=is_ar,
    )
    r_idx += 1
    for code in ORDER_STATUS_LABELS:
        set_safe_text_cell(
            ws_summary.cell(r_idx, 1),
            get_order_status_label(code, lang=lang_code),
            is_ar=is_ar,
            font=_BOLD_BODY_FONT,
            border=_CELL_BORDER,
        )
        set_safe_text_cell(ws_summary.cell(r_idx, 2), code, is_ar=is_ar, border=_CELL_BORDER)
        set_numeric_cell(
            ws_summary.cell(r_idx, 3),
            summary["status_counts"].get(code, 0),
            is_ar=is_ar,
            border=_CELL_BORDER,
        )
        r_idx += 1
    _apply_readable_column_widths(ws_summary, start_row=5, min_widths={1: 30, 2: 18, 3: 34})

    # ------------------------------------------------------------------
    # Sheet 2: Top Products / أكثر المنتجات
    # ------------------------------------------------------------------
    ws_products = wb.create_sheet(title="أكثر المنتجات" if is_ar else "Top Products")
    _style_sheet_direction(ws_products, is_ar=is_ar)
    _add_banner(
        ws_products,
        title="أكثر المنتجات طلبًا" if is_ar else "Top Products",
        period_line=period_line,
        note_line=(
            "مرتبة حسب عدد الطلبات (حسب تاريخ إنشاء الطلب · تُستثنى الطلبات الملغاة)."
            if is_ar
            else "Ranked by order count (by order date / created_at · excludes Cancelled orders)."
        ),
        col_span=6,
        is_ar=is_ar,
    )
    _write_table_headers(
        ws_products,
        5,
        ["#", "المنتج", "الوحدة", "عدد الطلبات", "الكمية", "القيمة (ج.م)"]
        if is_ar
        else ["#", "Product", "Unit", "Orders", "Quantity", "Amount (EGP)"],
        is_ar=is_ar,
    )
    if report["top_products"]:
        for idx, item in enumerate(report["top_products"], start=1):
            row_no = 5 + idx
            prod_name = (item["name_ar"] or item["name_en"]) if is_ar else item["name_en"]
            unit_label = (item["unit_ar"] or item["unit_en"]) if is_ar else item["unit_en"]
            set_numeric_cell(ws_products.cell(row_no, 1), idx, is_ar=is_ar, border=_CELL_BORDER)
            set_safe_text_cell(ws_products.cell(row_no, 2), prod_name, is_ar=is_ar, font=_BOLD_BODY_FONT, border=_CELL_BORDER)
            set_safe_text_cell(ws_products.cell(row_no, 3), unit_label, is_ar=is_ar, border=_CELL_BORDER)
            set_numeric_cell(ws_products.cell(row_no, 4), item["order_count"], is_ar=is_ar, font=_BOLD_BODY_FONT, border=_CELL_BORDER)
            set_numeric_cell(ws_products.cell(row_no, 5), item["total_quantity"], is_ar=is_ar, border=_CELL_BORDER)
            set_numeric_cell(ws_products.cell(row_no, 6), item["total_amount"], is_currency=True, is_ar=is_ar, font=_BOLD_BODY_FONT, border=_CELL_BORDER)
    else:
        ws_products.merge_cells("A6:F6")
        set_safe_text_cell(
            ws_products["A6"],
            "لا توجد منتجات مطلوبة في هذه الفترة." if is_ar else "No product orders in this period.",
            is_ar=is_ar,
            horizontal="center",
            border=_CELL_BORDER,
        )
    _apply_readable_column_widths(ws_products, start_row=5, min_widths={1: 8, 2: 28, 3: 14, 4: 14, 5: 14, 6: 18})

    # ------------------------------------------------------------------
    # Sheet 3: Top Customers / أكثر العملاء
    # ------------------------------------------------------------------
    ws_customers = wb.create_sheet(title="أكثر العملاء" if is_ar else "Top Customers")
    _style_sheet_direction(ws_customers, is_ar=is_ar)
    _add_banner(
        ws_customers,
        title="أكثر العملاء طلبًا (شامل الضيوف)" if is_ar else "Top Customers (Including Guests)",
        period_line=period_line,
        note_line=(
            "مجمعة حسب رقم الهاتف الموحّد · عدد الطلبات بتاريخ الإنشاء (بدون الملغاة) · المبلغ المدفوع من الطلبات المسلمة حسب تاريخ التسليم."
            if is_ar
            else "Grouped by normalized phone · Order count by order date (excludes Cancelled) · Paid amount from Delivered orders by delivery date."
        ),
        col_span=6,
        is_ar=is_ar,
    )
    _write_table_headers(
        ws_customers,
        5,
        ["#", "العميل", "الهاتف الموحّد", "النوع", "عدد الطلبات", "المدفوع (المسلمة · ج.م)"]
        if is_ar
        else ["#", "Customer", "Normalized Phone", "Type", "Orders", "Paid (Delivered, EGP)"],
        is_ar=is_ar,
    )
    if report["top_customers"]:
        for idx, cust in enumerate(report["top_customers"], start=1):
            row_no = 5 + idx
            cust_type = (
                ("عميل مسجل" if cust["is_registered"] else "ضيف")
                if is_ar
                else ("Registered" if cust["is_registered"] else "Guest")
            )
            set_numeric_cell(ws_customers.cell(row_no, 1), idx, is_ar=is_ar, border=_CELL_BORDER)
            set_safe_text_cell(ws_customers.cell(row_no, 2), cust["display_name"], is_ar=is_ar, font=_BOLD_BODY_FONT, border=_CELL_BORDER)
            set_safe_text_cell(
                ws_customers.cell(row_no, 3),
                cust["normalized_phone"],
                is_ar=is_ar,
                horizontal="left",
                border=_CELL_BORDER,
            )
            set_safe_text_cell(ws_customers.cell(row_no, 4), cust_type, is_ar=is_ar, border=_CELL_BORDER)
            set_numeric_cell(ws_customers.cell(row_no, 5), cust["orders_count"], is_ar=is_ar, font=_BOLD_BODY_FONT, border=_CELL_BORDER)
            set_numeric_cell(ws_customers.cell(row_no, 6), cust["paid_amount"], is_currency=True, is_ar=is_ar, font=_BOLD_BODY_FONT, border=_CELL_BORDER)
    else:
        ws_customers.merge_cells("A6:F6")
        set_safe_text_cell(
            ws_customers["A6"],
            "لا توجد طلبات عملاء في هذه الفترة." if is_ar else "No customer or guest orders in this period.",
            is_ar=is_ar,
            horizontal="center",
            border=_CELL_BORDER,
        )
    _apply_readable_column_widths(ws_customers, start_row=5, min_widths={1: 8, 2: 26, 3: 20, 4: 14, 5: 14, 6: 24})

    # ------------------------------------------------------------------
    # Sheet 4: Stock / المخزون
    # ------------------------------------------------------------------
    ws_stock = wb.create_sheet(title="المخزون" if is_ar else "Stock")
    _style_sheet_direction(ws_stock, is_ar=is_ar)
    _add_banner(
        ws_stock,
        title="مستويات المخزون الحالي وتنبيهات النفاد" if is_ar else "Current Stock Levels & Low-Stock Alerts",
        period_line=(
            f"لقطة حية للمخزون الحالي | حد تنبيه المخزون المنخفض: ≤ {report['low_stock_threshold']}"
            if is_ar
            else f"Live Inventory Snapshot | Low-Stock Threshold: <= {report['low_stock_threshold']}"
        ),
        note_line=(
            "يعرض هذا الجدول المخزون الحالي الآن ولا يتأثر بفلتر التاريخ."
            if is_ar
            else "Current stock snapshot — unaffected by the date filter."
        ),
        col_span=8,
        is_ar=is_ar,
    )
    _write_table_headers(
        ws_stock,
        5,
        ["المنتج", "SKU", "القسم", "الوحدة", "السعر (ج.م)", "المخزون الحالي", "حالة التنبيه", "حالة الظهور"]
        if is_ar
        else ["Product", "SKU", "Category", "Unit", "Price (EGP)", "Current Stock", "Alert Status", "Catalog Status"],
        is_ar=is_ar,
    )
    if stock["all_products"]:
        for idx, prod in enumerate(stock["all_products"], start=1):
            row_no = 5 + idx
            prod_name = (prod["name_ar"] or prod["name_en"]) if is_ar else prod["name_en"]
            cat_name = (prod["category_ar"] or prod["category_en"]) if is_ar else prod["category_en"]
            unit_label = (prod["unit_ar"] or prod["unit_en"]) if is_ar else prod["unit_en"]

            if prod["alert_level"] == "out_of_stock":
                alert_label = "نفذت الكمية" if is_ar else "Out of Stock"
            elif prod["alert_level"] == "low_stock":
                alert_label = "مخزون منخفض" if is_ar else "Low Stock"
            else:
                alert_label = "متوفر" if is_ar else "In Stock"

            catalog_label = (
                ("نشط" if prod["is_active"] else "غير نشط")
                if is_ar
                else ("Active" if prod["is_active"] else "Inactive")
            )

            set_safe_text_cell(ws_stock.cell(row_no, 1), prod_name, is_ar=is_ar, font=_BOLD_BODY_FONT, border=_CELL_BORDER)
            set_safe_text_cell(ws_stock.cell(row_no, 2), prod["sku"] or "-", is_ar=is_ar, border=_CELL_BORDER)
            set_safe_text_cell(ws_stock.cell(row_no, 3), cat_name, is_ar=is_ar, border=_CELL_BORDER)
            set_safe_text_cell(ws_stock.cell(row_no, 4), unit_label, is_ar=is_ar, border=_CELL_BORDER)
            set_numeric_cell(ws_stock.cell(row_no, 5), prod["price"], is_currency=True, is_ar=is_ar, border=_CELL_BORDER)
            set_numeric_cell(ws_stock.cell(row_no, 6), prod["stock_quantity"], is_ar=is_ar, font=_BOLD_BODY_FONT, border=_CELL_BORDER)
            set_safe_text_cell(ws_stock.cell(row_no, 7), alert_label, is_ar=is_ar, border=_CELL_BORDER)
            set_safe_text_cell(ws_stock.cell(row_no, 8), catalog_label, is_ar=is_ar, border=_CELL_BORDER)
    else:
        ws_stock.merge_cells("A6:H6")
        set_safe_text_cell(
            ws_stock["A6"],
            "لا توجد منتجات مسجلة في الكتالوج بعد." if is_ar else "No catalog products available yet.",
            is_ar=is_ar,
            horizontal="center",
            border=_CELL_BORDER,
        )
    _apply_readable_column_widths(
        ws_stock,
        start_row=5,
        min_widths={1: 28, 2: 14, 3: 18, 4: 12, 5: 15, 6: 16, 7: 16, 8: 16},
    )

    return wb


def workbook_to_bytes(wb):
    """Serialize an openpyxl Workbook into .xlsx bytes."""
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
