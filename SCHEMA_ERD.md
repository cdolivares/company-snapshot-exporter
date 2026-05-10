# CompanySnapshot Schema ERD

The Avro schema in `company_snapshot_exporter/schema.py` is a nested record
tree rooted at `CompanySnapshot`. The diagram below shows two kinds of
relationships:

- **Solid lines (`contains`)** — Avro structural nesting (parent record owns
  the child record/array).
- **Dashed lines (`ref`)** — logical UUID references (one record's field
  stores the `id` of another record). Avro does not enforce these; they are
  resolved at read time by cross-referencing arrays.

```mermaid
erDiagram
    CompanySnapshot ||--|| SnapshotMetadata : contains
    CompanySnapshot ||--o| InvestmentMemo : contains
    CompanySnapshot ||--o| FinancialStatement_IS : "income_statement"
    CompanySnapshot ||--o| FinancialStatement_BS : "balance_sheet"
    CompanySnapshot ||--o{ MetricWithLineage : contains
    CompanySnapshot ||--o{ MetricDefinition : contains
    CompanySnapshot ||--o{ FileRecord : contains
    CompanySnapshot ||--o{ FileLineageEdge : contains
    CompanySnapshot ||--o{ LabeledAccount : contains
    CompanySnapshot ||--o{ CreditBoxResult : contains
    CompanySnapshot ||--o{ DataAssociationFile : contains
    CompanySnapshot ||--o| DealIntelligence : contains

    InvestmentMemo ||--o{ MemoField : contains
    InvestmentMemo ||--o{ FieldWarning : contains

    FinancialStatement_IS ||--o{ StatementAccount_IS : contains
    StatementAccount_IS ||--o{ PeriodValue_IS : contains
    FinancialStatement_BS ||--o{ StatementAccount_BS : contains
    StatementAccount_BS ||--o{ PeriodValue_BS : contains

    MetricWithLineage ||--o{ LineagedMetricValue : contains
    LineagedMetricValue ||--o| ValueLineage : contains

    LabeledAccount ||--o{ AccountIdentifier : contains

    CreditBoxResult ||--o{ CreditBoxDetailBlock : contains
    CreditBoxDetailBlock ||--o{ CreditBoxCriteria : contains

    DealIntelligence ||--o{ IntelligenceSource : contains
    DealIntelligence ||--|| DealBackground : contains
    DealIntelligence ||--o| StrategyToWin : contains
    DealBackground ||--o{ DealContact : contains
    StrategyToWin ||--o{ CompetitivePosition : contains

    %% UUID cross-references (logical, not Avro-enforced)
    ValueLineage }o..o| LabeledAccount : "account_id ref"
    ValueLineage }o..o| FileRecord : "data_asset_id ref"
    StatementAccount_IS }o..o| LabeledAccount : "id ref"
    StatementAccount_BS }o..o| LabeledAccount : "id ref"
    FileLineageEdge }o..o| FileRecord : "origin_file_id ref"
    FileLineageEdge }o..o| FileRecord : "destination_file_id ref"
    AccountIdentifier }o..o| FileRecord : "first_seen_at_file ref"
    DataAssociationFile }o..o| DataAssociationFile : "produced_from_file ref"

    CompanySnapshot {
        SnapshotMetadata metadata
        InvestmentMemo memo
        FinancialStatement income_statement
        FinancialStatement balance_sheet
        array metrics_with_lineage
        array metric_definitions
        array files
        array file_lineage
        array labeled_accounts
        array credit_box_results
        array data_association_files
        DealIntelligence deal_intelligence
    }

    SnapshotMetadata {
        string snapshot_timestamp
        string company_id PK
        string schema_version
    }

    InvestmentMemo {
        string id PK
        string company_id
        string opportunity_id "SFDC opportunity"
        array available_field_ids
        array fields
        array field_warnings
    }

    MemoField {
        string field_id "e.g. organization.about"
        union field_value "null|string|double"
        string change_source "SFDC|LLM|User|FinanceService|FinanceLab"
        string changed_by
        boolean is_locked
        string reason
    }

    FieldWarning {
        string type "llm|not_generated|service_error"
        string field_id
        string detail "JSON"
    }

    FinancialStatement_IS {
        string statement_type
        string starting_period
        string ending_period
        array data_asset_ids
        array accounts
    }

    FinancialStatement_BS {
        string statement_type
        string starting_period
        string ending_period
        array data_asset_ids
        array accounts
    }

    StatementAccount_IS {
        string id PK
        string name "raw account name"
        string label "Hum taxonomy"
        array values
    }

    StatementAccount_BS {
        string id PK
        string name
        string label
        array values
    }

    PeriodValue_IS {
        string period "YYYY-MM"
        double value
    }

    PeriodValue_BS {
        string period
        double value
    }

    MetricWithLineage {
        string label
        string name
        string description
        string composition "raw|derived"
        string account_id FK
        array values
    }

    LineagedMetricValue {
        string period
        double value
        ValueLineage lineage
        string formula
        string formula_components "JSON"
    }

    ValueLineage {
        string account_id FK
        string data_asset_id FK
        string orig_period
        string loc "sheet:row:col"
    }

    MetricDefinition {
        string label
        string name
        string composition "raw|derived"
        string expression_tree "JSON"
        array component_labels
    }

    FileRecord {
        string id PK
        string name
        string document_type "raw|cleaned|labeled|other"
        string source "codat|user_uploaded|system_uploaded"
        string mime_type
        string size
        string company_id
        string source_connector_type
        string created_at
        string meta "JSON"
    }

    FileLineageEdge {
        string origin_file_id FK
        string destination_file_id FK
        string transformation_type "cleaned|labeled|other"
    }

    LabeledAccount {
        string id PK
        string account_name
        string label
        string label_source "machine|human|connector"
        string iso_currency_code
        array identifiers
    }

    AccountIdentifier {
        string account_name
        string identifier_source "codat|file"
        string first_seen_at_file FK
        string connector_id
    }

    CreditBoxResult {
        string credit_box_id
        string credit_box_name
        string sfdc_opportunity_id
        double score "0-100"
        string created_at
        string updated_at
        array detail_blocks
    }

    CreditBoxDetailBlock {
        string score_combo_operator "AND|OR|SUM"
        string comment
        double block_scores
        double block_ideal_scores
        double block_best_possible_scores
        double normalized_scores
        string block_value_type
        array criteria
    }

    CreditBoxCriteria {
        string feature_name
        string operator
        string opportunity_value
        string credit_box_value
        double score
        double best_possible_score
        double normalized_score
        string comment
    }

    DataAssociationFile {
        string id PK
        string name
        string document_type "cleaned|labeled"
        string document_kind "income_statement|balance_sheet|mixed"
        string source_type
        string produced_from_file FK
        string extraction_result_id
        string raw_source
        string connector_kind
        string created_at
    }

    DealIntelligence {
        array data_sources
        DealBackground deal_background
        StrategyToWin strategy_to_win
    }

    IntelligenceSource {
        string source_name
        boolean used
        string findings
    }

    DealBackground {
        string what_they_are_looking_for
        string how_they_came_to_us
        string urgency
        array key_contacts
        array timeline
        array open_questions
    }

    DealContact {
        string name
        string title
        string email
    }

    StrategyToWin {
        string status
        string hums_pitch
        array competitive_positioning
        array objections
        array next_steps
        string reengagement_line
    }

    CompetitivePosition {
        string competitor_type "vs_mca|vs_bank|vs_other_fintech"
        string argument
    }
```

## Notes on the structure

- **`income_statement` and `balance_sheet`** share a single Avro record
  definition (`FinancialStatement` + `StatementAccount` + `PeriodValue`). They
  are split into `_IS` / `_BS` entities in the diagram only so Mermaid can
  render the two parents distinctly.
- **`account_id` lineage chain.** `MetricWithLineage.account_id`,
  `ValueLineage.account_id`, and `StatementAccount.id` all share the same
  `LabeledAccount.id` namespace. This is the join key from a metric value
  back to the company's raw chart of accounts.
- **`data_asset_id` lineage chain.** `ValueLineage.data_asset_id` references
  a `FileRecord.id` whose `document_type == "labeled"`. Cross-referenced
  through `FileLineageEdge` and `DataAssociationFile.produced_from_file`,
  this traces the value back to the original raw upload or connector sync.
- **Self-referential file lineage.** `DataAssociationFile.produced_from_file`
  points at another `DataAssociationFile` (cleaned → labeled), and
  `FileLineageEdge` forms the same DAG over `FileRecord`.
- **`MetricDefinition` is company-independent.** It has no UUID links into
  the rest of the snapshot — it's the global Hum taxonomy/formula catalog
  shipped alongside the company-specific data.
