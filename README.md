# Marketplace Sales & Product Analytics

An end-to-end data analytics project for a two-sided service marketplace, designed to identify where users drop out of the booking process, how engagement and repeat purchases relate to revenue, and which growth opportunities deserve investigation.

The original analysis combined six months of post-launch activity with product analytics, marketing attribution and transactional data. I used PostgreSQL to prepare analytical datasets and Tableau to communicate results through **8 dashboards and 46 worksheets**, covering the full booking journey, marketplace health, provider segmentation, buyer retention, customer lifetime value and a six-month growth projection.

![Dashboard showing synthetic marketplace activity, GMV, cohort retention and booking projections](assets/dashboard.png)

*Reproducible portfolio demonstration using independently generated synthetic data. No company or customer records are included.*

## Analytical approach

| Business question | Method |
| --- | --- |
| Where is there friction in the booking journey? | Map 10 stages from installation to paid bookings, including conversation engagement and booking intent. |
| How is the marketplace monetized? | Aggregate paid bookings by month and service type; reconcile gross merchandise value (GMV), fees and take rate. |
| Which buyers return? | Use first/second booking dates, window functions, repeat intervals and monthly cohort activity. |
| What does buyer inactivity look like? | Calculate days since the last paid booking at a fixed snapshot and flag inactivity beyond 90 days. |
| What might growth look like? | Build a directional six-month booking and GMV projection from recent observed volumes and growth rates. |

The original report combined these findings into recommendations and experiment proposals around customer onboarding, engagement and rebooking. This repository illustrates the methods, rather than disclosing company results or claiming that the proposals were implemented.

## Workflow

```mermaid
flowchart LR
    A[App and marketing events] --> E[SQL analytical models]
    B[Accounts and conversations] --> E
    C[Bookings and fees] --> E
    E --> F[Marketplace KPIs]
    E --> G[Booking funnel]
    E --> H[Retention and buyer value]
    E --> I[Growth projection]
    F --> J[BI dashboard]
    G --> J
    H --> J
    I --> J
```

This public version adapts representative PostgreSQL logic to DuckDB for a local, dependency-light demonstration. The data generator creates synthetic accounts, conversation interactions, bookings and aggregate event counts. It produces five tabular datasets and a dashboard image, with no need for a remote database or Tableau license.

## Run locally

Python 3.10 or later:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python demo.py
python -m unittest discover -s tests -v
```

Outputs are written to `output/` as CSVs and a PNG dashboard, ready for exploration or import into a BI tool.

## Repository layout

- `sql/schema.sql` — simplified relational model
- `sql/analytics.sql` — SQL views for marketplace performance, booking stages, buyer retention and growth
- `demo.py` — deterministic synthetic fixture, data exports and dashboard
- `tests/test_analytics.py` — reconciliation, cohort, snapshot and forecast tests

## Metric definitions

- **GMV:** total value of paid bookings. **Platform revenue:** associated fees. **Take rate:** total fees divided by GMV (weighted).
- **Activity funnel:** successive operational volumes at different grains (app events, conversations and bookings), not a linked user-level conversion cohort.
- **Retention:** paid booking activity by month since first paid booking. Unobservable future cohort periods are excluded. **Inactivity:** over 90 days without a paid booking at the fixed demo snapshot.
- **Buyer value:** observed lifetime platform revenue, not estimated future CLV. **Projection:** the last three observed months and the two growth intervals within that window; a scenario estimate, not a validated predictive model.

**Stack:** PostgreSQL · SQL · Tableau | DuckDB · Python · Matplotlib (reproducible portfolio version)
