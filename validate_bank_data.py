# validate_bank_data.py
import json
import pandas as pd
import pandera.pandas as pa
from pandera.typing import Series

import reference_spec as ref


class CrmIdentityMapContract(pa.DataFrameModel):
    pan: Series[str] = pa.Field(str_matches=ref.PAN_REGEX, unique=True)
    phone: Series[str] = pa.Field(str_matches=ref.PHONE_REGEX, unique=True)

    class Config:
        strict = True
        coerce = True


class DepositsContract(pa.DataFrameModel):
    account_id: Series[str] = pa.Field(str_matches=ref.DEPOSIT_ID_REGEX, unique=True)
    customer_name: Series[str] = pa.Field(str_length={"min_value": 2})
    pan_number: Series[str] = pa.Field(str_matches=ref.PAN_REGEX, unique=True)
    account_type: Series[str] = pa.Field(isin=ref.ACCOUNT_TYPES)
    balance_inr: Series[float] = pa.Field(
        in_range={"min_value": ref.MIN_BALANCE_INR, "max_value": ref.MAX_BALANCE_INR}
    )
    interest_rate_paid: Series[float] = pa.Field(
        isin=tuple(ref.INTEREST_BY_ACCOUNT_TYPE.values())
    )
    outflow_spike_pct: Series[float] = pa.Field(
        in_range={
            "min_value": ref.MIN_OUTFLOW_SPIKE_PCT,
            "max_value": ref.MAX_OUTFLOW_SPIKE_PCT,
        }
    )
    app_logins_30d: Series[int] = pa.Field(
        in_range={"min_value": ref.MIN_APP_LOGINS_30D, "max_value": ref.MAX_APP_LOGINS_30D}
    )
    will_churn: Series[int] = pa.Field(isin=ref.ALLOWED_CHURN_FLAGS)

    @pa.dataframe_check
    def interest_matches_account_type(cls, df: pd.DataFrame) -> Series[bool]:
        expected = df["account_type"].map(ref.INTEREST_BY_ACCOUNT_TYPE)
        return df["interest_rate_paid"].eq(expected)

    @pa.dataframe_check
    def churn_label_matches_rule(cls, df: pd.DataFrame) -> Series[bool]:
        expected_churn = (
            df["account_type"].isin(["Savings", "Current"])
            & (df["outflow_spike_pct"] > 50)
            & (df["app_logins_30d"] < 5)
        ).astype(int)
        return df["will_churn"].eq(expected_churn)

    class Config:
        strict = True
        coerce = True


class HomeLoansContract(pa.DataFrameModel):
    loan_id: Series[str] = pa.Field(str_matches=ref.HOME_LOAN_ID_REGEX, unique=True)
    pan_number: Series[str] = pa.Field(str_matches=ref.PAN_REGEX, unique=True)
    home_loan_amount: Series[float] = pa.Field(
        in_range={
            "min_value": ref.MIN_HOME_LOAN_AMOUNT,
            "max_value": ref.MAX_HOME_LOAN_AMOUNT,
        }
    )
    hl_interest_rate: Series[float] = pa.Field(
        in_range={
            "min_value": ref.MIN_HL_INTEREST_RATE,
            "max_value": ref.MAX_HL_INTEREST_RATE,
        }
    )
    hl_days_past_due: Series[int] = pa.Field(isin=ref.ALLOWED_HL_DPD)

    class Config:
        strict = True
        coerce = True


class CreditCardsContract(pa.DataFrameModel):
    card_id: Series[str] = pa.Field(str_matches=ref.CARD_ID_REGEX, unique=True)
    phone_number: Series[str] = pa.Field(str_matches=ref.PHONE_REGEX, unique=True)
    cc_limit: Series[int] = pa.Field(isin=ref.ALLOWED_CC_LIMITS)
    cc_utilization_pct: Series[float] = pa.Field(
        in_range={
            "min_value": ref.MIN_CC_UTILIZATION_PCT,
            "max_value": ref.MAX_CC_UTILIZATION_PCT,
        }
    )
    cc_missed_payments: Series[int] = pa.Field(isin=ref.ALLOWED_CC_MISSED_PAYMENTS)

    class Config:
        strict = True
        coerce = True


def validate_all(data_dir: str = ".") -> None:
    specs = {
        "crm_identity_map": (f"{data_dir}/crm_identity_map.csv", CrmIdentityMapContract, ref.NUM_CUSTOMERS),
        "deposits_system": (f"{data_dir}/deposits_system.csv", DepositsContract, ref.NUM_CUSTOMERS),
        "home_loans_system": (f"{data_dir}/home_loans_system.csv", HomeLoansContract, ref.EXPECTED_HOME_LOANS),
        "credit_cards_system": (f"{data_dir}/credit_cards_system.csv", CreditCardsContract, ref.EXPECTED_CREDIT_CARDS),
    }

    report = {}
    validated = {}

    for name, (path, contract, expected_rows) in specs.items():
        # dtype=str preserves '+91...' phone formatting before Pandera coerces numerics
        df = pd.read_csv(path, dtype={"phone": str, "phone_number": str})
        if len(df) != expected_rows:
            report[f"{name}_row_count"] = {"expected": expected_rows, "actual": len(df)}
        try:
            validated[name] = contract.validate(df, lazy=True)
        except pa.errors.SchemaErrors as exc:
            report[name] = exc.failure_cases.to_dict(orient="records")

    # Cross-system identity resolution checks via crm_identity_map.csv
    if len(validated) == 4:
        crm = validated["crm_identity_map"]
        valid_pans = set(crm["pan"])
        valid_phones = set(crm["phone"])

        ri_checks = [
            ("deposits_system", "account_id", "pan_number", valid_pans),
            ("home_loans_system", "loan_id", "pan_number", valid_pans),
            ("credit_cards_system", "card_id", "phone_number", valid_phones),
        ]
        ri_errors = []
        for table_name, pk_col, fk_col, allowed in ri_checks:
            df = validated[table_name]
            orphans = df.loc[~df[fk_col].isin(allowed), [pk_col, fk_col]]
            if not orphans.empty:
                ri_errors.extend(
                    orphans.assign(table=table_name, rule=f"bridge_{fk_col}").to_dict(
                        orient="records"
                    )
                )
        if ri_errors:
            report["referential_integrity"] = ri_errors

    if report:
        with open("validation_failures.json", "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, default=str)
        raise SystemExit("Validation failed. Inspect validation_failures.json.")

    print("All 4 banking CSV contracts, business rules, and identity bridge checks passed.")


if __name__ == "__main__":
    validate_all()
