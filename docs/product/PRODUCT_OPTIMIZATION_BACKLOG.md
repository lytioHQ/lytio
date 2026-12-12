# Product Optimization Backlog

## User-Uploaded Currency Identification And Consistency

Status: proposed, not scheduled. Do not implement without separate approval.

### Goal

When users upload Excel/CSV files, Lytio should identify and preserve the
currency actually represented by the file instead of assuming a language-based
display currency.

### Requirements

1. Detect explicit currency codes and symbols in Excel/CSV headers, metadata, or
   formatted values.
2. Let the user confirm the detected currency before analysis where confidence
   is not sufficient.
3. Store the selected currency at the project level.
4. Preserve the original currency in historical analyses.
5. Detect and handle files containing more than one currency explicitly.
6. Use the same currency in KPI cards, charts, tables, exports, and AI reports.
7. Avoid silent guessing when currency cannot be identified.
8. Do not perform exchange-rate conversion unless the user explicitly requests
   it and supplies/approves the basis for conversion.

### Non-goals

- Language-based Demo currency presentation, which is handled separately.
- Automatic FX conversion.
- Database schema changes or third-party exchange-rate integrations at this time.
