"""CLI entry point for the company snapshot exporter."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .api_client import HumAPIClient
from .exporter import build_snapshot, print_summary, write_avro


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export a comprehensive Avro snapshot of a Hum "
                    "company's data for LLM analysis.",
    )
    parser.add_argument(
        "--company-id", required=True,
        help="Company UUID to export.")
    parser.add_argument(
        "--opportunity-id",
        help="Opportunity UUID to disambiguate when the company has "
             "multiple memos. If omitted, the first memo is used.")
    parser.add_argument(
        "--token", required=True,
        help="Bearer token for API authentication.")
    parser.add_argument(
        "--output", default="./snapshots",
        help="Output directory (default: ./snapshots).")

    # Gateway shortcut
    parser.add_argument(
        "--gateway-url",
        help="API gateway URL (used as base for all services).")

    # Per-service overrides
    parser.add_argument("--aim-url",
                        help="AIM service URL (overrides gateway).")
    parser.add_argument("--finance-url",
                        help="Finance service URL (overrides gateway).")
    parser.add_argument("--file-url",
                        help="File service URL (overrides gateway).")
    parser.add_argument("--data-assoc-url",
                        help="Data Association service URL (overrides gateway).")
    parser.add_argument("--deal-flow-url",
                        help="Deal Flow service URL (overrides gateway).")

    # Supplementary data
    parser.add_argument("--deal-intel",
                        help="Path to a deal intelligence JSON file to "
                             "include in the snapshot.")

    args = parser.parse_args()

    has_all_urls = all([
        args.aim_url, args.finance_url,
        args.file_url, args.data_assoc_url, args.deal_flow_url,
    ])
    if not args.gateway_url and not has_all_urls:
        print(
            "Error: provide --gateway-url or all individual service URLs.",
            file=sys.stderr,
        )
        sys.exit(1)

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    client = HumAPIClient(
        token=args.token,
        gateway_url=args.gateway_url,
        aim_url=args.aim_url,
        finance_url=args.finance_url,
        file_url=args.file_url,
        data_assoc_url=args.data_assoc_url,
        deal_flow_url=args.deal_flow_url,
    )

    deal_intel_path = Path(args.deal_intel) if args.deal_intel else None
    if deal_intel_path and not deal_intel_path.exists():
        print(f"Error: deal intel file not found: {deal_intel_path}",
              file=sys.stderr)
        sys.exit(1)

    snapshot = build_snapshot(client, args.company_id,
                              deal_intel_path=deal_intel_path,
                              opportunity_id=args.opportunity_id)
    filepath = write_avro(snapshot, output_dir)

    print(f"\nSnapshot written to: {filepath}")
    print_summary(snapshot)
