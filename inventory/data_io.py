"""Import products from CSV. Every row is valid, or nothing is saved."""
import csv
import io
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Product


class ImportErrors(Exception):
    def __init__(self, errors):
        super().__init__(errors)
        self.errors = errors


@transaction.atomic
def import_products(business, raw):
    """Columns: name (required), sku, category, unit, reorder_level."""
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error):
        raise ImportErrors(["The file is not a UTF-8 CSV file."])
    headers = [h.strip().lower() for h in reader.fieldnames or []]
    if "name" not in headers or not rows:
        raise ImportErrors(["The file needs a 'name' column and at least one row."])
    reader.fieldnames = headers

    errors, seen, added, updated = [], set(), 0, 0
    for number, row in enumerate(rows, start=2):
        data = {k: (v or "").strip() for k, v in row.items() if k}
        name = data.get("name", "")
        if name.lower() in seen:
            errors.append(f"Line {number}: {name} appears twice.")
            continue
        seen.add(name.lower())
        product = Product.objects.filter(business=business, name__iexact=name).first()
        is_new = product is None
        product = product or Product(business=business, name=name)
        for field in ("sku", "category"):
            if data.get(field):
                setattr(product, field, data[field])
        unit = data.get("unit", "").lower()
        if unit:
            if not is_new and unit != product.unit and product.batches.exists():
                errors.append(f"Line {number}: the unit cannot change once stock exists.")
                continue
            product.unit = unit
        try:
            if data.get("reorder_level"):
                product.reorder_level = Decimal(data["reorder_level"])
            product.full_clean()
        except InvalidOperation:
            errors.append(f"Line {number}: reorder_level must be a number.")
            continue
        except ValidationError as problem:
            errors.append(f"Line {number}: {' '.join(problem.messages)}")
            continue
        product.save()
        added += is_new
        updated += not is_new
    if errors:
        raise ImportErrors(errors[:20])  # raising rolls back every saved row
    return added, updated