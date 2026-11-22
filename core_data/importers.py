import datetime
import hashlib
import html
import json
import re
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter
from decimal import Decimal
from html.parser import HTMLParser

from django.db import IntegrityError, transaction
from django.utils import timezone

from crm.source import batch_source_changes, note_studios
from .room_identity import resolve_room

from .models import (
    AttendanceRawRow,
    AttendanceVisit,
    AttendanceVisitVersion,
    Client,
    PaymentMethod,
    PricingOption,
    ReportImport,
    Room,
    SaleLine,
    SaleLineVersion,
    SaleRawRow,
    ScheduledClass,
    ServiceCategory,
    ServicePurchase,
    ServicePurchaseRawRow,
    ServicePurchaseMatchReview,
    ServicePurchaseVersion,
    StaffMember,
    Studio,
    TrainerAvailabilityRawRow,
)


SPREADSHEET_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
RELATIONSHIP_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

ATTENDANCE_REPORT_TYPE = "attendance_with_revenue"
SALES_REPORT_TYPE = "sales"
SALES_BY_SERVICE_REPORT_TYPE = "sales_by_service"
TRAINER_AVAILABILITY_REPORT_TYPE = "trainer_availability"
SUPPORTED_REPORT_TYPES = [
    ATTENDANCE_REPORT_TYPE,
    SALES_REPORT_TYPE,
    SALES_BY_SERVICE_REPORT_TYPE,
    TRAINER_AVAILABILITY_REPORT_TYPE,
]

TRAINER_AVAILABILITY_CLASS_NAMES = {
    "clases grupales de pilates",
    "pilates",
}

ATTENDANCE_REQUIRED_HEADERS = [
    "Fecha",
    "Día de la semana",
    "Tiempo",
    "ID del cliente",
    "Cliente",
    "Visita por categoría de servicio",
    "Tipo de Visita",
    "Tipo",
    "Opción de precio",
    "Fecha de Exp.",
    "Visitas Rest.",
    "Personal",
    "Ubicación de visita",
    "Ubicación de venta",
    "Personal pagado",
    "Cancelación tardíá",
    "No presentado",
    "Metodo de programación",
    "Método de pago",
    "Ingresos por visita",
    "Pago de categoría de servicio",
]

SALES_REQUIRED_HEADERS = [
    "Fecha de Venta",
    "ID del Cliente",
    "Cliente",
    "No. de Venta",
    "Nombre del artículo",
    "Notas de Venta",
    "Localidad",
    "Notas",
    "Color",
    "Tamaño",
    "Precio del artículo (excluyendo impuestos)",
    "Cantidad",
    "Sub-total (excluyendo impuestos)",
    "Descuento en %",
    "Cantidad de descuento",
    "Impuesto",
    "Total de artículos",
    "Total Pagado con Método de Pago",
    "Forma de Pago",
]

SALES_OPTIONAL_HEADERS = ["Computación #"]

SALES_BY_SERVICE_REQUIRED_HEADERS = [
    "Nombre",
    "ID del Cliente",
    "Cliente",
    "Categoría",
    "Teléfono particular",
    "Fecha de Venta",
    "Fecha de activación",
    "Días de activación de compensación",
    "Fecha de Expiración",
    "Cantidad total",
    "Equivalente en efectivo",
    "No equivalente de efectivo",
    "Cantidad",
]


def clean_value(value):
    return str(value if value is not None else "").replace("\xa0", " ").strip()


def normalize_name(value):
    return clean_value(value).casefold()


def display_name_part(value):
    raw = clean_value(value)
    if not raw:
        return ""
    small_words = {"de", "del", "de la", "la", "las", "los", "y", "da", "do", "dos"}
    words = []
    for word in raw.lower().split():
        words.append(word if word in small_words else word[:1].upper() + word[1:])
    return " ".join(words)


def split_client_name(mindbody_name):
    raw = clean_value(mindbody_name)
    if "," in raw:
        last_name, first_name = [part.strip() for part in raw.split(",", 1)]
        return display_name_part(first_name), display_name_part(last_name)
    parts = display_name_part(raw).split()
    if len(parts) <= 1:
        return display_name_part(raw), ""
    return " ".join(parts[:-1]), parts[-1]


def split_staff_name(mindbody_name):
    raw = clean_value(mindbody_name)
    if "," in raw:
        return split_client_name(raw)
    parts = display_name_part(raw).split()
    if len(parts) <= 1:
        return display_name_part(raw), ""
    return parts[0], " ".join(parts[1:])


def person_defaults(model, name, extra_defaults):
    if model not in (Client, StaffMember):
        return {"name": clean_value(name), **extra_defaults}

    first_name, last_name = split_client_name(name) if model is Client else split_staff_name(name)
    display_name = " ".join(part for part in (first_name, last_name) if part).strip() or display_name_part(name)
    return {
        "name": display_name,
        "first_name": first_name,
        "last_name": last_name,
        **extra_defaults,
    }


def parse_number(value):
    raw = clean_value(value)
    if raw in ("", "N/A", "---"):
        return None
    try:
        return float(raw)
    except ValueError:
        try:
            return float(raw.replace(".", "").replace(",", "."))
        except ValueError:
            return None


def parse_excel_date(value):
    number = parse_number(value)
    if number is None:
        return None
    try:
        return datetime.date(1899, 12, 30) + datetime.timedelta(days=number)
    except (OverflowError, ValueError):
        return None


SPANISH_MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}


def parse_spanish_long_date(value):
    raw = normalize_name(value)
    match = re.search(r"(\d{1,2}) de ([a-záéíóúñ]+) de (\d{4})", raw)
    if not match:
        return None
    month = SPANISH_MONTHS.get(match.group(2))
    if not month:
        return None
    return datetime.date(int(match.group(3)), month, int(match.group(1)))


def parse_mindbody_time(value):
    raw = clean_value(value).replace(".", "").casefold()
    match = re.search(r"(\d{1,2}):(\d{2})\s*([ap])?\s*m?", raw)
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2))
    period = match.group(3)
    if period == "p" and hour != 12:
        hour += 12
    if period == "a" and hour == 12:
        hour = 0
    try:
        return datetime.time(hour, minute)
    except ValueError:
        return None


def parse_mindbody_time_range(value):
    parts = clean_value(value).split("-")
    start = parse_mindbody_time(parts[0]) if parts else None
    end = parse_mindbody_time(parts[1]) if len(parts) > 1 else None
    return start, end


def parse_yes_no(value):
    raw = normalize_name(value)
    if raw in ("sí", "si", "yes", "true"):
        return True
    if raw in ("no", "false"):
        return False
    return None


def column_number(cell_ref):
    match = re.match(r"([A-Z]+)", cell_ref)
    number = 0
    for char in match.group(1):
        number = number * 26 + ord(char) - 64
    return number


def cell_value(cell, shared_strings):
    cell_type = cell.attrib.get("t")
    value = cell.find(SPREADSHEET_NS + "v")
    inline = cell.find(SPREADSHEET_NS + "is")

    if cell_type == "s" and value is not None:
        return shared_strings[int(value.text)]
    if cell_type == "inlineStr" and inline is not None:
        return "".join(text.text or "" for text in inline.iter(SPREADSHEET_NS + "t"))
    return value.text if value is not None else ""


def load_first_sheet_rows(uploaded_file):
    uploaded_file.seek(0)
    with zipfile.ZipFile(uploaded_file) as workbook_zip:
        shared_strings = []
        try:
            shared_root = ET.fromstring(workbook_zip.read("xl/sharedStrings.xml"))
            for item in shared_root.findall(SPREADSHEET_NS + "si"):
                shared_strings.append("".join(text.text or "" for text in item.iter(SPREADSHEET_NS + "t")))
        except KeyError:
            pass

        workbook = ET.fromstring(workbook_zip.read("xl/workbook.xml"))
        rels = ET.fromstring(workbook_zip.read("xl/_rels/workbook.xml.rels"))
        rel_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels}
        first_sheet = workbook.find(SPREADSHEET_NS + "sheets").findall(SPREADSHEET_NS + "sheet")[0]
        target = rel_map[first_sheet.attrib[RELATIONSHIP_NS + "id"]]
        if not target.startswith("worksheets/"):
            target = f"worksheets/{target.split('/')[-1]}"

        worksheet = ET.fromstring(workbook_zip.read(f"xl/{target}"))
        parsed_rows = []
        for row in worksheet.find(SPREADSHEET_NS + "sheetData").findall(SPREADSHEET_NS + "row"):
            row_values = {}
            for cell in row.findall(SPREADSHEET_NS + "c"):
                row_values[column_number(cell.attrib["r"])] = cell_value(cell, shared_strings)
            if row_values:
                parsed_rows.append((int(row.attrib.get("r", "0")), row_values))

        return first_sheet.attrib["name"], parsed_rows


def row_hash(payload):
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def hash_parts(parts):
    serialized = json.dumps([clean_value(part) for part in parts], ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def uploaded_file_hash(uploaded_file):
    uploaded_file.seek(0)
    digest = hashlib.sha256(uploaded_file.read()).hexdigest()
    uploaded_file.seek(0)
    return digest


def assign_occurrence_indexes(rows, base_key_builder):
    occurrence_counts = Counter()
    for row in rows:
        base_key = base_key_builder(row["payload"])
        occurrence_counts[base_key] += 1
        row["payload"]["_occurrence_index"] = occurrence_counts[base_key]
        row["hash"] = row_hash(row["payload"])
    return rows


def table_from_rows(parsed_rows):
    header_index = None
    for index, (_, row_values) in enumerate(parsed_rows):
        populated_cells = sum(bool(clean_value(value)) for value in row_values.values())
        if populated_cells >= 3:
            header_index = index
            break

    if header_index is None:
        return [], []

    max_column = max(parsed_rows[header_index][1].keys())
    headers = [clean_value(parsed_rows[header_index][1].get(index, "")) for index in range(1, max_column + 1)]
    data_rows = []
    for row_number, row_values in parsed_rows[header_index + 1:]:
        payload = {
            headers[index - 1] or f"col_{index}": row_values.get(index, "")
            for index in range(1, max_column + 1)
        }
        if any(clean_value(value) for value in payload.values()):
            data_rows.append({"row_number": row_number, "payload": payload})

    return headers, data_rows


def build_lookup_preview(site, data_rows):
    client_ids = {
        clean_value(row["payload"].get("ID del cliente"))
        for row in data_rows
        if clean_value(row["payload"].get("ID del cliente"))
    }
    studio_names = {
        clean_value(row["payload"].get(field))
        for row in data_rows
        for field in ("Ubicación de visita", "Ubicación de venta")
        if clean_value(row["payload"].get(field)) not in ("", "N/A")
    }
    staff_names = {
        clean_value(row["payload"].get("Personal"))
        for row in data_rows
        if clean_value(row["payload"].get("Personal")) not in ("", "N/A")
    }
    service_category_names = {
        clean_value(row["payload"].get(field))
        for row in data_rows
        for field in ("Visita por categoría de servicio", "Pago de categoría de servicio")
        if clean_value(row["payload"].get(field)) not in ("", "N/A")
    }
    pricing_option_names = {
        clean_value(row["payload"].get("Opción de precio"))
        for row in data_rows
        if clean_value(row["payload"].get("Opción de precio")) not in ("", "N/A")
    }
    payment_method_names = {
        clean_value(row["payload"].get("Método de pago"))
        for row in data_rows
        if clean_value(row["payload"].get("Método de pago")) not in ("", "N/A")
    }

    existing_client_ids = set(
        Client.objects.filter(site=site, mindbody_id__in=client_ids).values_list("mindbody_id", flat=True)
    )

    def existing_normalized(model, names):
        normalized_values = [name.casefold() for name in names]
        return set(
            model.objects.filter(site=site, normalized_name__in=normalized_values)
            .values_list("normalized_name", flat=True)
        )

    existing_studios = existing_normalized(Studio, studio_names)
    existing_staff = existing_normalized(StaffMember, staff_names)
    existing_categories = existing_normalized(ServiceCategory, service_category_names)
    existing_pricing_options = existing_normalized(PricingOption, pricing_option_names)
    existing_payment_methods = existing_normalized(PaymentMethod, payment_method_names)

    def new_names(names, existing):
        return sorted(name for name in names if name.casefold() not in existing)

    return {
        "clients": {
            "total": len(client_ids),
            "new": len(client_ids - existing_client_ids),
            "sample_new": sorted(client_ids - existing_client_ids)[:10],
        },
        "studios": {
            "total": len(studio_names),
            "new": len(new_names(studio_names, existing_studios)),
            "sample_new": new_names(studio_names, existing_studios)[:10],
        },
        "staff_members": {
            "total": len(staff_names),
            "new": len(new_names(staff_names, existing_staff)),
            "sample_new": new_names(staff_names, existing_staff)[:10],
        },
        "service_categories": {
            "total": len(service_category_names),
            "new": len(new_names(service_category_names, existing_categories)),
            "sample_new": new_names(service_category_names, existing_categories)[:10],
        },
        "pricing_options": {
            "total": len(pricing_option_names),
            "new": len(new_names(pricing_option_names, existing_pricing_options)),
            "sample_new": new_names(pricing_option_names, existing_pricing_options)[:10],
        },
        "payment_methods": {
            "total": len(payment_method_names),
            "new": len(new_names(payment_method_names, existing_payment_methods)),
            "sample_new": new_names(payment_method_names, existing_payment_methods)[:10],
        },
    }


def preview_attendance_report(uploaded_file, site):
    rows = preview_attendance_rows(uploaded_file)
    sheet_name = rows["sheet_name"]
    headers = rows["headers"]
    valid_rows = rows["valid_rows"]
    invalid_rows = rows["invalid_rows"]
    footer_rows = rows["footer_rows"]

    missing_headers = [header for header in ATTENDANCE_REQUIRED_HEADERS if header not in headers]
    extra_headers = [header for header in headers if header not in ATTENDANCE_REQUIRED_HEADERS]

    hash_counts = Counter(row["hash"] for row in valid_rows)
    duplicate_groups = sum(1 for count in hash_counts.values() if count > 1)
    duplicate_extra_rows = sum(count - 1 for count in hash_counts.values() if count > 1)

    date_values = [
        datetime.date.fromisoformat(row["payload"]["_visit_date"])
        for row in valid_rows
        if row["payload"].get("_visit_date")
    ]
    revenue_values = [row["payload"]["_revenue"] for row in valid_rows if row["payload"]["_revenue"] is not None]

    late_cancel_count = sum(row["payload"]["_late_cancel"] is True for row in valid_rows)
    no_show_count = sum(row["payload"]["_no_show"] is True for row in valid_rows)
    attended_count = sum(
        row["payload"]["_late_cancel"] is not True and row["payload"]["_no_show"] is not True
        for row in valid_rows
    )
    sample_fields = [
        "Fecha",
        "Tiempo",
        "ID del cliente",
        "Cliente",
        "Personal",
        "Ubicación de visita",
        "Tipo de Visita",
        "Opción de precio",
    ]

    return {
        "report_type": ATTENDANCE_REPORT_TYPE,
        "sheet_name": sheet_name,
        "headers": headers,
        "missing_headers": missing_headers,
        "extra_headers": extra_headers,
        "is_valid_schema": not missing_headers,
        "row_counts": {
            "raw_rows": len(valid_rows) + len(invalid_rows) + len(footer_rows),
            "data_rows": len(valid_rows) + len(invalid_rows),
            "footer_rows": len(footer_rows),
            "valid_rows": len(valid_rows),
            "invalid_rows": len(invalid_rows),
            "duplicate_groups": duplicate_groups,
            "duplicate_extra_rows": duplicate_extra_rows,
        },
        "date_range": {
            "from": min(date_values).isoformat() if date_values else None,
            "to": max(date_values).isoformat() if date_values else None,
        },
        "attendance": {
            "attended_inferred": attended_count,
            "late_cancel": late_cancel_count,
            "no_show": no_show_count,
        },
        "revenue": {
            "total": round(sum(revenue_values), 2),
            "zero_revenue_rows": sum(value == 0 for value in revenue_values),
        },
        "lookup_preview": build_lookup_preview(site, valid_rows),
        "data_quality": {
            "requires_review": duplicate_extra_rows > 0,
            "repeated_row_samples": repeated_row_samples(valid_rows, sample_fields),
            "natural_key_collision_samples": natural_key_collision_samples(
                valid_rows,
                lambda payload: attendance_natural_key(site, payload),
                sample_fields,
            ),
            "import_impact": current_record_impact(
                valid_rows,
                AttendanceVisit,
                lambda payload: attendance_natural_key(site, payload),
                current_hash_builder=current_attendance_hash,
                legacy_natural_key_builders=[
                    lambda payload: legacy_attendance_natural_key(site, payload),
                    lambda payload: legacy_attendance_occurrence_staff_natural_key(site, payload),
                    lambda payload: legacy_attendance_occurrence_natural_key(site, payload),
                    lambda payload: legacy_attendance_missing_occurrence_natural_key(site, payload),
                ],
            ),
        },
        "invalid_row_samples": invalid_rows[:10],
        "sample_rows": valid_rows[:5],
    }


def get_or_create_scoped(model, site, name, mindbody_id=None, **extra_defaults):
    cleaned_name = clean_value(name)
    if not cleaned_name or cleaned_name == "N/A":
        return None, False
    defaults = person_defaults(model, cleaned_name, extra_defaults)
    defaults["mindbody_name"] = cleaned_name
    defaults["normalized_name"] = normalize_name(defaults["name"])

    if mindbody_id:
        obj, created = model.objects.get_or_create(
            site=site,
            mindbody_id=clean_value(mindbody_id),
            defaults=defaults,
        )
        return obj, created

    obj = model.objects.filter(site=site, normalized_name=defaults["normalized_name"]).first()
    if obj:
        return obj, False

    return model.objects.create(
        site=site,
        **defaults,
    ), True


def get_or_create_scoped_cached(cache, model, site, name, mindbody_id=None, **extra_defaults):
    cleaned_name = clean_value(name)
    if not cleaned_name or cleaned_name == "N/A":
        return None, False

    cache_key = (
        model.__name__,
        site.id,
        clean_value(mindbody_id) if mindbody_id else "",
        normalize_name(cleaned_name),
        tuple(sorted((key, clean_value(value)) for key, value in extra_defaults.items())),
    )
    if cache_key in cache:
        return cache[cache_key], False

    obj, created = get_or_create_scoped(model, site, cleaned_name, mindbody_id=mindbody_id, **extra_defaults)
    cache[cache_key] = obj
    return obj, created


def parse_int(value):
    number = parse_number(value)
    if number is None:
        return None
    return int(number)


def money(value):
    return Decimal(str(value or 0)).quantize(Decimal("0.01"))


def decimal_string(value):
    return str(money(value))


def build_sales_lookup_preview(site, valid_rows):
    client_ids = {
        clean_value(row["payload"].get("ID del Cliente"))
        for row in valid_rows
        if clean_value(row["payload"].get("ID del Cliente"))
    }
    studio_names = {
        clean_value(row["payload"].get("Localidad"))
        for row in valid_rows
        if clean_value(row["payload"].get("Localidad")) not in ("", "N/A")
    }
    payment_method_names = {
        clean_value(row["payload"].get("Forma de Pago"))
        for row in valid_rows
        if clean_value(row["payload"].get("Forma de Pago")) not in ("", "N/A")
    }

    existing_client_ids = set(
        Client.objects.filter(site=site, mindbody_id__in=client_ids).values_list("mindbody_id", flat=True)
    )

    def existing_normalized(model, names):
        normalized_values = [name.casefold() for name in names]
        return set(
            model.objects.filter(site=site, normalized_name__in=normalized_values)
            .values_list("normalized_name", flat=True)
        )

    existing_studios = existing_normalized(Studio, studio_names)
    existing_payment_methods = existing_normalized(PaymentMethod, payment_method_names)

    def new_names(names, existing):
        return sorted(name for name in names if name.casefold() not in existing)

    return {
        "clients": {
            "total": len(client_ids),
            "new": len(client_ids - existing_client_ids),
            "sample_new": sorted(client_ids - existing_client_ids)[:10],
        },
        "studios": {
            "total": len(studio_names),
            "new": len(new_names(studio_names, existing_studios)),
            "sample_new": new_names(studio_names, existing_studios)[:10],
        },
        "payment_methods": {
            "total": len(payment_method_names),
            "new": len(new_names(payment_method_names, existing_payment_methods)),
            "sample_new": new_names(payment_method_names, existing_payment_methods)[:10],
        },
    }


def build_service_purchase_lookup_preview(site, valid_rows):
    client_ids = {
        clean_value(row["payload"].get("ID del Cliente"))
        for row in valid_rows
        if clean_value(row["payload"].get("ID del Cliente"))
    }
    service_category_names = {
        clean_value(row["payload"].get("Categoría"))
        for row in valid_rows
        if clean_value(row["payload"].get("Categoría")) not in ("", "N/A")
    }
    pricing_option_names = {
        clean_value(row["payload"].get("Nombre"))
        for row in valid_rows
        if clean_value(row["payload"].get("Nombre")) not in ("", "N/A")
    }

    existing_client_ids = set(
        Client.objects.filter(site=site, mindbody_id__in=client_ids).values_list("mindbody_id", flat=True)
    )

    def existing_normalized(model, names):
        normalized_values = [name.casefold() for name in names]
        return set(
            model.objects.filter(site=site, normalized_name__in=normalized_values)
            .values_list("normalized_name", flat=True)
        )

    existing_categories = existing_normalized(ServiceCategory, service_category_names)
    existing_pricing_options = existing_normalized(PricingOption, pricing_option_names)

    def new_names(names, existing):
        return sorted(name for name in names if name.casefold() not in existing)

    return {
        "clients": {
            "total": len(client_ids),
            "new": len(client_ids - existing_client_ids),
            "sample_new": sorted(client_ids - existing_client_ids)[:10],
        },
        "service_categories": {
            "total": len(service_category_names),
            "new": len(new_names(service_category_names, existing_categories)),
            "sample_new": new_names(service_category_names, existing_categories)[:10],
        },
        "pricing_options": {
            "total": len(pricing_option_names),
            "new": len(new_names(pricing_option_names, existing_pricing_options)),
            "sample_new": new_names(pricing_option_names, existing_pricing_options)[:10],
        },
    }


def attendance_natural_key(site, payload):
    return hash_parts([
        site.id,
        payload.get("ID del cliente"),
        payload.get("_visit_date"),
        payload.get("Tiempo"),
        payload.get("Ubicación de visita"),
        payload.get("Visita por categoría de servicio"),
        payload.get("Tipo de Visita"),
    ])


def attendance_occurrence_base_key(payload):
    return hash_parts([
        payload.get("ID del cliente"),
        payload.get("_visit_date"),
        payload.get("Tiempo"),
        payload.get("Ubicación de visita"),
        payload.get("Visita por categoría de servicio"),
        payload.get("Tipo de Visita"),
    ])


def legacy_attendance_natural_key(site, payload):
    return hash_parts([
        site.id,
        payload.get("ID del cliente"),
        payload.get("_visit_date"),
        payload.get("Tiempo"),
        payload.get("Ubicación de visita"),
        payload.get("Personal"),
        payload.get("Visita por categoría de servicio"),
        payload.get("Tipo de Visita"),
    ])


def legacy_attendance_occurrence_staff_natural_key(site, payload):
    return hash_parts([
        site.id,
        payload.get("_occurrence_index"),
        payload.get("ID del cliente"),
        payload.get("_visit_date"),
        payload.get("Tiempo"),
        payload.get("Ubicación de visita"),
        payload.get("Personal"),
        payload.get("Visita por categoría de servicio"),
        payload.get("Tipo de Visita"),
    ])


def legacy_attendance_occurrence_natural_key(site, payload):
    return hash_parts([
        site.id,
        payload.get("ID del cliente"),
        payload.get("_visit_date"),
        payload.get("Tiempo"),
        payload.get("Ubicación de visita"),
        payload.get("Visita por categoría de servicio"),
        payload.get("Tipo de Visita"),
        payload.get("_occurrence_index"),
    ])


def legacy_attendance_missing_occurrence_natural_key(site, payload):
    return hash_parts([
        site.id,
        payload.get("ID del cliente"),
        payload.get("_visit_date"),
        payload.get("Tiempo"),
        payload.get("Ubicación de visita"),
        payload.get("Visita por categoría de servicio"),
        payload.get("Tipo de Visita"),
        None,
    ])


def attendance_legacy_natural_keys(site, payload):
    return [
        legacy_attendance_natural_key(site, payload),
        legacy_attendance_occurrence_staff_natural_key(site, payload),
        legacy_attendance_occurrence_natural_key(site, payload),
        legacy_attendance_missing_occurrence_natural_key(site, payload),
    ]


def attendance_row_hash(payload):
    return row_hash({
        "client_mindbody_id": payload.get("ID del cliente"),
        "staff": payload.get("Personal"),
        "visit_studio": payload.get("Ubicación de visita"),
        "sale_studio": payload.get("Ubicación de venta"),
        "service_category": payload.get("Visita por categoría de servicio"),
        "pricing_option": payload.get("Opción de precio"),
        "payment_method": payload.get("Método de pago"),
        "visit_date": payload.get("_visit_date"),
        "visit_time": payload.get("Tiempo"),
        "visit_type": payload.get("Tipo de Visita"),
        "type_name": payload.get("Tipo"),
        "expiration_date": payload.get("_expiration_date"),
        "staff_paid": payload.get("_staff_paid"),
        "late_cancel": payload.get("_late_cancel") is True,
        "no_show": payload.get("_no_show") is True,
        "scheduling_method": payload.get("Metodo de programación"),
        "revenue": decimal_string(payload.get("_revenue")),
    })


def current_attendance_hash(visit):
    if visit.source_raw_row_id and visit.source_raw_row:
        return attendance_row_hash(visit.source_raw_row.normalized_payload)
    return visit.current_row_hash


def attendance_snapshot(payload, related):
    return {
        "site_id": related["site"].id,
        "client_id": related["client"].id,
        "staff_member_id": related["staff_member"].id if related["staff_member"] else None,
        "visit_studio_id": related["visit_studio"].id,
        "sale_studio_id": related["sale_studio"].id if related["sale_studio"] else None,
        "service_category_id": related["service_category"].id if related["service_category"] else None,
        "pricing_option_id": related["pricing_option"].id if related["pricing_option"] else None,
        "payment_method_id": related["payment_method"].id if related["payment_method"] else None,
        "visit_date": payload.get("_visit_date"),
        "visit_time_raw": payload.get("Tiempo"),
        "weekday_raw": payload.get("Día de la semana"),
        "visit_type": payload.get("Tipo de Visita"),
        "type_name": payload.get("Tipo"),
        "expiration_date": payload.get("_expiration_date"),
        "staff_paid": payload.get("_staff_paid"),
        "late_cancel": payload.get("_late_cancel") is True,
        "no_show": payload.get("_no_show") is True,
        "scheduling_method": payload.get("Metodo de programación"),
        "revenue": str(Decimal(str(payload.get("_revenue") or 0)).quantize(Decimal("0.01"))),
    }


def changed_fields(previous, current):
    if not previous:
        return []
    return sorted(key for key, value in current.items() if previous.get(key) != value)


def compact_payload(payload, fields):
    return {field: payload.get(field) for field in fields if payload.get(field) not in ("", None)}


def repeated_row_samples(valid_rows, sample_fields, max_samples=50):
    grouped = {}
    for row in valid_rows:
        grouped.setdefault(row["hash"], []).append(row)

    samples = []
    for rows in grouped.values():
        if len(rows) <= 1:
            continue
        samples.append({
            "count": len(rows),
            "row_numbers": [row["row_number"] for row in rows[:10]],
            "payload": compact_payload(rows[0]["payload"], sample_fields),
        })
        if len(samples) == max_samples:
            break
    return samples


def current_record_impact(
    valid_rows,
    model,
    natural_key_builder,
    current_hash_builder=None,
    legacy_natural_key_builder=None,
    legacy_natural_key_builders=None,
):
    current_candidates = {}
    legacy_to_current = {}
    legacy_natural_key_builders = list(legacy_natural_key_builders or [])
    if legacy_natural_key_builder:
        legacy_natural_key_builders.append(legacy_natural_key_builder)

    for row in valid_rows:
        natural_key = natural_key_builder(row["payload"])
        current_candidates[natural_key] = row
        for builder in legacy_natural_key_builders:
            legacy_key = builder(row["payload"])
            if legacy_key != natural_key:
                legacy_to_current[legacy_key] = natural_key

    lookup_keys = set(current_candidates)
    lookup_keys.update(legacy_to_current)
    existing_queryset = model.objects.filter(natural_key__in=lookup_keys)
    if current_hash_builder:
        existing_queryset = existing_queryset.select_related("source_raw_row")
    existing = {}
    legacy_matched = 0
    for item in existing_queryset:
        candidate_key = legacy_to_current.get(item.natural_key, item.natural_key)
        if candidate_key != item.natural_key:
            legacy_matched += 1
        existing[candidate_key] = (
            current_hash_builder(item)
            if current_hash_builder
            else item.current_row_hash
        )

    to_create = 0
    to_update = 0
    unchanged = 0

    for natural_key, row in current_candidates.items():
        current_hash = existing.get(natural_key)
        if current_hash is None:
            to_create += 1
        elif current_hash == row["hash"]:
            unchanged += 1
        else:
            to_update += 1

    return {
        "raw_rows_to_save": len(valid_rows),
        "current_records_to_create": to_create,
        "current_records_to_update": to_update,
        "current_records_unchanged": unchanged,
        "current_records_in_file": len(current_candidates),
        "natural_key_collisions": len(valid_rows) - len(current_candidates),
        "legacy_records_matched": legacy_matched,
    }


def natural_key_collision_samples(valid_rows, natural_key_builder, sample_fields, max_samples=50):
    grouped = {}
    for row in valid_rows:
        grouped.setdefault(natural_key_builder(row["payload"]), []).append(row)

    samples = []
    for rows in grouped.values():
        if len(rows) <= 1:
            continue
        samples.append({
            "count": len(rows),
            "row_numbers": [row["row_number"] for row in rows[:10]],
            "payload": compact_payload(rows[0]["payload"], sample_fields),
        })
        if len(samples) == max_samples:
            break
    return samples


class MindbodyHtmlTableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.current_row = []
        self.current_cell = []
        self.in_row = False
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.in_row = True
            self.current_row = []
        if tag == "td" and self.in_row:
            self.in_cell = True
            self.current_cell = []

    def handle_endtag(self, tag):
        if tag == "td" and self.in_cell:
            value = html.unescape("".join(self.current_cell)).replace("\xa0", " ")
            self.current_row.append(re.sub(r"\s+", " ", value).strip())
            self.in_cell = False
            self.current_cell = []
        if tag == "tr" and self.in_row:
            if self.current_row:
                self.rows.append(self.current_row)
            self.in_row = False

    def handle_data(self, data):
        if self.in_cell:
            self.current_cell.append(data)


def trainer_event_name(value):
    return clean_value(value).replace("***", "").strip()


def trainer_event_key(value):
    return normalize_name(trainer_event_name(value))


def load_trainer_availability_rows(uploaded_file):
    uploaded_file.seek(0)
    content = uploaded_file.read()
    if isinstance(content, str):
        html_text = content
    else:
        try:
            html_text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            html_text = content.decode("latin-1")

    parser = MindbodyHtmlTableParser()
    parser.feed(html_text)

    staff_name = None
    current_date = None
    parsed_rows = []
    for row_index, row in enumerate(parser.rows, start=1):
        if len(row) == 1 and clean_value(row[0]).startswith("SCHEDULE FOR "):
            staff_name = clean_value(row[0]).replace("SCHEDULE FOR ", "").strip()
            continue
        if len(row) == 1:
            parsed_date = parse_spanish_long_date(row[0])
            if parsed_date:
                current_date = parsed_date
            continue
        if not staff_name or not current_date or len(row) < 2:
            continue

        raw_payload = {
            "staff": staff_name,
            "date_label": current_date.isoformat(),
            "time_range": clean_value(row[0]),
            "event": clean_value(row[1]),
            "studio": clean_value(row[2]) if len(row) > 2 else "",
            "category": clean_value(row[3]) if len(row) > 3 else "",
            "room": clean_value(row[4]) if len(row) > 4 else "",
            "notes": clean_value(row[5]) if len(row) > 5 else "",
        }
        start_time, end_time = parse_mindbody_time_range(raw_payload["time_range"])
        event_name = trainer_event_name(raw_payload["event"])
        payload = {
            **raw_payload,
            "event": event_name,
            "_event_key": trainer_event_key(event_name),
            "_class_date": current_date.isoformat(),
            "_start_time": start_time.isoformat(timespec="minutes") if start_time else None,
            "_end_time": end_time.isoformat(timespec="minutes") if end_time else None,
            "_is_class_row": trainer_event_key(event_name) in TRAINER_AVAILABILITY_CLASS_NAMES,
        }
        errors = []
        if payload["_is_class_row"]:
            if not start_time:
                errors.append("Invalid start time")
            if not end_time:
                errors.append("Invalid end time")
            if not payload["studio"]:
                errors.append("Missing studio")
            if not payload["room"]:
                errors.append("Missing room")
            if not payload["staff"]:
                errors.append("Missing staff")

        parsed_rows.append({
            "row_number": row_index,
            "hash": row_hash(payload),
            "payload": payload,
            "raw_payload": raw_payload,
            "errors": errors,
        })
    return parsed_rows


def trainer_legacy_class_natural_key(site, payload):
    return hash_parts([
        site.id,
        payload.get("_class_date"),
        payload.get("_start_time"),
        payload.get("_end_time"),
        payload.get("studio"),
        payload.get("room"),
        payload.get("staff"),
        payload.get("event"),
    ])


def trainer_payload_room(site, payload, cache):
    studio_key = ("studio", normalize_name(payload.get("studio")))
    if studio_key not in cache:
        cache[studio_key] = Studio.objects.filter(site=site, normalized_name=studio_key[1]).first()
    studio = cache[studio_key]
    room_key = ("room", studio.pk if studio else None, normalize_name(payload.get("room")))
    if room_key not in cache:
        cache[room_key] = resolve_room(site, studio, payload.get("room")) if studio else None
    return studio, cache[room_key]


def trainer_scheduled_class_natural_key(site, payload, cache=None):
    _, room = trainer_payload_room(site, payload, cache if cache is not None else {})
    if not room:
        return trainer_legacy_class_natural_key(site, payload)
    return hash_parts([site.pk, payload.get("_class_date"), payload.get("_start_time"),
                       payload.get("_end_time"), payload.get("studio"), f"room-id:{room.pk}",
                       payload.get("staff"), payload.get("event")])


def trainer_existing_class(site, payload, cache=None):
    """Compatibility lookup for classes imported before stable room identity."""
    cache = cache if cache is not None else {}
    studio, room = trainer_payload_room(site, payload, cache)
    if not room:
        return None
    key = ("existing", trainer_scheduled_class_natural_key(site, payload, cache))
    if key not in cache:
        candidates = list(ScheduledClass.objects.filter(site=site, studio=studio, room=room,
            source=ScheduledClass.SOURCE_TRAINER_AVAILABILITY, class_date=payload["_class_date"],
            start_time=payload["_start_time"], end_time=payload["_end_time"],
            name=payload.get("event") or "Class").select_related("staff_member"))
        candidates = [item for item in candidates if normalize_name(item.staff_member.name if item.staff_member else "") == normalize_name(payload.get("staff"))]
        active_candidates = [item for item in candidates if item.status != ScheduledClass.STATUS_CANCELLED]
        if active_candidates:
            candidates = active_candidates
        if len(candidates) > 1:
            raise ValueError("Multiple existing classes resolve to this room/time. Consolidate duplicate rooms/classes before importing.")
        cache[key] = candidates[0] if candidates else None
    return cache[key]


def trainer_preview_legacy_key(site, payload, cache):
    existing = trainer_existing_class(site, payload, cache)
    return existing.natural_key if existing else trainer_legacy_class_natural_key(site, payload)


def trainer_identity_rows(site, rows):
    # Conflict checks use resolved rooms; source payloads remain unchanged.
    cache, result = {}, []
    for row in rows:
        payload = dict(row["payload"])
        _, room = trainer_payload_room(site, payload, cache)
        if room:
            payload["room"] = room.name
        result.append({**row, "payload": payload})
    return result


def trainer_room_capacity_key(studio_name, room_name):
    return f"{normalize_name(studio_name)}::{normalize_name(room_name)}"


def parse_room_capacity_overrides(room_capacities):
    overrides = {}
    if not room_capacities:
        return overrides

    for item in room_capacities:
        studio_name = item.get("studio")
        room_name = item.get("room")
        if not studio_name or not room_name:
            continue
        try:
            group_capacity = int(item.get("group_capacity") or 0)
        except (TypeError, ValueError):
            group_capacity = 0
        try:
            private_capacity = int(item.get("private_capacity") or 0)
        except (TypeError, ValueError):
            private_capacity = 0
        overrides[trainer_room_capacity_key(studio_name, room_name)] = {
            "group_capacity": max(group_capacity, 0),
            "private_capacity": max(private_capacity, 0),
        }
    return overrides


def build_trainer_lookup_preview(site, class_rows):
    studio_names = {row["payload"]["studio"] for row in class_rows if row["payload"].get("studio")}
    staff_names = {row["payload"]["staff"] for row in class_rows if row["payload"].get("staff")}
    room_pairs = {
        (row["payload"]["studio"], row["payload"]["room"])
        for row in class_rows
        if row["payload"].get("studio") and row["payload"].get("room")
    }

    existing_studios = {
        studio.normalized_name: studio
        for studio in Studio.objects.filter(
            site=site,
            normalized_name__in=[normalize_name(name) for name in studio_names],
        )
    }
    existing_staff = set(
        StaffMember.objects.filter(
            site=site,
            normalized_name__in=[normalize_name(name) for name in staff_names],
        ).values_list("normalized_name", flat=True)
    )

    existing_rooms = {}
    for studio_name, room_name in room_pairs:
        studio = existing_studios.get(normalize_name(studio_name))
        if not studio:
            continue
        room = resolve_room(site, studio, room_name)
        if room:
            existing_rooms[(studio_name, room_name)] = room

    new_studios = sorted(name for name in studio_names if normalize_name(name) not in existing_studios)
    new_staff = sorted(name for name in staff_names if normalize_name(name) not in existing_staff)
    new_rooms = [
        {"studio": studio_name, "room": room_name,
         "existing_room_options": [{"id": item.pk, "name": item.name, "capacity": item.group_capacity}
                                   for item in Room.objects.filter(site=site, studio=existing_studios.get(normalize_name(studio_name)), active=True)]}
        for studio_name, room_name in room_pairs
        if (studio_name, room_name) not in existing_rooms
    ]
    new_rooms = sorted(new_rooms, key=lambda row: (row["studio"], row["room"]))
    rooms_requiring_capacity = [
        {
            "studio": studio_name,
            "room": room_name,
            "room_key": trainer_room_capacity_key(studio_name, room_name),
            "current_capacity": existing_rooms[(studio_name, room_name)].group_capacity,
            "is_new": False,
        }
        for studio_name, room_name in room_pairs
        if (studio_name, room_name) in existing_rooms
        and existing_rooms[(studio_name, room_name)].group_capacity == 0
    ]
    rooms_requiring_capacity = sorted(
        rooms_requiring_capacity,
        key=lambda row: (row["studio"], row["room"]),
    )

    return {
        "studios": {
            "total": len(studio_names),
            "new": len(new_studios),
            "sample_new": new_studios[:10],
        },
        "staff_members": {
            "total": len(staff_names),
            "new": len(new_staff),
            "sample_new": new_staff[:10],
        },
        "rooms": {
            "total": len(room_pairs),
            "new": len(new_rooms),
            "sample_new": new_rooms[:20],
            "unrecognized": new_rooms,
            "requiring_capacity": len(rooms_requiring_capacity),
            "sample_requiring_capacity": rooms_requiring_capacity[:20],
            "capacity_requirements": [
                {
                    "studio": row["studio"],
                    "room": row["room"],
                    "room_key": trainer_room_capacity_key(row["studio"], row["room"]),
                    "current_capacity": 0,
                    "is_new": True,
                }
                for row in new_rooms
            ] + rooms_requiring_capacity,
        },
    }


def class_conflict_samples(class_rows):
    valid_room_rows = [
        row for row in class_rows
        if row["payload"].get("studio") and row["payload"].get("room")
    ]
    room_time_groups = {}
    staff_time_groups = {}
    for row in valid_room_rows:
        payload = row["payload"]
        room_key = (
            payload["_class_date"],
            payload["_start_time"],
            payload["_end_time"],
            payload["studio"],
            payload["room"],
        )
        staff_key = (
            payload["_class_date"],
            payload["_start_time"],
            payload["_end_time"],
            payload["staff"],
        )
        room_time_groups.setdefault(room_key, []).append(row)
        staff_time_groups.setdefault(staff_key, []).append(row)

    room_time_conflicts = []
    for key, rows in room_time_groups.items():
        staff_names = sorted({row["payload"]["staff"] for row in rows})
        if len(staff_names) > 1:
            room_time_conflicts.append({
                "date": key[0],
                "start_time": key[1],
                "end_time": key[2],
                "studio": key[3],
                "room": key[4],
                "staff_members": staff_names,
                "row_numbers": [row["row_number"] for row in rows],
            })

    staff_time_conflicts = []
    for key, rows in staff_time_groups.items():
        rooms = sorted({f"{row['payload']['studio']} / {row['payload']['room']}" for row in rows})
        if len(rooms) > 1:
            staff_time_conflicts.append({
                "date": key[0],
                "start_time": key[1],
                "end_time": key[2],
                "staff": key[3],
                "rooms": rooms,
                "row_numbers": [row["row_number"] for row in rows],
            })

    exact_duplicate_groups = []
    natural_groups = {}
    for row in class_rows:
        natural_groups.setdefault(row["hash"], []).append(row)
    for rows in natural_groups.values():
        if len(rows) > 1:
            exact_duplicate_groups.append({
                "count": len(rows),
                "row_numbers": [row["row_number"] for row in rows[:10]],
                "payload": compact_payload(rows[0]["payload"], [
                    "_class_date",
                    "_start_time",
                    "_end_time",
                    "studio",
                    "room",
                    "staff",
                    "event",
                ]),
            })

    return {
        "same_room_time_different_staff": room_time_conflicts[:50],
        "same_staff_time_multiple_rooms": staff_time_conflicts[:50],
        "exact_duplicate_samples": exact_duplicate_groups[:50],
        "same_room_time_different_staff_count": len(room_time_conflicts),
        "same_staff_time_multiple_rooms_count": len(staff_time_conflicts),
        "exact_duplicate_groups": len(exact_duplicate_groups),
    }


def trainer_conflict_row_numbers(class_rows):
    valid_room_rows = [
        row for row in class_rows
        if not row["errors"] and row["payload"].get("studio") and row["payload"].get("room")
    ]
    room_time_groups = {}
    staff_time_groups = {}
    for row in valid_room_rows:
        payload = row["payload"]
        room_key = (
            payload["_class_date"],
            payload["_start_time"],
            payload["_end_time"],
            normalize_name(payload["studio"]),
            normalize_name(payload["room"]),
        )
        staff_key = (
            payload["_class_date"],
            payload["_start_time"],
            payload["_end_time"],
            normalize_name(payload["staff"]),
        )
        room_time_groups.setdefault(room_key, []).append(row)
        staff_time_groups.setdefault(staff_key, []).append(row)

    conflict_rows = set()
    for rows in room_time_groups.values():
        if len({normalize_name(row["payload"]["staff"]) for row in rows}) > 1:
            conflict_rows.update(row["row_number"] for row in rows)
    for rows in staff_time_groups.values():
        rooms = {
            (normalize_name(row["payload"]["studio"]), normalize_name(row["payload"]["room"]))
            for row in rows
        }
        if len(rooms) > 1:
            conflict_rows.update(row["row_number"] for row in rows)
    return conflict_rows


def preview_trainer_availability_report(uploaded_file, site):
    identity_cache = {}
    rows = load_trainer_availability_rows(uploaded_file)
    class_rows = [row for row in rows if row["payload"]["_is_class_row"]]
    non_class_rows = [row for row in rows if not row["payload"]["_is_class_row"]]
    valid_class_rows = [row for row in class_rows if not row["errors"]]
    invalid_class_rows = [row for row in class_rows if row["errors"]]
    date_values = [
        datetime.date.fromisoformat(row["payload"]["_class_date"])
        for row in class_rows
        if row["payload"].get("_class_date")
    ]
    conflict_data = class_conflict_samples(trainer_identity_rows(site, class_rows))
    sample_fields = [
        "_class_date",
        "_start_time",
        "_end_time",
        "event",
        "studio",
        "room",
        "staff",
    ]
    requires_review = (
        bool(invalid_class_rows)
        or conflict_data["same_room_time_different_staff_count"] > 0
        or conflict_data["same_staff_time_multiple_rooms_count"] > 0
        or conflict_data["exact_duplicate_groups"] > 0
    )

    lookup_preview = build_trainer_lookup_preview(site, class_rows)

    return {
        "report_type": TRAINER_AVAILABILITY_REPORT_TYPE,
        "sheet_name": "HTML",
        "headers": ["staff", "date", "time_range", "event", "studio", "category", "room", "notes"],
        "missing_headers": [],
        "extra_headers": [],
        "is_valid_schema": True,
        "row_counts": {
            "raw_rows": len(rows),
            "class_rows": len(class_rows),
            "non_class_rows": len(non_class_rows),
            "valid_rows": len(valid_class_rows),
            "invalid_rows": len(invalid_class_rows),
            "missing_room_rows": sum("Missing room" in row["errors"] for row in invalid_class_rows),
            "missing_studio_rows": sum("Missing studio" in row["errors"] for row in invalid_class_rows),
        },
        "date_range": {
            "from": min(date_values).isoformat() if date_values else None,
            "to": max(date_values).isoformat() if date_values else None,
        },
        "schedule": {
            "class_count": len(class_rows),
            "valid_class_count": len(valid_class_rows),
            "needs_review_count": len(invalid_class_rows),
            "studios": sorted({row["payload"]["studio"] for row in class_rows if row["payload"].get("studio")}),
            "rooms": sorted({row["payload"]["room"] for row in class_rows if row["payload"].get("room")}),
            "staff_members": sorted({row["payload"]["staff"] for row in class_rows if row["payload"].get("staff")}),
            "class_names": sorted({row["payload"]["event"] for row in class_rows if row["payload"].get("event")}),
        },
        "lookup_preview": lookup_preview,
        "capacity_requirements": lookup_preview["rooms"]["capacity_requirements"],
        "data_quality": {
            "requires_review": requires_review,
            **conflict_data,
            "import_impact": current_record_impact(
                valid_class_rows,
                ScheduledClass,
                lambda payload: trainer_scheduled_class_natural_key(site, payload, identity_cache),
                legacy_natural_key_builders=[lambda payload: trainer_preview_legacy_key(site, payload, identity_cache)],
            ),
            "natural_key_collision_samples": natural_key_collision_samples(
                valid_class_rows,
                lambda payload: trainer_scheduled_class_natural_key(site, payload, identity_cache),
                sample_fields,
            ),
        },
        "invalid_row_samples": invalid_class_rows[:20],
        "sample_rows": valid_class_rows[:10],
    }


def get_or_create_room_cached(cache, site, studio, room_name, capacity_overrides=None):
    cleaned_name = clean_value(room_name)
    if not studio or not cleaned_name or cleaned_name == "N/A":
        return None, False

    normalized_name = normalize_name(cleaned_name)
    room_key = trainer_room_capacity_key(studio.name, cleaned_name)
    override = (capacity_overrides or {}).get(room_key, {})
    cache_key = ("Room", site.id, studio.id, normalized_name)
    if cache_key in cache:
        room = cache[cache_key]
        if override.get("group_capacity") and room.group_capacity != override["group_capacity"]:
            room.group_capacity = override["group_capacity"]
            room.save(update_fields=["group_capacity", "updated_at"])
        return room, False

    room = resolve_room(site, studio, cleaned_name)
    if room:
        if override.get("group_capacity") and room.group_capacity != override["group_capacity"]:
            room.group_capacity = override["group_capacity"]
            room.save(update_fields=["group_capacity", "updated_at"])
        cache[cache_key] = room
        return room, False

    room = Room.objects.create(
        site=site,
        studio=studio,
        name=cleaned_name,
        mindbody_name=cleaned_name,
        normalized_name=normalized_name,
        room_type=Room.ROOM_TYPE_GROUP,
        group_capacity=override.get("group_capacity", 0),
        private_capacity=override.get("private_capacity", 0),
    )
    cache[cache_key] = room
    return room, True


def trainer_class_status(room, row_number, conflict_rows):
    if row_number in conflict_rows:
        return ScheduledClass.STATUS_CONFLICT, "Schedule conflict in Trainer Availability report"
    if not room or room.group_capacity == 0:
        return ScheduledClass.STATUS_NEEDS_REVIEW, "Room capacity missing"
    return ScheduledClass.STATUS_SCHEDULED, None


@transaction.atomic
def import_trainer_availability_report(uploaded_file, site, uploaded_by=None, room_capacities=None):
    preview = preview_trainer_availability_report(uploaded_file, site)
    capacity_overrides = parse_room_capacity_overrides(room_capacities)
    missing_capacity = [
        row for row in preview["capacity_requirements"]
        if capacity_overrides.get(row["room_key"], {}).get("group_capacity", 0) <= 0
    ]
    if missing_capacity:
        missing_names = ", ".join(f"{row['studio']} / {row['room']}" for row in missing_capacity[:10])
        extra_count = len(missing_capacity) - 10
        if extra_count > 0:
            missing_names = f"{missing_names}, and {extra_count} more"
        raise ValueError(f"Room capacity is required before import for: {missing_names}")

    rows_to_import = load_trainer_availability_rows(uploaded_file)
    class_rows = [row for row in rows_to_import if row["payload"]["_is_class_row"]]
    valid_class_rows = [row for row in class_rows if not row["errors"]]
    invalid_class_rows = [row for row in class_rows if row["errors"]]
    conflict_rows = trainer_conflict_row_numbers(trainer_identity_rows(site, class_rows))

    report_import = ReportImport.objects.create(
        report_type=TRAINER_AVAILABILITY_REPORT_TYPE,
        source_system="mindbody",
        file_name=getattr(uploaded_file, "name", "uploaded.xls"),
        status=ReportImport.STATUS_PROCESSING,
        total_rows=len(rows_to_import),
        valid_rows=len(valid_class_rows),
        error_rows=len(invalid_class_rows),
        uploaded_by=uploaded_by,
    )

    stats = {
        "report_import_id": report_import.id,
        "raw_rows_created": 0,
        "scheduled_classes_created": 0,
        "scheduled_classes_changed": 0,
        "scheduled_classes_identical": 0,
        "scheduled_classes_needing_review": 0,
        "scheduled_classes_conflict": 0,
        "natural_key_collisions": 0,
        "new_lookups": {
            "studios": 0,
            "rooms": 0,
            "staff_members": 0,
        },
    }

    lookup_cache = {}
    identity_cache = {}
    current_class_candidates = {}

    for row in rows_to_import:
        payload = row["payload"]
        raw_row = TrainerAvailabilityRawRow.objects.create(
            report_import=report_import,
            site=site,
            row_number=row["row_number"],
            row_hash=row["hash"],
            raw_payload=row["raw_payload"],
            normalized_payload=payload,
            is_class_row=payload["_is_class_row"],
            is_valid=not row["errors"],
            validation_errors=row["errors"],
        )
        stats["raw_rows_created"] += 1

        if not payload["_is_class_row"] or row["errors"]:
            continue

        studio, created = get_or_create_scoped_cached(
            lookup_cache,
            Studio,
            site,
            payload.get("studio"),
        )
        stats["new_lookups"]["studios"] += int(created)

        staff_member, created = get_or_create_scoped_cached(
            lookup_cache,
            StaffMember,
            site,
            payload.get("staff"),
        )
        stats["new_lookups"]["staff_members"] += int(created)

        Studio.objects.select_for_update().get(pk=studio.pk)
        room, created = get_or_create_room_cached(
            lookup_cache,
            site,
            studio,
            payload.get("room"),
            capacity_overrides=capacity_overrides,
        )
        stats["new_lookups"]["rooms"] += int(created)

        natural_key = trainer_scheduled_class_natural_key(site, payload, identity_cache)
        status, review_reason = trainer_class_status(room, row["row_number"], conflict_rows)
        if status == ScheduledClass.STATUS_CONFLICT:
            stats["scheduled_classes_conflict"] += 1
        elif status == ScheduledClass.STATUS_NEEDS_REVIEW:
            stats["scheduled_classes_needing_review"] += 1

        current_class_candidates[natural_key] = {
            "row": row,
            "payload": payload,
            "raw_row": raw_row,
            "site": site,
            "studio": studio,
            "room": room,
            "staff_member": staff_member,
            "status": status,
            "review_reason": review_reason,
        }

    for natural_key, candidate in current_class_candidates.items():
        row = candidate["row"]
        payload = candidate["payload"]
        room = candidate["room"]
        values = {
            "site": candidate["site"],
            "studio": candidate["studio"],
            "room": room,
            "staff_member": candidate["staff_member"],
            "name": payload.get("event") or "Class",
            "class_date": datetime.date.fromisoformat(payload["_class_date"]),
            "start_time": datetime.time.fromisoformat(payload["_start_time"]),
            "end_time": datetime.time.fromisoformat(payload["_end_time"]),
            "session_type": ScheduledClass.SESSION_TYPE_GROUP,
            "capacity": room.group_capacity if room else 0,
            "status": candidate["status"],
            "reason": candidate["review_reason"],
            "source": ScheduledClass.SOURCE_TRAINER_AVAILABILITY,
            "expected_from_template": False,
            "schedule_status": ScheduledClass.SCHEDULE_STATUS_UNEXPECTED_FROM_REPORT,
            "reconciliation_notes": "Awaiting weekly schedule reconciliation.",
            "source_import": report_import,
            "source_row": candidate["raw_row"],
            "current_row_hash": row["hash"],
            "review_reason": candidate["review_reason"],
        }

        scheduled_class = ScheduledClass.objects.filter(natural_key=natural_key).first()
        if not scheduled_class:
            scheduled_class = trainer_existing_class(site, payload, identity_cache)
            if scheduled_class:
                scheduled_class.natural_key = natural_key
                scheduled_class.save(update_fields=["natural_key", "updated_at"])
        if not scheduled_class:
            ScheduledClass.objects.create(natural_key=natural_key, **values)
            stats["scheduled_classes_created"] += 1
        elif scheduled_class.current_row_hash == row["hash"]:
            scheduled_class.source_import = report_import
            scheduled_class.source_row = candidate["raw_row"]
            scheduled_class.save(update_fields=["source_import", "source_row", "updated_at"])
            stats["scheduled_classes_identical"] += 1
        else:
            protected_manual_fields = {
                "studio",
                "room",
                "staff_member",
                "name",
                "class_date",
                "start_time",
                "end_time",
                "session_type",
                "capacity",
                "status",
                "reason",
                "review_reason",
            }
            for field, value in values.items():
                if not scheduled_class.manually_modified or field not in protected_manual_fields:
                    setattr(scheduled_class, field, value)
            scheduled_class.save()
            stats["scheduled_classes_changed"] += 1

    stats["natural_key_collisions"] = len(valid_class_rows) - len(current_class_candidates)

    report_import.status = ReportImport.STATUS_COMPLETED
    report_import.processed_at = timezone.now()
    report_import.save(update_fields=["status", "processed_at"])
    return {"preview": preview, "import": stats}


@transaction.atomic
@batch_source_changes
def import_attendance_report(uploaded_file, site, uploaded_by=None):
    file_hash = uploaded_file_hash(uploaded_file)
    preview = preview_attendance_report(uploaded_file, site)
    if not preview["is_valid_schema"]:
        raise ValueError(f"Missing required headers: {', '.join(preview['missing_headers'])}")

    date_range = preview.get("date_range") or {}
    period_start = datetime.date.fromisoformat(date_range["from"]) if date_range.get("from") else None
    period_end = datetime.date.fromisoformat(date_range["to"]) if date_range.get("to") else None
    latest_site_import = (
        ReportImport.objects.filter(
            report_type=ATTENDANCE_REPORT_TYPE,
            source_system="mindbody",
            status=ReportImport.STATUS_COMPLETED,
            attendance_raw_rows__site=site,
        )
        .order_by("-uploaded_at")
        .first()
    )
    if latest_site_import and latest_site_import.file_hash == file_hash:
        return {
            "preview": preview,
            "import": {
                "report_import_id": latest_site_import.id,
                "duplicate_skipped": True,
                "duplicate_of_report_import_id": latest_site_import.id,
                "raw_rows_created": 0,
                "attendance_created": 0,
                "attendance_changed": 0,
                "attendance_identical": 0,
                "attendance_reactivated": 0,
                "attendance_removed": 0,
                "natural_key_collisions": 0,
                "versions_created": 0,
                "new_lookups": {
                    "clients": 0,
                    "studios": 0,
                    "staff_members": 0,
                    "service_categories": 0,
                    "pricing_options": 0,
                    "payment_methods": 0,
                },
            },
        }

    report_import = ReportImport.objects.create(
        report_type=ATTENDANCE_REPORT_TYPE,
        source_system="mindbody",
        file_name=getattr(uploaded_file, "name", "uploaded.xlsx"),
        file_hash=file_hash,
        status=ReportImport.STATUS_PROCESSING,
        total_rows=preview["row_counts"]["data_rows"],
        valid_rows=preview["row_counts"]["valid_rows"],
        error_rows=preview["row_counts"]["invalid_rows"],
        uploaded_by=uploaded_by,
        period_start=period_start,
        period_end=period_end,
    )

    stats = {
        "report_import_id": report_import.id,
        "duplicate_skipped": False,
        "raw_rows_created": 0,
        "attendance_created": 0,
        "attendance_changed": 0,
        "attendance_identical": 0,
        "attendance_reactivated": 0,
        "attendance_removed": 0,
        "natural_key_collisions": 0,
        "versions_created": 0,
        "new_lookups": {
            "clients": 0,
            "studios": 0,
            "staff_members": 0,
            "service_categories": 0,
            "pricing_options": 0,
            "payment_methods": 0,
        },
    }

    rows_to_import = preview_attendance_rows(uploaded_file)
    current_visit_candidates = {}
    lookup_cache = {}
    imported_studio_ids = set()

    for row in rows_to_import["valid_rows"]:
        payload = row["payload"]

        client, created = get_or_create_scoped_cached(
            lookup_cache,
            Client,
            site,
            payload.get("Cliente"),
            mindbody_id=payload.get("ID del cliente"),
        )
        stats["new_lookups"]["clients"] += int(created)

        visit_studio, created = get_or_create_scoped_cached(
            lookup_cache,
            Studio,
            site,
            payload.get("Ubicación de visita"),
        )
        stats["new_lookups"]["studios"] += int(created)
        imported_studio_ids.add(visit_studio.id)

        sale_studio, created = get_or_create_scoped_cached(
            lookup_cache,
            Studio,
            site,
            payload.get("Ubicación de venta"),
        )
        stats["new_lookups"]["studios"] += int(created)

        staff_member, created = get_or_create_scoped_cached(
            lookup_cache,
            StaffMember,
            site,
            payload.get("Personal"),
        )
        stats["new_lookups"]["staff_members"] += int(created)

        service_category, created = get_or_create_scoped_cached(
            lookup_cache,
            ServiceCategory,
            site,
            payload.get("Visita por categoría de servicio"),
        )
        stats["new_lookups"]["service_categories"] += int(created)

        pricing_option, created = get_or_create_scoped_cached(
            lookup_cache,
            PricingOption,
            site,
            payload.get("Opción de precio"),
            service_category=service_category,
        )
        stats["new_lookups"]["pricing_options"] += int(created)

        payment_method, created = get_or_create_scoped_cached(
            lookup_cache,
            PaymentMethod,
            site,
            payload.get("Método de pago"),
        )
        stats["new_lookups"]["payment_methods"] += int(created)

        raw_row = AttendanceRawRow.objects.create(
            report_import=report_import,
            site=site,
            row_number=row["row_number"],
            row_hash=row["hash"],
            raw_payload=row["raw_payload"],
            normalized_payload=payload,
            is_valid=True,
            validation_errors=[],
        )
        stats["raw_rows_created"] += 1

        related = {
            "site": site,
            "client": client,
            "staff_member": staff_member,
            "visit_studio": visit_studio,
            "sale_studio": sale_studio,
            "service_category": service_category,
            "pricing_option": pricing_option,
            "payment_method": payment_method,
        }
        natural_key = attendance_natural_key(site, payload)
        current_visit_candidates[natural_key] = {
            "row": row,
            "payload": payload,
            "raw_row": raw_row,
            "related": related,
        }

    for natural_key, candidate in current_visit_candidates.items():
        row = candidate["row"]
        payload = candidate["payload"]
        raw_row = candidate["raw_row"]
        related = candidate["related"]
        snapshot = attendance_snapshot(payload, related)

        visit = AttendanceVisit.objects.filter(natural_key=natural_key).first()
        if not visit:
            legacy_visit = AttendanceVisit.objects.filter(
                natural_key__in=attendance_legacy_natural_keys(site, payload),
            ).first()
            if legacy_visit:
                legacy_visit.natural_key = natural_key
                legacy_visit.save(update_fields=["natural_key", "updated_at"])
                visit = legacy_visit
        previous_snapshot = None
        if visit:
            previous_version = visit.versions.order_by("-created_at").first()
            previous_snapshot = previous_version.snapshot if previous_version else None

        changes = changed_fields(previous_snapshot, snapshot)

        if not visit:
            visit = AttendanceVisit.objects.create(
                site=site,
                natural_key=natural_key,
                current_row_hash=row["hash"],
                client=related["client"],
                staff_member=related["staff_member"],
                visit_studio=related["visit_studio"],
                sale_studio=related["sale_studio"],
                service_category=related["service_category"],
                pricing_option=related["pricing_option"],
                payment_method=related["payment_method"],
                visit_date=payload["_visit_date"],
                visit_time_raw=payload.get("Tiempo") or "",
                weekday_raw=payload.get("Día de la semana"),
                visit_type=payload.get("Tipo de Visita"),
                type_name=payload.get("Tipo"),
                expiration_date=payload.get("_expiration_date"),
                remaining_visits=parse_int(payload.get("Visitas Rest.")),
                staff_paid=payload.get("_staff_paid"),
                late_cancel=payload.get("_late_cancel") is True,
                no_show=payload.get("_no_show") is True,
                scheduling_method=payload.get("Metodo de programación"),
                revenue=Decimal(str(payload.get("_revenue") or 0)).quantize(Decimal("0.01")),
                first_seen_import=report_import,
                last_seen_import=report_import,
                is_active=True,
                source_raw_row=raw_row,
            )
            stats["attendance_created"] += 1
            changes = list(snapshot.keys())
        elif current_attendance_hash(visit) == row["hash"]:
            changes = []
            was_inactive = not visit.is_active
            visit.current_row_hash = row["hash"]
            visit.last_seen_import = report_import
            visit.is_active = True
            visit.removed_seen_import = None
            visit.removed_at = None
            visit.removed_reason = None
            visit.source_raw_row = raw_row
            visit.save(update_fields=[
                "current_row_hash",
                "last_seen_import",
                "is_active",
                "removed_seen_import",
                "removed_at",
                "removed_reason",
                "source_raw_row",
                "updated_at",
            ])
            if was_inactive:
                stats["attendance_reactivated"] += 1
            stats["attendance_identical"] += 1
        else:
            was_inactive = not visit.is_active
            visit.current_row_hash = row["hash"]
            visit.client = related["client"]
            visit.staff_member = related["staff_member"]
            visit.visit_studio = related["visit_studio"]
            visit.sale_studio = related["sale_studio"]
            visit.service_category = related["service_category"]
            visit.pricing_option = related["pricing_option"]
            visit.payment_method = related["payment_method"]
            visit.visit_date = payload["_visit_date"]
            visit.visit_time_raw = payload.get("Tiempo") or ""
            visit.weekday_raw = payload.get("Día de la semana")
            visit.visit_type = payload.get("Tipo de Visita")
            visit.type_name = payload.get("Tipo")
            visit.expiration_date = payload.get("_expiration_date")
            visit.remaining_visits = parse_int(payload.get("Visitas Rest."))
            visit.staff_paid = payload.get("_staff_paid")
            visit.late_cancel = payload.get("_late_cancel") is True
            visit.no_show = payload.get("_no_show") is True
            visit.scheduling_method = payload.get("Metodo de programación")
            visit.revenue = Decimal(str(payload.get("_revenue") or 0)).quantize(Decimal("0.01"))
            visit.last_seen_import = report_import
            visit.is_active = True
            visit.removed_seen_import = None
            visit.removed_at = None
            visit.removed_reason = None
            visit.source_raw_row = raw_row
            visit.save()
            if was_inactive:
                stats["attendance_reactivated"] += 1
            stats["attendance_changed"] += 1

        if changes or not previous_snapshot:
            AttendanceVisitVersion.objects.create(
                attendance_visit=visit,
                report_import=report_import,
                raw_row=raw_row,
                row_hash=row["hash"],
                changed_fields=changes,
                snapshot=snapshot,
            )
            stats["versions_created"] += 1

    stats["natural_key_collisions"] = len(rows_to_import["valid_rows"]) - len(current_visit_candidates)

    if period_start and period_end and imported_studio_ids:
        removed_queryset = (
            AttendanceVisit.objects.filter(
                site=site,
                is_active=True,
                visit_date__range=(period_start, period_end),
                visit_studio_id__in=imported_studio_ids,
            )
            .exclude(natural_key__in=current_visit_candidates.keys())
        )
        removed_studios=set(removed_queryset.values_list("visit_studio_id",flat=True))
        stats["attendance_removed"] = removed_queryset.update(
            is_active=False,
            removed_seen_import=report_import,
            removed_at=timezone.now(),
            removed_reason="missing_from_latest_import",
        )
        if stats["attendance_removed"]:note_studios(removed_studios)

    for row in rows_to_import["invalid_rows"]:
        AttendanceRawRow.objects.create(
            report_import=report_import,
            site=site,
            row_number=row["row_number"],
            row_hash=row["hash"],
            raw_payload=row["raw_payload"],
            normalized_payload=row["payload"],
            is_valid=False,
            validation_errors=row["errors"],
        )
        stats["raw_rows_created"] += 1

    report_import.status = ReportImport.STATUS_COMPLETED
    report_import.processed_at = timezone.now()
    report_import.save(update_fields=["status", "processed_at"])

    return {"preview": preview, "import": stats}


def preview_attendance_rows(uploaded_file):
    uploaded_file.seek(0)
    sheet_name, parsed_rows = load_first_sheet_rows(uploaded_file)
    headers, rows = table_from_rows(parsed_rows)

    valid_rows = []
    invalid_rows = []
    footer_rows = []
    for row in rows:
        if clean_value(row["payload"].get("Fecha")).casefold() in ("total", "totales"):
            footer_rows.append(row)
            continue

        raw_payload = dict(row["payload"])
        payload = {key: clean_value(value) for key, value in row["payload"].items()}
        errors = []
        visit_date = parse_excel_date(payload.get("Fecha"))
        expiration_date = parse_excel_date(payload.get("Fecha de Exp."))
        revenue = parse_number(payload.get("Ingresos por visita"))

        if not visit_date:
            errors.append("Invalid Fecha")
        if not payload.get("ID del cliente"):
            errors.append("Missing ID del cliente")
        if not payload.get("Cliente"):
            errors.append("Missing Cliente")
        if not payload.get("Ubicación de visita"):
            errors.append("Missing Ubicación de visita")
        if revenue is None:
            errors.append("Invalid Ingresos por visita")

        payload["_visit_date"] = visit_date.isoformat() if visit_date else None
        payload["_expiration_date"] = expiration_date.isoformat() if expiration_date else None
        payload["_staff_paid"] = parse_yes_no(payload.get("Personal pagado"))
        payload["_late_cancel"] = parse_yes_no(payload.get("Cancelación tardíá"))
        payload["_no_show"] = parse_yes_no(payload.get("No presentado"))
        payload["_revenue"] = revenue

        enriched = {
            "row_number": row["row_number"],
            "hash": attendance_row_hash(payload),
            "payload": payload,
            "raw_payload": raw_payload,
            "errors": errors,
        }
        if errors:
            invalid_rows.append(enriched)
        else:
            valid_rows.append(enriched)

    assign_occurrence_indexes(valid_rows, attendance_occurrence_base_key)
    for row in valid_rows:
        row["hash"] = attendance_row_hash(row["payload"])

    return {
        "sheet_name": sheet_name,
        "headers": headers,
        "valid_rows": valid_rows,
        "invalid_rows": invalid_rows,
        "footer_rows": footer_rows,
    }


def validate_sales_rows(uploaded_file):
    uploaded_file.seek(0)
    sheet_name, parsed_rows = load_first_sheet_rows(uploaded_file)
    headers, rows = table_from_rows(parsed_rows)

    valid_rows = []
    invalid_rows = []
    footer_rows = []
    for row in rows:
        if clean_value(row["payload"].get("Fecha de Venta")).casefold() in ("total", "totales"):
            footer_rows.append(row)
            continue

        raw_payload = dict(row["payload"])
        payload = {key: clean_value(value) for key, value in row["payload"].items()}
        errors = []
        sale_date = parse_excel_date(payload.get("Fecha de Venta"))
        item_price = parse_number(payload.get("Precio del artículo (excluyendo impuestos)"))
        quantity = parse_number(payload.get("Cantidad"))
        subtotal = parse_number(payload.get("Sub-total (excluyendo impuestos)"))
        discount_percent = parse_number(payload.get("Descuento en %"))
        discount_amount = parse_number(payload.get("Cantidad de descuento"))
        tax = parse_number(payload.get("Impuesto"))
        item_total = parse_number(payload.get("Total de artículos"))
        paid_total = parse_number(payload.get("Total Pagado con Método de Pago"))

        if not sale_date:
            errors.append("Invalid Fecha de Venta")
        if not payload.get("ID del Cliente"):
            errors.append("Missing ID del Cliente")
        if not payload.get("Cliente"):
            errors.append("Missing Cliente")
        if not payload.get("No. de Venta"):
            errors.append("Missing No. de Venta")
        if not payload.get("Nombre del artículo"):
            errors.append("Missing Nombre del artículo")
        for label, value in (
            ("Precio del artículo (excluyendo impuestos)", item_price),
            ("Cantidad", quantity),
            ("Sub-total (excluyendo impuestos)", subtotal),
            ("Descuento en %", discount_percent),
            ("Cantidad de descuento", discount_amount),
            ("Impuesto", tax),
            ("Total de artículos", item_total),
            ("Total Pagado con Método de Pago", paid_total),
        ):
            if value is None:
                errors.append(f"Invalid {label}")

        payload["_sale_date"] = sale_date.isoformat() if sale_date else None
        payload["_item_price"] = item_price
        payload["_quantity"] = quantity
        payload["_subtotal"] = subtotal
        payload["_discount_percent"] = discount_percent
        payload["_discount_amount"] = discount_amount
        payload["_tax"] = tax
        payload["_item_total"] = item_total
        payload["_paid_total"] = paid_total

        enriched = {
            "row_number": row["row_number"],
            "hash": row_hash(payload),
            "payload": payload,
            "raw_payload": raw_payload,
            "errors": errors,
        }
        if errors:
            invalid_rows.append(enriched)
        else:
            valid_rows.append(enriched)

    return {
        "sheet_name": sheet_name,
        "headers": headers,
        "valid_rows": valid_rows,
        "invalid_rows": invalid_rows,
        "footer_rows": footer_rows,
    }


def preview_sales_report(uploaded_file, site):
    rows = validate_sales_rows(uploaded_file)
    allowed_headers = SALES_REQUIRED_HEADERS + SALES_OPTIONAL_HEADERS
    missing_headers = [header for header in SALES_REQUIRED_HEADERS if header not in rows["headers"]]
    extra_headers = [header for header in rows["headers"] if header not in allowed_headers]
    hash_counts = Counter(row["hash"] for row in rows["valid_rows"])
    duplicate_groups = sum(1 for count in hash_counts.values() if count > 1)
    duplicate_extra_rows = sum(count - 1 for count in hash_counts.values() if count > 1)
    date_values = [
        parse_excel_date(row["payload"].get("Fecha de Venta"))
        for row in rows["valid_rows"]
        if parse_excel_date(row["payload"].get("Fecha de Venta"))
    ]
    sample_fields = [
        "Fecha de Venta",
        "ID del Cliente",
        "Cliente",
        "No. de Venta",
        "Nombre del artículo",
        "Localidad",
        "Forma de Pago",
        "Total de artículos",
    ]
    repeated_samples = repeated_row_samples(rows["valid_rows"], sample_fields)
    assign_occurrence_indexes(rows["valid_rows"], lambda payload: sale_natural_key(site, payload))

    return {
        "report_type": SALES_REPORT_TYPE,
        "sheet_name": rows["sheet_name"],
        "headers": rows["headers"],
        "missing_headers": missing_headers,
        "extra_headers": extra_headers,
        "is_valid_schema": not missing_headers,
        "row_counts": {
            "raw_rows": len(rows["valid_rows"]) + len(rows["invalid_rows"]) + len(rows["footer_rows"]),
            "data_rows": len(rows["valid_rows"]) + len(rows["invalid_rows"]),
            "footer_rows": len(rows["footer_rows"]),
            "valid_rows": len(rows["valid_rows"]),
            "invalid_rows": len(rows["invalid_rows"]),
            "duplicate_groups": duplicate_groups,
            "duplicate_extra_rows": duplicate_extra_rows,
        },
        "date_range": {
            "from": min(date_values).isoformat() if date_values else None,
            "to": max(date_values).isoformat() if date_values else None,
        },
        "sales": {
            "gross_item_total": round(sum(row["payload"]["_item_total"] for row in rows["valid_rows"]), 2),
            "paid_total": round(sum(row["payload"]["_paid_total"] for row in rows["valid_rows"]), 2),
            "discount_total": round(sum(row["payload"]["_discount_amount"] for row in rows["valid_rows"]), 2),
            "tax_total": round(sum(row["payload"]["_tax"] for row in rows["valid_rows"]), 2),
            "sale_count": len({row["payload"].get("No. de Venta") for row in rows["valid_rows"]}),
        },
        "revenue": {
            "total": round(sum(row["payload"]["_paid_total"] for row in rows["valid_rows"]), 2),
            "zero_revenue_rows": sum(row["payload"]["_paid_total"] == 0 for row in rows["valid_rows"]),
        },
        "lookup_preview": build_sales_lookup_preview(site, rows["valid_rows"]),
        "data_quality": {
            "requires_review": False,
            "repeated_row_samples": repeated_samples,
            "natural_key_collision_samples": natural_key_collision_samples(
                rows["valid_rows"],
                lambda payload: sale_natural_key(site, payload),
                sample_fields,
            ),
            "import_impact": current_record_impact(
                rows["valid_rows"],
                SaleLine,
                lambda payload: sale_natural_key(site, payload),
            ),
        },
        "invalid_row_samples": rows["invalid_rows"][:10],
        "sample_rows": rows["valid_rows"][:5],
    }


def sale_natural_key(site, payload):
    return hash_parts([
        site.id,
        payload.get("_occurrence_index"),
        payload.get("ID del Cliente"),
        payload.get("_sale_date"),
        payload.get("No. de Venta"),
        payload.get("Nombre del artículo"),
        payload.get("Computación #"),
        payload.get("Forma de Pago"),
        payload.get("_item_total"),
        payload.get("_paid_total"),
    ])


def sale_snapshot(payload, related):
    return {
        "site_id": related["site"].id,
        "client_id": related["client"].id,
        "studio_id": related["studio"].id if related["studio"] else None,
        "payment_method_id": related["payment_method"].id if related["payment_method"] else None,
        "occurrence_index": payload.get("_occurrence_index"),
        "sale_date": payload.get("_sale_date"),
        "sale_number": payload.get("No. de Venta"),
        "item_name": payload.get("Nombre del artículo"),
        "computation_number": payload.get("Computación #"),
        "sale_notes": payload.get("Notas de Venta"),
        "item_notes": payload.get("Notas"),
        "color": payload.get("Color"),
        "size": payload.get("Tamaño"),
        "item_price": decimal_string(payload.get("_item_price")),
        "quantity": decimal_string(payload.get("_quantity")),
        "subtotal": decimal_string(payload.get("_subtotal")),
        "discount_percent": decimal_string(payload.get("_discount_percent")),
        "discount_amount": decimal_string(payload.get("_discount_amount")),
        "tax": decimal_string(payload.get("_tax")),
        "item_total": decimal_string(payload.get("_item_total")),
        "paid_total": decimal_string(payload.get("_paid_total")),
    }


@transaction.atomic
@batch_source_changes
def import_sales_report(uploaded_file, site, uploaded_by=None):
    preview = preview_sales_report(uploaded_file, site)
    if not preview["is_valid_schema"]:
        raise ValueError(f"Missing required headers: {', '.join(preview['missing_headers'])}")

    report_import = ReportImport.objects.create(
        report_type=SALES_REPORT_TYPE,
        source_system="mindbody",
        file_name=getattr(uploaded_file, "name", "uploaded.xlsx"),
        status=ReportImport.STATUS_PROCESSING,
        total_rows=preview["row_counts"]["data_rows"],
        valid_rows=preview["row_counts"]["valid_rows"],
        error_rows=preview["row_counts"]["invalid_rows"],
        uploaded_by=uploaded_by,
    )
    stats = {
        "report_import_id": report_import.id,
        "raw_rows_created": 0,
        "sale_lines_created": 0,
        "sale_lines_changed": 0,
        "sale_lines_identical": 0,
        "natural_key_collisions": 0,
        "versions_created": 0,
        "new_lookups": {"clients": 0, "studios": 0, "payment_methods": 0},
    }
    rows_to_import = validate_sales_rows(uploaded_file)
    assign_occurrence_indexes(rows_to_import["valid_rows"], lambda payload: sale_natural_key(site, payload))
    current_candidates = {}
    lookup_cache = {}

    for row in rows_to_import["valid_rows"]:
        payload = row["payload"]
        client, created = get_or_create_scoped_cached(
            lookup_cache,
            Client,
            site,
            payload.get("Cliente"),
            mindbody_id=payload.get("ID del Cliente"),
        )
        stats["new_lookups"]["clients"] += int(created)
        studio, created = get_or_create_scoped_cached(lookup_cache, Studio, site, payload.get("Localidad"))
        stats["new_lookups"]["studios"] += int(created)
        payment_method, created = get_or_create_scoped_cached(
            lookup_cache,
            PaymentMethod,
            site,
            payload.get("Forma de Pago"),
        )
        stats["new_lookups"]["payment_methods"] += int(created)

        raw_row = SaleRawRow.objects.create(
            report_import=report_import,
            site=site,
            row_number=row["row_number"],
            row_hash=row["hash"],
            raw_payload=row["raw_payload"],
            normalized_payload=payload,
            is_valid=True,
            validation_errors=[],
        )
        stats["raw_rows_created"] += 1
        related = {"site": site, "client": client, "studio": studio, "payment_method": payment_method}
        current_candidates[sale_natural_key(site, payload)] = {
            "row": row,
            "payload": payload,
            "raw_row": raw_row,
            "related": related,
        }

    for natural_key, candidate in current_candidates.items():
        row = candidate["row"]
        payload = candidate["payload"]
        raw_row = candidate["raw_row"]
        related = candidate["related"]
        snapshot = sale_snapshot(payload, related)
        sale_line = SaleLine.objects.filter(natural_key=natural_key).first()
        previous_snapshot = None
        if sale_line:
            previous_version = sale_line.versions.order_by("-created_at").first()
            previous_snapshot = previous_version.snapshot if previous_version else None

        changes = changed_fields(previous_snapshot, snapshot)
        values = {
            "site": site,
            "current_row_hash": row["hash"],
            "client": related["client"],
            "studio": related["studio"],
            "payment_method": related["payment_method"],
            "sale_date": payload["_sale_date"],
            "sale_number": payload.get("No. de Venta") or "",
            "item_name": payload.get("Nombre del artículo") or "",
            "computation_number": payload.get("Computación #"),
            "sale_notes": payload.get("Notas de Venta"),
            "item_notes": payload.get("Notas"),
            "color": payload.get("Color"),
            "size": payload.get("Tamaño"),
            "item_price": money(payload.get("_item_price")),
            "quantity": money(payload.get("_quantity")),
            "subtotal": money(payload.get("_subtotal")),
            "discount_percent": money(payload.get("_discount_percent")),
            "discount_amount": money(payload.get("_discount_amount")),
            "tax": money(payload.get("_tax")),
            "item_total": money(payload.get("_item_total")),
            "paid_total": money(payload.get("_paid_total")),
            "last_seen_import": report_import,
            "source_raw_row": raw_row,
        }

        if not sale_line:
            sale_line = SaleLine.objects.create(
                natural_key=natural_key,
                first_seen_import=report_import,
                **values,
            )
            stats["sale_lines_created"] += 1
            changes = list(snapshot.keys())
        elif sale_line.current_row_hash == row["hash"]:
            sale_line.last_seen_import = report_import
            sale_line.source_raw_row = raw_row
            sale_line.save(update_fields=["last_seen_import", "source_raw_row", "updated_at"])
            stats["sale_lines_identical"] += 1
        else:
            for field, value in values.items():
                setattr(sale_line, field, value)
            sale_line.save()
            stats["sale_lines_changed"] += 1

        if changes or not previous_snapshot:
            SaleLineVersion.objects.create(
                sale_line=sale_line,
                report_import=report_import,
                raw_row=raw_row,
                row_hash=row["hash"],
                changed_fields=changes,
                snapshot=snapshot,
            )
            stats["versions_created"] += 1

    stats["natural_key_collisions"] = len(rows_to_import["valid_rows"]) - len(current_candidates)

    for row in rows_to_import["invalid_rows"]:
        SaleRawRow.objects.create(
            report_import=report_import,
            site=site,
            row_number=row["row_number"],
            row_hash=row["hash"],
            raw_payload=row["raw_payload"],
            normalized_payload=row["payload"],
            is_valid=False,
            validation_errors=row["errors"],
        )
        stats["raw_rows_created"] += 1

    report_import.status = ReportImport.STATUS_COMPLETED
    report_import.processed_at = timezone.now()
    report_import.save(update_fields=["status", "processed_at"])
    return {"preview": preview, "import": stats}


def validate_sales_by_service_rows(uploaded_file):
    uploaded_file.seek(0)
    sheet_name, parsed_rows = load_first_sheet_rows(uploaded_file)
    headers, rows = table_from_rows(parsed_rows)

    valid_rows = []
    invalid_rows = []
    footer_rows = []
    for row in rows:
        if clean_value(row["payload"].get("Nombre")).casefold() in ("total", "totales"):
            footer_rows.append(row)
            continue

        raw_payload = dict(row["payload"])
        payload = {key: clean_value(value) for key, value in row["payload"].items()}
        errors = []
        sale_date = parse_excel_date(payload.get("Fecha de Venta"))
        activation_date = parse_excel_date(payload.get("Fecha de activación"))
        expiration_date = parse_excel_date(payload.get("Fecha de Expiración"))
        activation_offset = parse_int(payload.get("Días de activación de compensación"))
        total_amount = parse_number(payload.get("Cantidad total"))
        cash_equivalent = parse_number(payload.get("Equivalente en efectivo"))
        non_cash_equivalent = parse_number(payload.get("No equivalente de efectivo"))
        quantity = parse_number(payload.get("Cantidad"))

        if not payload.get("Nombre"):
            errors.append("Missing Nombre")
        if not payload.get("ID del Cliente"):
            errors.append("Missing ID del Cliente")
        if not payload.get("Cliente"):
            errors.append("Missing Cliente")
        if not sale_date:
            errors.append("Invalid Fecha de Venta")
        for label, value in (
            ("Cantidad total", total_amount),
            ("Equivalente en efectivo", cash_equivalent),
            ("No equivalente de efectivo", non_cash_equivalent),
            ("Cantidad", quantity),
        ):
            if value is None:
                errors.append(f"Invalid {label}")

        payload["_sale_date"] = sale_date.isoformat() if sale_date else None
        payload["_activation_date"] = activation_date.isoformat() if activation_date else None
        payload["_expiration_date"] = expiration_date.isoformat() if expiration_date else None
        payload["_activation_offset_days"] = activation_offset
        payload["_total_amount"] = total_amount
        payload["_cash_equivalent"] = cash_equivalent
        payload["_non_cash_equivalent"] = non_cash_equivalent
        payload["_quantity"] = quantity

        enriched = {
            "row_number": row["row_number"],
            "hash": row_hash(payload),
            "payload": payload,
            "raw_payload": raw_payload,
            "errors": errors,
        }
        if errors:
            invalid_rows.append(enriched)
        else:
            valid_rows.append(enriched)

    return {
        "sheet_name": sheet_name,
        "headers": headers,
        "valid_rows": valid_rows,
        "invalid_rows": invalid_rows,
        "footer_rows": footer_rows,
    }


def preview_sales_by_service_report(uploaded_file, site, studio=None):
    if not studio:
        raise ValueError("Studio is required for Sales by Service imports.")
    rows = validate_sales_by_service_rows(uploaded_file)
    missing_headers = [header for header in SALES_BY_SERVICE_REQUIRED_HEADERS if header not in rows["headers"]]
    extra_headers = [header for header in rows["headers"] if header not in SALES_BY_SERVICE_REQUIRED_HEADERS]
    hash_counts = Counter(row["hash"] for row in rows["valid_rows"])
    duplicate_groups = sum(1 for count in hash_counts.values() if count > 1)
    duplicate_extra_rows = sum(count - 1 for count in hash_counts.values() if count > 1)
    sale_dates = [
        parse_excel_date(row["payload"].get("Fecha de Venta"))
        for row in rows["valid_rows"]
        if parse_excel_date(row["payload"].get("Fecha de Venta"))
    ]
    expiration_dates = [
        parse_excel_date(row["payload"].get("Fecha de Expiración"))
        for row in rows["valid_rows"]
        if parse_excel_date(row["payload"].get("Fecha de Expiración"))
    ]
    sample_fields = [
        "Nombre",
        "ID del Cliente",
        "Cliente",
        "Categoría",
        "Fecha de Venta",
        "Fecha de activación",
        "Fecha de Expiración",
        "Cantidad total",
    ]
    repeated_samples = repeated_row_samples(rows["valid_rows"], sample_fields)
    assign_occurrence_indexes(
        rows["valid_rows"],
        lambda payload: service_purchase_natural_key(site, payload, studio),
    )

    return {
        "report_type": SALES_BY_SERVICE_REPORT_TYPE,
        "import_context": {
            "site_id": site.id,
            "site": site.name,
            "studio_id": studio.id,
            "studio": studio.name,
        },
        "sheet_name": rows["sheet_name"],
        "headers": rows["headers"],
        "missing_headers": missing_headers,
        "extra_headers": extra_headers,
        "is_valid_schema": not missing_headers,
        "row_counts": {
            "raw_rows": len(rows["valid_rows"]) + len(rows["invalid_rows"]) + len(rows["footer_rows"]),
            "data_rows": len(rows["valid_rows"]) + len(rows["invalid_rows"]),
            "footer_rows": len(rows["footer_rows"]),
            "valid_rows": len(rows["valid_rows"]),
            "invalid_rows": len(rows["invalid_rows"]),
            "duplicate_groups": duplicate_groups,
            "duplicate_extra_rows": duplicate_extra_rows,
        },
        "date_range": {
            "from": min(sale_dates).isoformat() if sale_dates else None,
            "to": max(sale_dates).isoformat() if sale_dates else None,
        },
        "service_expiration_range": {
            "from": min(expiration_dates).isoformat() if expiration_dates else None,
            "to": max(expiration_dates).isoformat() if expiration_dates else None,
        },
        "services": {
            "purchase_count": len(rows["valid_rows"]),
            "total_amount": round(sum(row["payload"]["_total_amount"] for row in rows["valid_rows"]), 2),
            "cash_equivalent": round(sum(row["payload"]["_cash_equivalent"] for row in rows["valid_rows"]), 2),
            "non_cash_equivalent": round(sum(row["payload"]["_non_cash_equivalent"] for row in rows["valid_rows"]), 2),
            "quantity": round(sum(row["payload"]["_quantity"] for row in rows["valid_rows"]), 2),
        },
        "revenue": {
            "total": round(sum(row["payload"]["_total_amount"] for row in rows["valid_rows"]), 2),
            "zero_revenue_rows": sum(row["payload"]["_total_amount"] == 0 for row in rows["valid_rows"]),
        },
        "lookup_preview": build_service_purchase_lookup_preview(site, rows["valid_rows"]),
        "data_quality": {
            "requires_review": False,
            "repeated_row_samples": repeated_samples,
            "natural_key_collision_samples": natural_key_collision_samples(
                rows["valid_rows"],
                lambda payload: service_purchase_natural_key(site, payload, studio),
                sample_fields,
            ),
            "import_impact": service_purchase_import_impact(site, studio, rows["valid_rows"]),
        },
        "invalid_row_samples": rows["invalid_rows"][:10],
        "sample_rows": rows["valid_rows"][:5],
    }


def service_purchase_natural_key(site, payload, studio=None):
    return hash_parts([
        site.id,
        studio.id if studio else "",
        payload.get("_occurrence_index"),
        payload.get("ID del Cliente"),
        payload.get("Nombre"),
        payload.get("_sale_date"),
        payload.get("_total_amount"),
        payload.get("_quantity"),
    ])


def service_purchase_stable_key(site, payload, studio=None):
    return hash_parts([
        site.id,
        studio.id if studio else "",
        payload.get("ID del Cliente"),
        payload.get("Nombre"),
        payload.get("_sale_date"),
        payload.get("_total_amount"),
        payload.get("_quantity"),
    ])


def service_purchase_snapshot(payload, related):
    return {
        "site_id": related["site"].id,
        "studio_id": related["studio"].id if related.get("studio") else None,
        "client_id": related["client"].id,
        "service_category_id": related["service_category"].id if related["service_category"] else None,
        "pricing_option_id": related["pricing_option"].id,
        "occurrence_index": payload.get("_occurrence_index"),
        "sale_date": payload.get("_sale_date"),
        "activation_date": payload.get("_activation_date"),
        "expiration_date": payload.get("_expiration_date"),
        "activation_offset_days": payload.get("_activation_offset_days"),
        "total_amount": decimal_string(payload.get("_total_amount")),
        "cash_equivalent": decimal_string(payload.get("_cash_equivalent")),
        "non_cash_equivalent": decimal_string(payload.get("_non_cash_equivalent")),
        "quantity": decimal_string(payload.get("_quantity")),
    }


def service_purchase_import_impact(site, studio, valid_rows):
    client_ids = {
        clean_value(row["payload"].get("ID del Cliente"))
        for row in valid_rows
    }
    option_names = {
        clean_value(row["payload"].get("Nombre"))
        for row in valid_rows
    }
    clients = {
        str(client.mindbody_id): client.id
        for client in Client.objects.filter(site=site, mindbody_id__in=client_ids)
    }
    options = {
        option.name: option.id
        for option in PricingOption.objects.filter(site=site, name__in=option_names)
    }
    existing_groups = {}
    for purchase in ServicePurchase.objects.filter(
        site=site,
        studio=studio,
        client_id__in=clients.values(),
        pricing_option_id__in=options.values(),
    ).order_by("id"):
        key = (
            purchase.client_id,
            purchase.pricing_option_id,
            purchase.sale_date.isoformat(),
            decimal_string(purchase.total_amount),
            decimal_string(purchase.quantity),
        )
        existing_groups.setdefault(key, []).append(purchase)

    candidate_groups = {}
    unresolved_rows = 0
    for row in valid_rows:
        payload = row["payload"]
        client_id = clients.get(str(payload.get("ID del Cliente")))
        option_id = options.get(payload.get("Nombre"))
        if not client_id or not option_id:
            unresolved_rows += 1
            continue
        key = (
            client_id,
            option_id,
            payload.get("_sale_date"),
            decimal_string(payload.get("_total_amount")),
            decimal_string(payload.get("_quantity")),
        )
        candidate_groups.setdefault(key, []).append(row)

    impact = {
        "raw_rows_to_save": len(valid_rows),
        "current_records_to_create": unresolved_rows,
        "current_records_to_update": 0,
        "current_records_unchanged": 0,
        "current_records_in_file": len(valid_rows),
        "natural_key_collisions": 0,
        "ambiguous_rows": 0,
    }
    for key, candidates in candidate_groups.items():
        remaining_existing = list(existing_groups.get(key, []))
        remaining_candidates = []
        for row in candidates:
            payload = row["payload"]
            exact = next(
                (
                    purchase
                    for purchase in remaining_existing
                    if (
                        purchase.activation_date.isoformat()
                        if purchase.activation_date
                        else None
                    ) == payload.get("_activation_date")
                    and (
                        purchase.expiration_date.isoformat()
                        if purchase.expiration_date
                        else None
                    ) == payload.get("_expiration_date")
                ),
                None,
            )
            if exact:
                if exact.current_row_hash == row["hash"]:
                    impact["current_records_unchanged"] += 1
                else:
                    impact["current_records_to_update"] += 1
                remaining_existing.remove(exact)
            else:
                remaining_candidates.append(row)

        if len(remaining_candidates) == 1 and len(remaining_existing) == 1:
            impact["current_records_to_update"] += 1
        elif not remaining_existing:
            impact["current_records_to_create"] += len(remaining_candidates)
        else:
            impact["ambiguous_rows"] += len(remaining_candidates)
    return impact


@transaction.atomic
@batch_source_changes
def import_sales_by_service_report(uploaded_file, site, uploaded_by=None, studio=None):
    if not studio:
        raise ValueError("Studio is required for Sales by Service imports.")
    if studio.site_id != site.id:
        raise ValueError("Selected studio does not belong to the selected site.")
    # Serialize imports and manual decisions for the same studio.
    Studio.objects.select_for_update().get(pk=studio.pk)
    preview = preview_sales_by_service_report(uploaded_file, site, studio=studio)
    if not preview["is_valid_schema"]:
        raise ValueError(f"Missing required headers: {', '.join(preview['missing_headers'])}")

    report_import = ReportImport.objects.create(
        report_type=SALES_BY_SERVICE_REPORT_TYPE,
        source_system="mindbody",
        file_name=getattr(uploaded_file, "name", "uploaded.xlsx"),
        status=ReportImport.STATUS_PROCESSING,
        total_rows=preview["row_counts"]["data_rows"],
        valid_rows=preview["row_counts"]["valid_rows"],
        error_rows=preview["row_counts"]["invalid_rows"],
        uploaded_by=uploaded_by,
        studio=studio,
    )
    stats = {
        "report_import_id": report_import.id,
        "raw_rows_created": 0,
        "service_purchases_created": 0,
        "service_purchases_changed": 0,
        "service_purchases_identical": 0,
        "service_purchase_ambiguous_rows": 0,
        "natural_key_collisions": 0,
        "service_purchase_pending_rows": 0,
        "service_purchase_ignored_rows": 0,
        "versions_created": 0,
        "new_lookups": {"clients": 0, "service_categories": 0, "pricing_options": 0},
    }
    rows_to_import = validate_sales_by_service_rows(uploaded_file)
    assign_occurrence_indexes(
        rows_to_import["valid_rows"],
        lambda payload: service_purchase_stable_key(site, payload, studio),
    )
    current_candidates = []
    lookup_cache = {}

    for row in rows_to_import["valid_rows"]:
        payload = row["payload"]
        client, created = get_or_create_scoped_cached(
            lookup_cache,
            Client,
            site,
            payload.get("Cliente"),
            mindbody_id=payload.get("ID del Cliente"),
            phone=payload.get("Teléfono particular"),
        )
        stats["new_lookups"]["clients"] += int(created)
        service_category, created = get_or_create_scoped_cached(
            lookup_cache,
            ServiceCategory,
            site,
            payload.get("Categoría"),
        )
        stats["new_lookups"]["service_categories"] += int(created)
        pricing_option, created = get_or_create_scoped_cached(
            lookup_cache,
            PricingOption,
            site,
            payload.get("Nombre"),
            service_category=service_category,
        )
        stats["new_lookups"]["pricing_options"] += int(created)

        raw_row = ServicePurchaseRawRow.objects.create(
            report_import=report_import,
            site=site,
            studio=studio,
            row_number=row["row_number"],
            row_hash=row["hash"],
            raw_payload=row["raw_payload"],
            normalized_payload=payload,
            is_valid=True,
            validation_errors=[],
        )
        stats["raw_rows_created"] += 1
        related = {
            "site": site,
            "studio": studio,
            "client": client,
            "service_category": service_category,
            "pricing_option": pricing_option,
        }
        current_candidates.append({
            "natural_key": service_purchase_natural_key(site, payload, studio),
            "row": row,
            "payload": payload,
            "raw_row": raw_row,
            "related": related,
        })

    from .purchase_matching import attach_review_fingerprints, queue_purchase_review, apply_purchase_candidate

    attach_review_fingerprints(current_candidates)
    remembered = {
        review.fingerprint: review
        for review in ServicePurchaseMatchReview.objects.filter(
            fingerprint__in=[candidate["review_fingerprint"] for candidate in current_candidates]
        ).select_related("purchase")
    }
    remembered_matches = []
    automatic_candidates = []
    reserved_purchase_ids = set()
    for candidate in current_candidates:
        review = remembered.get(candidate["review_fingerprint"])
        if not review:
            automatic_candidates.append(candidate)
            continue
        review.source_rows.add(candidate["raw_row"])
        review.latest_raw_row = candidate["raw_row"]
        review.save(update_fields=["latest_raw_row", "updated_at"])
        if review.status == "ignore":
            stats["service_purchase_ignored_rows"] += 1
        elif review.status == "pending":
            stats["service_purchase_pending_rows"] += 1
        elif (
            review.purchase_id and review.purchase_id not in reserved_purchase_ids
            and review.purchase.site_id == site.id
            and review.purchase.studio_id == studio.id
            and review.purchase.client_id == candidate["related"]["client"].id
        ):
            candidate["service_purchase"] = review.purchase
            remembered_matches.append(candidate)
            reserved_purchase_ids.add(review.purchase_id)
        else:
            queue_purchase_review(candidate, "previous_match_unavailable")
            stats["service_purchase_pending_rows"] += 1

    grouped_candidates = {}
    for candidate in automatic_candidates:
        payload = candidate["payload"]
        related = candidate["related"]
        group_key = (
            related["site"].id,
            related["studio"].id if related.get("studio") else None,
            related["client"].id,
            related["pricing_option"].id,
            payload["_sale_date"],
            decimal_string(payload.get("_total_amount")),
            decimal_string(payload.get("_quantity")),
        )
        grouped_candidates.setdefault(group_key, []).append(candidate)

    matched_candidates = remembered_matches[:]
    ambiguous_candidates = []
    for group_key, candidates in grouped_candidates.items():
        site_key, studio_key, client_key, option_key, sale_date, total_amount, quantity = group_key
        existing = list(
            ServicePurchase.objects.filter(
                site_id=site_key,
                studio_id=studio_key,
                client_id=client_key,
                pricing_option_id=option_key,
                sale_date=sale_date,
                total_amount=money(total_amount),
                quantity=money(quantity),
            ).exclude(id__in=reserved_purchase_ids).order_by("id")
        )
        remaining_existing = existing[:]
        remaining_candidates = []
        for candidate in candidates:
            payload = candidate["payload"]
            exact = next(
                (
                    purchase
                    for purchase in remaining_existing
                    if (
                        purchase.activation_date.isoformat()
                        if purchase.activation_date
                        else None
                    ) == payload.get("_activation_date")
                    and (
                        purchase.expiration_date.isoformat()
                        if purchase.expiration_date
                        else None
                    ) == payload.get("_expiration_date")
                ),
                None,
            )
            if exact:
                candidate["service_purchase"] = exact
                remaining_existing.remove(exact)
                matched_candidates.append(candidate)
            else:
                remaining_candidates.append(candidate)

        if len(remaining_candidates) == 1 and len(remaining_existing) == 1:
            remaining_candidates[0]["service_purchase"] = remaining_existing[0]
            matched_candidates.append(remaining_candidates[0])
        elif not remaining_existing:
            matched_candidates.extend(remaining_candidates)
        elif remaining_candidates:
            ambiguous_candidates.extend(remaining_candidates)

    stats["service_purchase_ambiguous_rows"] = len(ambiguous_candidates)
    for candidate in ambiguous_candidates:
        queue_purchase_review(candidate, "ambiguous_match")
        stats["service_purchase_pending_rows"] += 1

    for candidate in matched_candidates:
        try:
            # A savepoint keeps an expected uniqueness conflict from aborting
            # the rest of this upload. Other database errors still abort it.
            with transaction.atomic():
                outcome, versions = apply_purchase_candidate(candidate, report_import)
            stats[f"service_purchases_{outcome}"] += 1
            stats["versions_created"] += versions
        except IntegrityError as exc:
            constraint = getattr(getattr(exc.__cause__, "diag", None), "constraint_name", "")
            if constraint != "core_data_servicepurchase_natural_key_key" and "core_data_servicepurchase.natural_key" not in str(exc):
                raise
            queue_purchase_review(candidate, "identifier_conflict")
            stats["natural_key_collisions"] += 1
            stats["service_purchase_pending_rows"] += 1

    for row in rows_to_import["invalid_rows"]:
        ServicePurchaseRawRow.objects.create(
            report_import=report_import,
            site=site,
            studio=studio,
            row_number=row["row_number"],
            row_hash=row["hash"],
            raw_payload=row["raw_payload"],
            normalized_payload=row["payload"],
            is_valid=False,
            validation_errors=row["errors"],
        )
        stats["raw_rows_created"] += 1

    report_import.status = (
        ReportImport.STATUS_NEEDS_REVIEW if stats["service_purchase_pending_rows"]
        else ReportImport.STATUS_COMPLETED
    )
    stats["status"] = report_import.status
    report_import.processed_at = timezone.now()
    report_import.save(update_fields=["status", "processed_at"])
    return {"preview": preview, "import": stats}


def preview_report(uploaded_file, site, report_type, options=None):
    options = options or {}
    if report_type == ATTENDANCE_REPORT_TYPE:
        return preview_attendance_report(uploaded_file, site)
    if report_type == SALES_REPORT_TYPE:
        return preview_sales_report(uploaded_file, site)
    if report_type == SALES_BY_SERVICE_REPORT_TYPE:
        return preview_sales_by_service_report(uploaded_file, site, studio=options.get("studio"))
    if report_type == TRAINER_AVAILABILITY_REPORT_TYPE:
        return preview_trainer_availability_report(uploaded_file, site)
    raise ValueError(f"Unsupported report_type. Supported: {', '.join(SUPPORTED_REPORT_TYPES)}.")


def import_report(uploaded_file, site, report_type, uploaded_by=None, options=None):
    options = options or {}
    if report_type == ATTENDANCE_REPORT_TYPE:
        return import_attendance_report(uploaded_file, site, uploaded_by=uploaded_by)
    if report_type == SALES_REPORT_TYPE:
        return import_sales_report(uploaded_file, site, uploaded_by=uploaded_by)
    if report_type == SALES_BY_SERVICE_REPORT_TYPE:
        return import_sales_by_service_report(
            uploaded_file,
            site,
            uploaded_by=uploaded_by,
            studio=options.get("studio"),
        )
    if report_type == TRAINER_AVAILABILITY_REPORT_TYPE:
        return import_trainer_availability_report(
            uploaded_file,
            site,
            uploaded_by=uploaded_by,
            room_capacities=options.get("room_capacities"),
        )
    raise ValueError(f"Unsupported report_type. Supported: {', '.join(SUPPORTED_REPORT_TYPES)}.")
