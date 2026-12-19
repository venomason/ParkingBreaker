import re

from django import forms
from django.core.exceptions import ValidationError

US_POSTAL_CODES = frozenset(
    {
        "AL",
        "AK",
        "AZ",
        "AR",
        "CA",
        "CO",
        "CT",
        "DE",
        "DC",
        "FL",
        "GA",
        "HI",
        "ID",
        "IL",
        "IN",
        "IA",
        "KS",
        "KY",
        "LA",
        "ME",
        "MD",
        "MA",
        "MI",
        "MN",
        "MS",
        "MO",
        "MT",
        "NE",
        "NV",
        "NH",
        "NJ",
        "NM",
        "NY",
        "NC",
        "ND",
        "OH",
        "OK",
        "OR",
        "PA",
        "RI",
        "SC",
        "SD",
        "TN",
        "TX",
        "UT",
        "VT",
        "VA",
        "WA",
        "WV",
        "WI",
        "WY",
        "AS",
        "GU",
        "MP",
        "PR",
        "VI",
        "FM",
        "MH",
        "PW",
        "AA",
        "AE",
        "AP",
    }
)

_ZIP5_RE = re.compile(r"^\d{5}$")
_ZIP_PLUS4_RE = re.compile(r"^\d{5}-\d{4}$")
_PHONE_SEP_RE = re.compile(r"^[\d\s().+\-]+$")


def _has_ascii_control_or_newline(value: str) -> bool:
    return any(ord(ch) < 32 for ch in value)


def _clean_required_single_line(value: str, *, max_length: int, field_label: str) -> str:
    value = value.strip()
    if not value:
        raise ValidationError(f"{field_label} is required.")
    if _has_ascii_control_or_newline(value):
        raise ValidationError(f"{field_label} must be a single line without control characters.")
    if len(value) > max_length:
        raise ValidationError(f"{field_label} must be at most {max_length} characters.")
    return value


def _clean_optional_single_line(value: str | None, *, max_length: int, field_label: str) -> str:
    if value is None:
        return ""
    value = value.strip()
    if not value:
        return ""
    if _has_ascii_control_or_newline(value):
        raise ValidationError(f"{field_label} must be a single line without control characters.")
    if len(value) > max_length:
        raise ValidationError(f"{field_label} must be at most {max_length} characters.")
    return value


class AddressForm(forms.Form):
    name = forms.CharField(max_length=70)
    street = forms.CharField(max_length=80)
    city = forms.CharField(max_length=60)
    state = forms.CharField(max_length=2, min_length=2)
    zip = forms.CharField(max_length=10)
    unit = forms.CharField(max_length=40, required=False)
    telephone = forms.CharField(max_length=30, required=False)
    plate = forms.CharField(max_length=12, required=False)
    violation = forms.CharField(max_length=25, required=False)

    def clean_name(self):
        return _clean_required_single_line(self.cleaned_data["name"], max_length=70, field_label="Name")

    def clean_street(self):
        return _clean_required_single_line(
            self.cleaned_data["street"], max_length=80, field_label="Street"
        )

    def clean_city(self):
        return _clean_required_single_line(self.cleaned_data["city"], max_length=60, field_label="City")

    def clean_state(self):
        value = self.cleaned_data["state"].strip()
        if not value:
            raise ValidationError("State is required.")
        if _has_ascii_control_or_newline(value):
            raise ValidationError("State must be a single line without control characters.")
        normalized = value.upper()
        if len(normalized) != 2 or normalized not in US_POSTAL_CODES:
            raise ValidationError("Enter a valid two-letter US state or territory code.")
        return normalized

    def clean_zip(self):
        value = self.cleaned_data["zip"].strip()
        if not value:
            raise ValidationError("Zip is required.")
        if _has_ascii_control_or_newline(value):
            raise ValidationError("Zip must be a single line without control characters.")
        if _ZIP5_RE.match(value):
            return value
        if _ZIP_PLUS4_RE.match(value):
            return value
        raise ValidationError("Enter a valid ZIP code (12345 or 12345-6789).")

    def clean_unit(self):
        return _clean_optional_single_line(
            self.cleaned_data.get("unit"), max_length=40, field_label="Unit"
        )

    def clean_telephone(self):
        raw = self.cleaned_data.get("telephone")
        if raw is None:
            return ""
        value = raw.strip()
        if not value:
            return ""
        if _has_ascii_control_or_newline(value):
            raise ValidationError("Telephone must be a single line without control characters.")
        if not _PHONE_SEP_RE.match(value):
            raise ValidationError("Enter a valid US telephone number.")
        digits = re.sub(r"\D", "", value)
        if len(digits) == 11 and digits.startswith("1"):
            digits = digits[1:]
        if len(digits) != 10:
            raise ValidationError("Enter a valid US telephone number.")
        return digits

    def clean_plate(self):
        value = _clean_optional_single_line(
            self.cleaned_data.get("plate"), max_length=12, field_label="Plate"
        )
        if value:
            return value.upper()
        return value

    def clean_violation(self):
        return _clean_optional_single_line(
            self.cleaned_data.get("violation"), max_length=25, field_label="Violation"
        )


class DriverForm(AddressForm):
    statement = forms.CharField(widget=forms.Textarea(attrs={"rows": 5}))

    def __init__(self, *args, **kwargs):
        from django.conf import settings

        super().__init__(*args, **kwargs)
        self.fields["email"].required = settings.MODE != "demo"
        for key, hint in {
            "name": "name",
            "street": "address-line1",
            "unit": "address-line2",
            "city": "address-level2",
            "state": "address-level1",
            "zip": "postal-code",
            "telephone": "tel",
            "email": "email",
        }.items():
            self.fields[key].widget.attrs["autocomplete"] = hint

    email = forms.EmailField(max_length=254, required=False)

    def clean_email(self):
        from django.conf import settings

        value = (self.cleaned_data.get("email") or "").strip()
        if settings.MODE != "demo" and not value:
            raise ValidationError("A working email address is required.")
        return value

    tier = forms.ChoiceField(choices=(("P2300", "P2300"), ("P3000", "P3000")))
    attested = forms.BooleanField(required=True)
    hardship = forms.BooleanField(required=False)

    def clean_statement(self):
        value = self.cleaned_data["statement"]
        value = value.strip()
        if not value or not value.strip("\n\r\t "):
            raise ValidationError("Statement is required and cannot be whitespace only.")
        for ch in value:
            if ord(ch) < 32 and ch not in "\n\r":
                raise ValidationError("Statement cannot contain control characters.")
        if len(value) < 15:
            raise ValidationError("Statement must be at least 15 characters.")
        if len(value) > 3000:
            raise ValidationError("Statement must be at most 3000 characters.")
        return value

