"""Load profile (PRD §9.1): 50 concurrent users, list/detail p95 < 500 ms on 5,000 items.

Set LOAD_EMAIL / LOAD_PASSWORD, and first run `python -m app.seeds.load_test` in the API container
to create that account with 5,000 items.
"""

import os

from locust import HttpUser, between, task


class ManagerUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self) -> None:
        r = self.client.post(
            "/api/v1/auth/login",
            json={"email": os.environ["LOAD_EMAIL"], "password": os.environ["LOAD_PASSWORD"]},
        )
        self.client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

    @task(5)
    def dashboard(self) -> None:
        self.client.get("/api/v1/dashboard/summary")

    @task(10)
    def list_items(self) -> None:
        self.client.get("/api/v1/items?page_size=25&status=expiring_30")

    @task(3)
    def search(self) -> None:
        self.client.get("/api/v1/items?q=fire")

    @task(2)
    def notifications(self) -> None:
        self.client.get("/api/v1/notifications")
