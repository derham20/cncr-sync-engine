FIELDS = (
    "company_name", "rc_number", "legal_form", "nif", "nis", "wilaya",
    "address", "activities", "registration_date", "company_status", "source_url",
)


def normalize_rc(value: str | None) -> str | None:
    if not value:
        return None
    return "".join(value.upper().split()) or None


def validate(company: dict) -> str | None:
    """Return a reason the record cannot be saved, or None if it is valid."""
    if not company.get("company_name"):
        return "missing company name"
    if not normalize_rc(company.get("rc_number")):
        return "missing RC number"
    if not company.get("source_url"):
        return "missing source URL"
    return None
