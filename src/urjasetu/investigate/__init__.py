"""UrjaSetu reliability investigation workbench (inv-1.0): the product chosen in docs/workbench/00 (ADR-W1).

It reads minute-wise supply voltage from monitored consumer premises (the Prayas ESMI file layout) and does five
things:
- classifies interruptions and low voltage, keeping missing data apart from outages and marking ambiguity;
- flags data quality;
- orders a PROPOSED weekly investigation queue by event history, with reason codes and abstentions;
- compares other orderings at the same budget;
- exports a hashed, labelled report.

Today it serves only a seeded SYNTHETIC fixture. Prayas ESMI is listed with its real status and is not loaded.
"""
