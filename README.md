# E-Commerce Soak Test

**Tool:** Locust · Python  
**Author:** [Perfwright](https://perfwright.com)

Distributed Locust scenario simulating browse, cart, and checkout flows over an extended run. Includes custom wait time distributions.

## What it tests

A realistic shopper funnel across three task sets:

| Flow | Tasks | Funnel weight |
|---|---|---|
| Browse | Homepage, category listing, product detail, search | ~80 % |
| Cart | Add item, view cart, apply coupon, remove item | ~15 % |
| Checkout | Start session, shipping, payment, place order | ~5 % |

## Custom wait time

Think time uses a **log-normal distribution** (`μ=1.0, σ=0.5`) rather than a flat uniform range. This produces a realistic spread: most pauses are 1–5 s, with occasional longer pauses — matching real user behaviour without artificially compressing load.

## Usage

### Single process (local)

```bash
pip install -r requirements.txt

# Headless
locust -f locustfile.py \
  --host https://shop.example.com \
  --users 100 \
  --spawn-rate 5 \
  --run-time 2h \
  --headless

# Web UI (open http://localhost:8089)
locust -f locustfile.py --host https://shop.example.com
```

### Distributed (master + workers)

```bash
# Terminal 1 — master
locust -f locustfile.py --master --host https://shop.example.com

# Terminals 2–5 — workers (run on same or separate machines)
locust -f locustfile.py --worker --master-host 127.0.0.1
```

### Recommended soak parameters

```bash
locust -f locustfile.py \
  --host https://shop.example.com \
  --users 200 \
  --spawn-rate 2 \
  --run-time 4h \
  --headless \
  --html soak-report.html
```

## Task set structure

```
ShopperUser
├── BrowseFlow (weight 16)
│   ├── view_homepage       × 5
│   ├── list_category       × 4
│   ├── view_product        × 6
│   ├── search              × 2
│   └── stop_browsing       × 1  → interrupt
├── CartFlow (weight 3)
│   ├── add_to_cart         × 3
│   ├── view_cart           × 2
│   ├── apply_coupon        × 1
│   ├── remove_item         × 1
│   └── proceed_to_checkout × 1  → interrupt
└── CheckoutFlow (weight 1)
    ├── start_checkout      × 1
    ├── submit_shipping     × 1
    ├── select_payment      × 1
    └── place_order         × 1  → interrupt
```

## Prerequisites

- Python 3.9+
- Locust 2.20+

```bash
pip install -r requirements.txt
```

## Authentication

The `on_start` method in `ShopperUser` includes a commented-out login block. Uncomment and adapt it if your target requires session-based or token-based authentication before the user journey begins.
