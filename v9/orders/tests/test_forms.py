from django import forms
from django.test import SimpleTestCase

from orders.forms import AddressForm, DriverForm


def _valid_address_data(**overrides):
    data = {
        "name": "Jane Doe",
        "street": "123 Main St",
        "city": "Springfield",
        "state": "ca",
        "zip": "90210",
        "unit": "",
        "telephone": "",
        "plate": "",
        "violation": "",
    }
    data.update(overrides)
    return data


def _valid_driver_data(**overrides):
    data = _valid_address_data()
    data.update(
        {
            "statement": "I certify the facts stated here are true and complete.",
            "email": "driver@example.com",
            "tier": "P2300",
            "attested": True,
            "hardship": False,
        }
    )
    data.update(overrides)
    return data


class AddressFormTests(SimpleTestCase):
    def test_valid_minimal_happy_path(self):
        form = AddressForm(data=_valid_address_data(telephone="(310) 555-1212", plate="7abc123"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["state"], "CA")
        self.assertEqual(form.cleaned_data["telephone"], "3105551212")
        self.assertEqual(form.cleaned_data["plate"], "7ABC123")

    def test_zip_plus4_and_optional_fields(self):
        form = AddressForm(
            data=_valid_address_data(
                zip="90210-1234",
                unit="Apt 4",
                violation="exp meter",
                telephone="310.555.1212",
            )
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["zip"], "90210-1234")
        self.assertEqual(form.cleaned_data["unit"], "Apt 4")

    def test_rejects_missing_required(self):
        form = AddressForm(data={})
        self.assertFalse(form.is_valid())
        for field in ("name", "street", "city", "state", "zip"):
            self.assertIn(field, form.errors)

    def test_rejects_control_characters_in_single_line_fields(self):
        form = AddressForm(data=_valid_address_data(name="Bad\x01Name"))
        self.assertFalse(form.is_valid())
        self.assertIn("name", form.errors)

    def test_rejects_newline_in_street(self):
        form = AddressForm(data=_valid_address_data(street="123 Main\nSt"))
        self.assertFalse(form.is_valid())
        self.assertIn("street", form.errors)

    def test_rejects_invalid_state(self):
        form = AddressForm(data=_valid_address_data(state="ZZ"))
        self.assertFalse(form.is_valid())
        self.assertIn("state", form.errors)

    def test_rejects_invalid_zip(self):
        form = AddressForm(data=_valid_address_data(zip="9021"))
        self.assertFalse(form.is_valid())
        self.assertIn("zip", form.errors)

    def test_rejects_overlong_name(self):
        form = AddressForm(data=_valid_address_data(name="x" * 71))
        self.assertFalse(form.is_valid())
        self.assertIn("name", form.errors)

    def test_rejects_short_phone_digits(self):
        form = AddressForm(data=_valid_address_data(telephone="555-1212"))
        self.assertFalse(form.is_valid())
        self.assertIn("telephone", form.errors)

    def test_normalizes_phone_with_country_code(self):
        form = AddressForm(data=_valid_address_data(telephone="+1 (310) 555-1212"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["telephone"], "3105551212")


class DriverFormTests(SimpleTestCase):
    def test_valid_happy_path(self):
        form = DriverForm(data=_valid_driver_data())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["tier"], "P2300")
        self.assertTrue(form.cleaned_data["attested"])

    def test_statement_allows_internal_newlines(self):
        form = DriverForm(
            data=_valid_driver_data(
                statement="Line one is long enough.\nLine two completes the minimum."
            )
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_rejects_statement_too_short(self):
        form = DriverForm(data=_valid_driver_data(statement="too short"))
        self.assertFalse(form.is_valid())
        self.assertIn("statement", form.errors)

    def test_rejects_statement_control_character(self):
        form = DriverForm(
            data=_valid_driver_data(statement="Valid start here\x07but bad control char follows.")
        )
        self.assertFalse(form.is_valid())
        self.assertIn("statement", form.errors)

    def test_rejects_whitespace_only_statement(self):
        form = DriverForm(data=_valid_driver_data(statement="   \n\t   "))
        self.assertFalse(form.is_valid())
        self.assertIn("statement", form.errors)

    def test_rejects_invalid_email(self):
        form = DriverForm(data=_valid_driver_data(email="not-an-email"))
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_rejects_invalid_tier(self):
        form = DriverForm(data=_valid_driver_data(tier="P9999"))
        self.assertFalse(form.is_valid())
        self.assertIn("tier", form.errors)

    def test_attested_required(self):
        form = DriverForm(data=_valid_driver_data(attested=False))
        self.assertFalse(form.is_valid())
        self.assertIn("attested", form.errors)

    def test_hardship_optional(self):
        form = DriverForm(data=_valid_driver_data(hardship=False))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertFalse(form.cleaned_data["hardship"])

    def test_inherits_address_validation(self):
        form = DriverForm(data=_valid_driver_data(state="XX"))
        self.assertFalse(form.is_valid())
        self.assertIn("state", form.errors)

    def test_driver_form_is_address_subclass(self):
        self.assertTrue(issubclass(DriverForm, AddressForm))
        self.assertIsInstance(DriverForm(), forms.Form)
