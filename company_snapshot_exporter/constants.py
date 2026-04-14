"""Field lists and labels that define what data gets exported."""

# All memo field IDs to fetch from the AIM service.
MEMO_FIELD_IDS: list[str] = [
    # Organization – SFDC
    "organization.name",
    "organization.headquarters",
    "organization.legal_name",
    "organization.website",
    "organization.naics",
    # Organization – LLM generated
    "organization.about",
    "organization.background_check",
    "organization.business_overview",
    "organization.competitors.top_5",
    "organization.customers.top_5",
    "organization.management",
    "organization.market_overview",
    # Deal – SFDC
    "deal.crm_opportunity_name",
    "deal.use_of_proceeds",
    "deal.capital_product",
    "deal.irr",
    "deal.moic",
    "deal.origination_fee",
    "deal.check_size",
    "deal.term",
    "deal.risks.summary",
    "deal.funnel_stage.hum",
    "deal.source",
    "deal.repayment_frequency",
    "deal.current_pay_p",
    "deal.close_date.target",
    "deal.close_date",
    "deal.initial_disbursement",
    "deal.current_pay_cash_p",
    "deal.current_pay_type",
    "deal.broker_fee",
    "deal.monitoring_fee",
    "deal.prepayment_penalty",
    "deal.legal_fees",
    "deal.recurring_payment",
    # Deal – LLM generated
    "deal.transaction_summary",
    "deal.investment_rationale",
    "deal.covenants.summary",
    # Self-reported
    "self_reported_company_data.company_page_linkedin_url",
    "self_reported_opportunity_data.transaction_summary_notes",
    "self_reported_opportunity_data.annualized_revenue",
    "self_reported_opportunity_data.annualized_ebitda",
    "self_reported_opportunity_data.covenants_summary",
]

# Finance-service account labels to fetch with lineage.
LINEAGE_LABELS: list[str] = [
    "revenues",
    "cogs",
    "gross_profit",
    "operating_expenses",
    "ebitda",
    "net_income",
    "gross_margin",
    "current_assets.cash_and_cash_equivalents",
    "current_assets.net_receivables",
    "current_liabilities.debt",
    "noncurrent_liabilities.longterm_debt",
    "equity.retained_earnings",
]

# Derived metric labels to fetch catalogue definitions for (finance-service).
DERIVED_METRIC_LABELS: list[str] = [
    "revenues",
    "cogs",
    "gross_profit",
    "operating_expenses",
    "ebitda",
    "net_income",
    "gross_margin",
    "assets",
    "liabilities",
    "debts",
    "current_assets",
    "noncurrent_assets",
    "current_liabilities",
    "noncurrent_liabilities",
]
