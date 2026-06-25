"""
Perfwright — E-Commerce Soak Test
Tool: Locust (https://locust.io)
Author: Perfwright (perfwright.com)

Distributed Locust scenario simulating browse, cart, and checkout flows
over an extended run. Includes custom wait time distributions.

Usage (single process):
    locust -f locustfile.py --host https://shop.example.com

Usage (distributed — 4 workers):
    locust -f locustfile.py --master &
    locust -f locustfile.py --worker --master-host=127.0.0.1  # × 4

Override target host:
    locust -f locustfile.py --host https://staging.myshop.com
"""

import random
import time
import logging
from typing import Optional

from locust import HttpUser, TaskSet, between, events, task
from locust.exception import RescheduleTask

logger = logging.getLogger("perfwright")

# ---------------------------------------------------------------------------
# Product catalogue — swap with realistic IDs for your target
# ---------------------------------------------------------------------------
PRODUCT_IDS = list(range(1, 51))          # 50 catalogue items
CATEGORY_SLUGS = ["electronics", "apparel", "home", "sports", "books"]
COUPON_CODES = ["SAVE10", "PERF20", "TEST"]


# ---------------------------------------------------------------------------
# Custom wait time: log-normal distribution
# Simulates human think-time more realistically than uniform between().
# Mean ≈ 3 s, most values between 1-8 s, rare outliers up to ~20 s.
# ---------------------------------------------------------------------------
def lognormal_wait(user):
    """Log-normal think time (μ=1.0, σ=0.5) — values in seconds."""
    return max(0.5, random.lognormvariate(1.0, 0.5))


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------
def _json_or_none(response):
    try:
        return response.json()
    except Exception:
        return None


def _pick(lst):
    return random.choice(lst)


# ---------------------------------------------------------------------------
# TaskSet: Browsing flow
# Weight: highest — most users just browse
# ---------------------------------------------------------------------------
class BrowseFlow(TaskSet):

    @task(5)
    def view_homepage(self):
        with self.client.get("/", name="[browse] homepage", catch_response=True) as r:
            if r.status_code != 200:
                r.failure(f"Unexpected status {r.status_code}")

    @task(4)
    def list_category(self):
        category = _pick(CATEGORY_SLUGS)
        with self.client.get(
            f"/categories/{category}",
            name="[browse] category listing",
            catch_response=True,
        ) as r:
            if r.status_code not in (200, 206):
                r.failure(f"Category list failed: {r.status_code}")

    @task(6)
    def view_product(self):
        pid = _pick(PRODUCT_IDS)
        with self.client.get(
            f"/products/{pid}",
            name="[browse] product detail",
            catch_response=True,
        ) as r:
            if r.status_code == 404:
                r.failure(f"Product {pid} not found")
            elif r.status_code != 200:
                r.failure(f"Unexpected status {r.status_code}")

    @task(2)
    def search(self):
        query = _pick(["wireless", "cotton", "organic", "portable", "premium"])
        with self.client.get(
            f"/search?q={query}&limit=20",
            name="[browse] search",
            catch_response=True,
        ) as r:
            if r.status_code != 200:
                r.failure(f"Search failed: {r.status_code}")

    @task(1)
    def stop_browsing(self):
        """Transition to the parent user's next scheduled task."""
        self.interrupt()

    def wait_time(self):
        return lognormal_wait(self.user)


# ---------------------------------------------------------------------------
# TaskSet: Cart flow
# Weight: moderate — subset of browsers add to cart
# ---------------------------------------------------------------------------
class CartFlow(TaskSet):

    def on_start(self):
        self._session_cart: list[int] = []

    @task(3)
    def add_to_cart(self):
        pid = _pick(PRODUCT_IDS)
        payload = {"product_id": pid, "quantity": random.randint(1, 3)}
        with self.client.post(
            "/cart/items",
            json=payload,
            name="[cart] add item",
            catch_response=True,
        ) as r:
            if r.status_code in (200, 201):
                self._session_cart.append(pid)
            else:
                r.failure(f"Add to cart failed: {r.status_code}")

    @task(2)
    def view_cart(self):
        with self.client.get("/cart", name="[cart] view cart", catch_response=True) as r:
            if r.status_code != 200:
                r.failure(f"View cart failed: {r.status_code}")

    @task(1)
    def apply_coupon(self):
        if not self._session_cart:
            raise RescheduleTask()
        code = _pick(COUPON_CODES)
        with self.client.post(
            "/cart/coupons",
            json={"code": code},
            name="[cart] apply coupon",
            catch_response=True,
        ) as r:
            # 422 = invalid coupon — expected in soak; not a failure
            if r.status_code not in (200, 422):
                r.failure(f"Coupon apply failed: {r.status_code}")

    @task(1)
    def remove_item(self):
        if not self._session_cart:
            raise RescheduleTask()
        pid = self._session_cart.pop(0)
        with self.client.delete(
            f"/cart/items/{pid}",
            name="[cart] remove item",
            catch_response=True,
        ) as r:
            if r.status_code not in (200, 204, 404):
                r.failure(f"Remove item failed: {r.status_code}")

    @task(1)
    def proceed_to_checkout(self):
        self.interrupt()

    def wait_time(self):
        return lognormal_wait(self.user)


# ---------------------------------------------------------------------------
# TaskSet: Checkout flow
# Weight: lowest — only a fraction complete purchase
# ---------------------------------------------------------------------------
class CheckoutFlow(TaskSet):

    def on_start(self):
        self._order_id: Optional[str] = None

    @task(1)
    def start_checkout(self):
        with self.client.post(
            "/checkout/sessions",
            name="[checkout] start session",
            catch_response=True,
        ) as r:
            if r.status_code in (200, 201):
                body = _json_or_none(r)
                self._order_id = body.get("session_id") if body else None
            else:
                r.failure(f"Checkout session failed: {r.status_code}")

    @task(1)
    def submit_shipping(self):
        payload = {
            "full_name": "Test Buyer",
            "address": "123 Load Test Ave",
            "city": "Performanceville",
            "postal_code": "00000",
            "country": "PH",
        }
        with self.client.put(
            "/checkout/shipping",
            json=payload,
            name="[checkout] submit shipping",
            catch_response=True,
        ) as r:
            if r.status_code not in (200, 204):
                r.failure(f"Shipping submit failed: {r.status_code}")

    @task(1)
    def select_payment(self):
        payload = {"method": "credit_card", "token": "tok_test_visa"}
        with self.client.put(
            "/checkout/payment",
            json=payload,
            name="[checkout] select payment",
            catch_response=True,
        ) as r:
            if r.status_code not in (200, 204):
                r.failure(f"Payment select failed: {r.status_code}")

    @task(1)
    def place_order(self):
        with self.client.post(
            "/checkout/orders",
            name="[checkout] place order",
            catch_response=True,
        ) as r:
            if r.status_code in (200, 201):
                logger.debug("Order placed successfully")
            else:
                r.failure(f"Order placement failed: {r.status_code}")
        # Return to browsing after purchase
        self.interrupt()

    def wait_time(self):
        # Slightly longer think time during checkout — users are reading
        return max(1.0, random.lognormvariate(1.2, 0.4))


# ---------------------------------------------------------------------------
# User model
# Weighted task distribution drives realistic funnel:
#   80 % browsing → 15 % cart → 5 % checkout
# ---------------------------------------------------------------------------
class ShopperUser(HttpUser):
    """Simulates a realistic e-commerce shopper session."""

    wait_time = lognormal_wait  # top-level think time between task sets

    tasks = {
        BrowseFlow: 16,    # ~80 %
        CartFlow: 3,       # ~15 %
        CheckoutFlow: 1,   # ~5 %
    }

    def on_start(self):
        """Optional: log in before the session starts."""
        # Uncomment and adapt if target requires authentication:
        #
        # r = self.client.post("/auth/login", json={
        #     "email": f"loadtest+{self.environment.runner.user_count}@example.com",
        #     "password": "TestPassword1!"
        # }, name="[auth] login")
        # if r.status_code == 200:
        #     token = r.json().get("access_token")
        #     self.client.headers.update({"Authorization": f"Bearer {token}"})
        pass


# ---------------------------------------------------------------------------
# Locust event hooks — soak-specific reporting
# ---------------------------------------------------------------------------
@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    logger.info("=== Perfwright Soak Test started ===")
    logger.info(f"Target host: {environment.host}")


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    stats = environment.runner.stats
    total = stats.total
    logger.info("=== Perfwright Soak Test finished ===")
    logger.info(f"Total requests : {total.num_requests}")
    logger.info(f"Failures       : {total.num_failures}")
    logger.info(f"Failure rate   : {total.fail_ratio:.2%}")
    logger.info(f"Avg response   : {total.avg_response_time:.1f} ms")
    logger.info(f"95th pct       : {total.get_response_time_percentile(0.95):.1f} ms")
    logger.info("=====================================")
