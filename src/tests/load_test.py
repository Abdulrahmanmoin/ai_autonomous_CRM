"""
Load Testing — Locust

Simulates production traffic against the FlowCRM Customer Success FTE API.
Two user types with weighted traffic distribution:

  WebFormUser (weight=3):  Submits support forms via POST /support/submit
  HealthCheckUser (weight=1): Checks health and metrics endpoints

Run:
  locust -f src/tests/load_test.py --host=http://localhost:8000

PDF Reference: Exercise 3.2 (pages 59-60)
"""

import random
import string
from locust import HttpUser, task, between, tag


# ─────────────────────────────────────────────
# Random data generators
# ─────────────────────────────────────────────

FIRST_NAMES = [
    "Alice", "Bob", "Carol", "David", "Emma", "Frank", "Grace", "Henry",
    "Irene", "Jack", "Karen", "Leo", "Mia", "Noah", "Olivia", "Peter",
    "Quinn", "Rachel", "Sam", "Tina", "Uma", "Victor", "Wendy", "Xander",
]

LAST_NAMES = [
    "Johnson", "Smith", "Williams", "Brown", "Jones", "Garcia", "Miller",
    "Davis", "Rodriguez", "Martinez", "Anderson", "Taylor", "Thomas",
    "Hernandez", "Moore", "Martin", "Jackson", "Thompson", "White", "Lee",
]

CATEGORIES = ["general", "technical", "billing", "bug_report", "feedback"]
PRIORITIES = ["low", "medium", "high"]

SUBJECTS = [
    "Cannot login to my account",
    "Billing discrepancy on last invoice",
    "Feature request: dark mode",
    "Dashboard loading very slowly",
    "API key not working after renewal",
    "How to export data to CSV",
    "Integration with Slack not syncing",
    "Error 500 when saving settings",
    "Need to upgrade my subscription plan",
    "Password reset email not received",
    "Mobile app crashing on startup",
    "Custom report builder not generating",
    "Webhook delivery failures",
    "SSO configuration help needed",
    "Data migration from legacy system",
]

MESSAGES = [
    "I've been trying to resolve this issue for the past two days without success. "
    "Could you please help me troubleshoot? I've already tried clearing my cache "
    "and restarting my browser.",

    "This is urgent as it's affecting our entire team's productivity. We have a "
    "deadline coming up next week and need this resolved as soon as possible.",

    "I noticed this issue started occurring after the latest update. Everything was "
    "working fine before that. Is there a known bug related to this?",

    "We are evaluating FlowCRM for our enterprise deployment and need to understand "
    "the scalability options. Can you provide documentation on multi-tenant support?",

    "The error message I'm seeing is: 'Connection timed out after 30 seconds.' "
    "This happens consistently when I try to access the analytics dashboard.",

    "I would like to provide feedback on the new UI redesign. While the layout is "
    "cleaner, some features have become harder to find. Specifically, the export "
    "button and the team management section.",

    "Our billing shows a charge of $299 but our plan is $199/month. Can you please "
    "review and correct this? Our account ID is ACT-12345.",

    "I'm interested in the API rate limits for the enterprise plan. We expect to "
    "make approximately 10,000 API calls per hour during peak usage.",
]


def random_name() -> str:
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"


def random_email(name: str) -> str:
    first, last = name.lower().split()
    domain = random.choice(["example.com", "testcorp.io", "loadtest.dev", "acme.org"])
    return f"{first}.{last}@{domain}"


def random_submission() -> dict:
    name = random_name()
    return {
        "name": name,
        "email": random_email(name),
        "subject": random.choice(SUBJECTS),
        "category": random.choice(CATEGORIES),
        "priority": random.choice(PRIORITIES),
        "message": random.choice(MESSAGES),
    }


# ─────────────────────────────────────────────
# Locust User Classes
# ─────────────────────────────────────────────

class WebFormUser(HttpUser):
    """Simulates customers submitting support forms."""

    weight = 3
    wait_time = between(1, 5)

    @task(5)
    @tag("form")
    def submit_support_form(self):
        """POST /support/submit with randomized form data."""
        payload = random_submission()
        with self.client.post(
            "/support/submit",
            json=payload,
            catch_response=True,
        ) as resp:
            if resp.status_code == 200:
                data = resp.json()
                if "ticket_id" not in data:
                    resp.failure("Response missing ticket_id")
            else:
                resp.failure(f"Status {resp.status_code}")

    @task(1)
    @tag("form")
    def submit_invalid_form(self):
        """POST /support/submit with invalid data (should get 422)."""
        with self.client.post(
            "/support/submit",
            json={"name": "A", "email": "bad", "subject": "Hi", "category": "x", "message": "short"},
            catch_response=True,
        ) as resp:
            if resp.status_code == 422:
                resp.success()
            else:
                resp.failure(f"Expected 422, got {resp.status_code}")


class HealthCheckUser(HttpUser):
    """Simulates monitoring/ops checking health and metrics."""

    weight = 1
    wait_time = between(2, 10)

    @task(3)
    @tag("health")
    def check_health(self):
        """GET /health — verify system is up."""
        with self.client.get("/health", catch_response=True) as resp:
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") not in ("healthy", "degraded"):
                    resp.failure("Unexpected health status")
            else:
                resp.failure(f"Status {resp.status_code}")

    @task(2)
    @tag("metrics")
    def check_metrics(self):
        """GET /metrics/channels — verify metrics endpoint."""
        with self.client.get("/metrics/channels", catch_response=True) as resp:
            if resp.status_code == 200:
                data = resp.json()
                if "channels" not in data:
                    resp.failure("Response missing channels key")
            else:
                resp.failure(f"Status {resp.status_code}")

    @task(1)
    @tag("metrics")
    def check_metrics_custom_range(self):
        """GET /metrics/channels?hours=48 — custom time range."""
        hours = random.choice([1, 6, 12, 24, 48, 168])
        with self.client.get(
            f"/metrics/channels?hours={hours}", catch_response=True
        ) as resp:
            if resp.status_code == 200:
                resp.success()
            else:
                resp.failure(f"Status {resp.status_code}")
