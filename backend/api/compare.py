"""Standalone comparison API backed only by Joe's synthetic demo dataset."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

router = APIRouter()
_DATA_PATH = Path(__file__).resolve().parents[2] / "compare" / "data" / "raw" / "synthetic_banking_comparison.json"


class CompareRequest(BaseModel):
    category: str
    primary_bank: str
    compare_banks: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def includes_two_banks(self):
        if len({self.primary_bank.upper(), *(bank.upper() for bank in self.compare_banks)}) < 2:
            raise ValueError("Select at least two different banks to compare.")
        return self


@lru_cache(maxsize=1)
def _dataset() -> dict[str, Any]:
    with _DATA_PATH.open(encoding="utf-8") as data_file:
        return json.load(data_file)


def _display(value: Any) -> str:
    if value is None or value == "":
        return "Not available"
    if isinstance(value, list):
        return "; ".join(map(str, value))
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def _criteria(category: str) -> list[tuple[str, str | tuple[str, ...]]]:
    common = [("Product", "product_name"), ("Benefits", "benefits"), ("Limitations", "limitations")]
    by_category = {
        "personal_loan": [("Interest rate", ("interest_rate_min", "interest_rate_max")), ("Loan amount", ("loan_amount_min", "loan_amount_max")), ("Tenure (months)", ("tenure_min_months", "tenure_max_months")), ("Processing fee", "processing_fee"), ("Minimum income", "minimum_income")],
        "home_loan": [("Interest rate", ("interest_rate_min", "interest_rate_max")), ("Loan amount", ("loan_amount_min", "loan_amount_max")), ("Tenure (months)", ("tenure_min_months", "tenure_max_months")), ("LTV range", "ltv_range"), ("Processing fee", "processing_fee")],
        "vehicle_loan": [("Interest rate", ("interest_rate_min", "interest_rate_max")), ("Loan amount", ("loan_amount_min", "loan_amount_max")), ("Tenure (months)", ("tenure_min_months", "tenure_max_months")), ("Financing", "financing_percentage"), ("Processing fee", "processing_fee")],
        "gold_loan": [("Interest rate", ("interest_rate_min", "interest_rate_max")), ("Loan amount", ("loan_amount_min", "loan_amount_max")), ("Tenure (months)", ("tenure_min_months", "tenure_max_months")), ("Loan-to-value", "loan_to_value"), ("Processing fee", "processing_fee")],
        "credit_card": [("Card", "card_name"), ("Joining fee", "joining_fee"), ("Annual fee", "annual_fee"), ("Reward rate", "reward_rate"), ("Cashback", "cashback"), ("Welcome benefit", "welcome_benefit")],
        "savings_account": [("Account", "account_type"), ("Minimum balance", "minimum_balance"), ("Interest rate", "interest_rate"), ("Debit card fee", "debit_card_fee"), ("ATM limit", "ATM_withdrawal_limit"), ("POS limit", "POS_transaction_limit")],
        "fixed_deposit": [("Interest rate", ("interest_rate_min", "interest_rate_max")), ("Tenure", "tenure_range"), ("Minimum deposit", "minimum_deposit"), ("Maximum deposit", "maximum_deposit"), ("Payout frequency", "payout_frequency")],
        "debit_card": [("Card", "card_type"), ("Issuance fee", "issuance_fee"), ("Annual fee", "annual_fee"), ("ATM limit", "ATM_limit"), ("POS limit", "POS_limit"), ("Online limit", "online_transaction_limit")],
    }
    return by_category.get(category, []) + common


def _value(product: dict[str, Any] | None, key: str | tuple[str, ...]) -> str:
    if product is None:
        return "Not available"
    if isinstance(key, tuple):
        values = [_display(product.get(part)) for part in key]
        return " – ".join(values) if all(value != "Not available" for value in values) else "Not available"
    return _display(product.get(key))


@router.get("/categories")
def categories() -> list[str]:
    return _dataset()["categories"]


@router.get("/banks")
def banks() -> list[dict[str, str]]:
    return _dataset()["banks"]


@router.post("")
def compare(request: CompareRequest) -> dict[str, Any]:
    data = _dataset()
    selected_banks = list(dict.fromkeys([request.primary_bank.upper(), *(bank.upper() for bank in request.compare_banks)]))
    valid_banks = {bank["bank_id"]: bank["bank_name"] for bank in data["banks"]}
    if request.category not in data["categories"]:
        raise HTTPException(status_code=400, detail="Unsupported comparison category.")
    invalid_banks = [bank for bank in selected_banks if bank not in valid_banks]
    if invalid_banks:
        raise HTTPException(status_code=400, detail=f"Unsupported bank: {', '.join(invalid_banks)}")

    products = {(product["bank_id"], product["category"]): product for product in data["products"]}
    selected_products = {bank: products.get((bank, request.category)) for bank in selected_banks}
    rows = []
    for label, key in _criteria(request.category):
        row = {"parameter": label}
        row.update({bank: _value(selected_products[bank], key) for bank in selected_banks})
        rows.append(row)

    present = [bank for bank, product in selected_products.items() if product]
    return {
        "success": bool(present),
        "synthetic": True,
        "category": request.category,
        "banks": selected_banks,
        "bank_names": {bank: valid_banks[bank] for bank in selected_banks},
        "summary": f"Demo comparison of {request.category.replace('_', ' ')} across {', '.join(valid_banks[bank] for bank in selected_banks)}.",
        "comparison": rows,
        "key_differences": ["Values are from Joe's synthetic prototype dataset and are not official bank offers."],
        "limitations": [data["disclaimer"]],
        "sources": [{"bank": bank, "source": "synthetic_banking_comparison.json", "category": request.category} for bank in present],
    }
