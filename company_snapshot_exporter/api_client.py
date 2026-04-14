"""Thin HTTP client for Hum's backend services."""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Optional

import requests

_DEBUG = os.environ.get("DEBUG", "").lower() in ("1", "true", "yes")


class HumAPIClient:
    """Authenticated client that talks to all Hum microservices.

    Accepts either a single *gateway_url* (requests are routed by path
    prefix) or individual per-service URLs.
    """

    def __init__(
        self,
        token: str,
        gateway_url: str | None = None,
        aim_url: str | None = None,
        finance_url: str | None = None,
        file_url: str | None = None,
        data_assoc_url: str | None = None,
        deal_flow_url: str | None = None,
    ) -> None:
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        })

        gw = (gateway_url or "").rstrip("/")
        self.aim_url = (aim_url or f"{gw}/aim").rstrip("/")
        self.finance_url = (finance_url or f"{gw}/finance").rstrip("/")
        self.file_url = (file_url or f"{gw}/file").rstrip("/")
        self.data_assoc_url = (data_assoc_url or f"{gw}/data-association").rstrip("/")
        self.deal_flow_url = (deal_flow_url or f"{gw}/deal-flow").rstrip("/")

    # ── helpers ───────────────────────────────────────────────────────

    def _get(self, url: str, params: dict | None = None,
             timeout: int = 60) -> Any:
        if _DEBUG:
            print(f"    [HTTP] GET {url} params={params}", file=sys.stderr)
        resp = self.session.get(url, params=params, timeout=timeout)
        if _DEBUG:
            print(f"    [HTTP] {resp.status_code} ({len(resp.content)} bytes)",
                  file=sys.stderr)
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def _items(data: Any) -> list[dict]:
        """Extract the list of records from a paginated or bare response."""
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            # hum-fast-api-utils CursorPage uses "_items" (underscore prefix)
            if "_items" in data:
                return data["_items"]
            # Some endpoints use "items" without underscore
            if "items" in data:
                return data["items"]
            # Some endpoints wrap in "data"
            if "data" in data and isinstance(data["data"], list):
                return data["data"]
            # If the dict itself looks like a single record (has an "id"),
            # wrap it. Otherwise return empty — it's a wrapper we don't
            # understand and shouldn't treat as a record.
            if "id" in data:
                return [data]
        return []

    # ── AIM Service ───────────────────────────────────────────────────

    def get_memos(self, company_id: str) -> list[dict]:
        data = self._get(f"{self.aim_url}/memos", {"company_id": company_id})
        return self._items(data)

    def get_memo_field(self, memo_id: str, field_id: str) -> dict | None:
        try:
            return self._get(
                f"{self.aim_url}/memos/{memo_id}/fields/{field_id}")
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code in (404, 422):
                return None
            raise

    # ── Finance Service ───────────────────────────────────────────────

    def get_income_statement(self, company_id: str) -> dict:
        return self._get(
            f"{self.finance_url}/companies/{company_id}/income-statement",
            {"period_kind": "monthly", "value_kind": "plain",
             "statement_format": "default"},
        )

    def get_balance_sheet(self, company_id: str) -> dict:
        return self._get(
            f"{self.finance_url}/companies/{company_id}/balance-sheet",
            {"period_kind": "monthly", "value_kind": "plain",
             "statement_format": "default"},
        )

    def get_metrics_with_lineage(
        self, company_id: str, labels: list[str],
    ) -> list[dict]:
        label_qs = "&".join(f"label={lb}" for lb in labels)
        url = (
            f"{self.finance_url}/companies/{company_id}/metrics"
            f"?period_kind=monthly&value_kind=lineage&{label_qs}"
        )
        resp = self.session.get(url, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        return self._items(data)

    def get_accounts(self, company_id: str) -> list[dict]:
        data = self._get(
            f"{self.finance_url}/accounts",
            {"company_id": company_id, "limit": "1000"},
        )
        return self._items(data)

    def get_metric_definition(self, label: str) -> dict | None:
        try:
            return self._get(f"{self.finance_url}/metrics/{label}")
        except requests.HTTPError:
            return None

    # ── File Service ──────────────────────────────────────────────────

    def get_files(self, company_id: str) -> list[dict]:
        data = self._get(
            f"{self.file_url}/files",
            {"company_id": f'in.("{company_id}")', "max_page_size": "999"},
        )
        return self._items(data)

    def get_file_lineage(self, file_id: str) -> dict:
        try:
            return self._get(
                f"{self.file_url}/lineage", {"file_id": file_id})
        except requests.HTTPError:
            return {"graph": []}

    # ── Data Association ──────────────────────────────────────────────

    def get_da_files(self, company_id: str) -> list[dict]:
        data = self._get(
            f"{self.data_assoc_url}/files",
            {"company_id": f'in.("{company_id}")'},
        )
        return self._items(data)

    def get_da_accounts(self, company_id: str) -> list[dict]:
        data = self._get(
            f"{self.data_assoc_url}/accounts",
            {"company_id": f'in.("{company_id}")'},
        )
        return self._items(data)

    # ── Deal Flow ─────────────────────────────────────────────────────

    # Same as HUM_FUND_ID in frontend-v2/src/services/DealFlow/CreditBox/CreditBox.types.ts
    HUM_FUND_ID = "e087596e-0b65-41f3-b4a3-3992bb600d2d"

    def get_fund_credit_box_ids(self) -> list[str]:
        """Fetch credit box IDs for the Hum fund (same as getFunds in frontend)."""
        try:
            data = self._get(
                f"{self.deal_flow_url}/v1/credit_boxes",
                {"fund_id": f'eq."{self.HUM_FUND_ID}"'},
            )
            funds = self._items(data)
            return [str(f["id"]) for f in funds if "id" in f]
        except Exception as exc:
            if _DEBUG:
                print(f"    [HTTP] get funds error: {exc}", file=sys.stderr)
            return []

    def get_credit_box_results(self, sfdc_opportunity_id: str) -> dict:
        try:
            # Step 1: get the credit box IDs from the fund
            cb_ids_list = self.get_fund_credit_box_ids()
            if not cb_ids_list:
                if _DEBUG:
                    print("    [DEBUG] No credit box IDs found for fund",
                          file=sys.stderr)
                return {"credit_box_result_details": []}

            opp_id = sfdc_opportunity_id[:15] if sfdc_opportunity_id else ""
            cb_ids = ",".join(f'"{cid}"' for cid in cb_ids_list)
            if _DEBUG:
                print(f"    [DEBUG] Querying {len(cb_ids_list)} credit boxes "
                      f"for opp {opp_id}", file=sys.stderr)
            return self._get(
                f"{self.deal_flow_url}/v1/credit_boxes/results/details",
                {
                    "sfdc_opportunity_id": f'eq."{opp_id}"',
                    "credit_box_id": f"in.({cb_ids})",
                },
                timeout=300,
            )
        except Exception as exc:
            print(f"    Warning: credit box request failed: {exc}")
            return {"credit_box_result_details": []}
