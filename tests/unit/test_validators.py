"""Equivalence partitioning and boundary tests for account field rules (constitution Art. 9.1)."""

import allure
import pytest
from django.core.exceptions import ValidationError

from apps.accounts import validators

pytestmark = [
    pytest.mark.unit,
    pytest.mark.auth,
    allure.epic("Accounts"),
    allure.feature("Field validation"),
]


@allure.title("TC-AUTH-001..006: full name length and characters (EP/BVA)")
@pytest.mark.tc("TC-AUTH-001")
@pytest.mark.parametrize(
    ("value", "valid"),
    [
        ("Ali", True),  # min 3
        ("Al", False),  # min-1
        ("A" * 50, True),  # max 50
        ("A" * 51, False),  # max+1
        ("Dr. Imran Qureshi", True),
        ("Ayesha 123", False),  # digits
        ("   ", False),  # whitespace only
        ("O'Brien-Khan", True),
    ],
)
def test_full_name(value, valid):
    if valid:
        validators.validate_full_name(value)
    else:
        with pytest.raises(ValidationError):
            validators.validate_full_name(value)


@allure.title("TC-AUTH-007..010: campus email domain (EP)")
@pytest.mark.tc("TC-AUTH-007")
@pytest.mark.parametrize(
    ("value", "valid"),
    [
        ("ayesha@campus.edu.pk", True),
        ("AYESHA@CAMPUS.EDU.PK", True),
        ("ayesha@gmail.com", False),
        ("ayesha@campus.edu.pk.evil.com", False),
    ],
)
def test_campus_email(value, valid):
    if valid:
        validators.validate_campus_email(value)
    else:
        with pytest.raises(ValidationError):
            validators.validate_campus_email(value)


@allure.title("TC-AUTH-011..016: student and staff ID formats (EP)")
@pytest.mark.tc("TC-AUTH-011")
@pytest.mark.parametrize(
    ("func", "value", "valid"),
    [
        (validators.validate_student_id, "22BSCS-0456", True),
        (validators.validate_student_id, "22BS-045", True),
        (validators.validate_student_id, "22bscs-0456", False),
        (validators.validate_student_id, "2BSCS-0456", False),
        (validators.validate_staff_id, "STF-0142", True),
        (validators.validate_staff_id, "STF-12", False),
    ],
)
def test_ids(func, value, valid):
    if valid:
        func(value)
    else:
        with pytest.raises(ValidationError):
            func(value)


@allure.title("TC-AUTH-017..020: phone number (EP/BVA)")
@pytest.mark.tc("TC-AUTH-017")
@pytest.mark.parametrize(
    ("value", "valid"),
    [
        ("", True),
        ("03001234567", True),
        ("0300123456", False),
        ("030012345678", False),
        ("04001234567", False),
    ],
)
def test_phone(value, valid):
    if valid:
        validators.validate_phone(value)
    else:
        with pytest.raises(ValidationError):
            validators.validate_phone(value)


@allure.title("TC-AUTH-021..027: password complexity and length (EP/BVA)")
@pytest.mark.tc("TC-AUTH-021")
@pytest.mark.parametrize(
    ("value", "valid"),
    [
        ("Sprint#Ready26", True),
        ("campus#2026", False),  # no upper
        ("CAMPUS#2026", False),  # no lower
        ("Campus#abcd", False),  # no digit
        ("Campus20266", False),  # no special
    ],
)
def test_password_complexity(value, valid):
    v = validators.ComplexityValidator()
    if valid:
        v.validate(value)
    else:
        with pytest.raises(ValidationError):
            v.validate(value)


@pytest.mark.tc("TC-AUTH-028")
@pytest.mark.parametrize(("length", "valid"), [(64, True), (65, False)])
def test_password_max_length(length, valid):
    v = validators.MaximumLengthValidator(64)
    pw = "Aa1#" + "x" * (length - 4)
    if valid:
        v.validate(pw)
    else:
        with pytest.raises(ValidationError):
            v.validate(pw)
