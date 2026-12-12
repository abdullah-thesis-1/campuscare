"""Load test (constitution Art. 13, performance). Run against a running server with demo data:

  locust -f tests/performance/locustfile.py --host http://localhost:8000 --headless ^
         -u 8 -r 1 -t 2m --csv reports/perf --html reports/perf.html

Users log in once through the JWT API (the login endpoint allows 10 per minute per IP, so keep
-u at 10 or less), then browse like real people. The run fails (exit code 1) if the targets below
are missed, so it can be used as a quality gate.
"""

from __future__ import annotations

import itertools
import os
import secrets

from locust import HttpUser, between, events, task

PASSWORD = os.environ.get("DEMO_PASSWORD", "Campus#2026")  # pragma: allowlist secret
STUDENTS = itertools.cycle(f"student{i}@campus.edu.pk" for i in range(1, 7))
STAFF = itertools.cycle(["staff.it1@campus.edu.pk", "dh.it@campus.edu.pk"])

P95_TARGET_MS = int(os.environ.get("PERF_P95_MS", "800"))
FAIL_RATIO_TARGET = float(os.environ.get("PERF_FAIL_RATIO", "0.01"))
SUGGEST_TEXT = [
    (
        "Wi-Fi not working in hostel",
        "The wifi network in hostel block C is not working since morning.",
    ),
    ("Fan broken in room 12", "The ceiling fan in room 12 is broken and makes a loud noise."),
    ("Fee challan wrong", "My fee challan shows an extra fine that I already paid last month."),
]


class _ApiUser(HttpUser):
    abstract = True
    wait_time = between(1, 3)
    email = ""

    def on_start(self) -> None:
        with self.client.post(
            "/api/v1/auth/login/",
            json={"email": self.email, "password": PASSWORD},
            name="POST /auth/login",
            catch_response=True,
        ) as r:
            if r.status_code != 200:
                r.failure(f"login {r.status_code}: {r.text[:120]}")
                self.stop(force=True)
                return
            self.client.headers["Authorization"] = f"Bearer {r.json()['access']}"
        self.ids = [
            c["id"]
            for c in self.client.get("/api/v1/complaints/", name="GET /complaints").json()[
                "results"
            ]
        ]


class Student(_ApiUser):
    weight = 3

    def on_start(self) -> None:
        self.email = next(STUDENTS)
        super().on_start()

    @task(4)
    def list_my_complaints(self) -> None:
        self.client.get("/api/v1/complaints/?status=OPEN", name="GET /complaints?status")

    @task(2)
    def open_a_complaint(self) -> None:
        if self.ids:
            self.client.get(
                f"/api/v1/complaints/{secrets.choice(self.ids)}/", name="GET /complaints/{id}"
            )

    @task(2)
    def ai_suggestion(self) -> None:
        title, text = secrets.choice(SUGGEST_TEXT)
        self.client.post(
            "/api/v1/complaints/suggest/",
            json={"title": title, "description": text},
            name="POST /suggest",
        )

    @task(1)
    def notifications(self) -> None:
        self.client.get("/api/v1/notifications/unread-count/", name="GET /notifications/unread")


class Staff(_ApiUser):
    weight = 1

    def on_start(self) -> None:
        self.email = next(STAFF)
        super().on_start()

    @task(3)
    def queue(self) -> None:
        self.client.get(
            "/api/v1/complaints/?ordering=resolution_due", name="GET /complaints?ordering"
        )

    @task(2)
    def detail_and_comments(self) -> None:
        if self.ids:
            cid = secrets.choice(self.ids)
            self.client.get(f"/api/v1/complaints/{cid}/", name="GET /complaints/{id}")
            self.client.get(
                f"/api/v1/complaints/{cid}/comments/", name="GET /complaints/{id}/comments"
            )


class Anonymous(HttpUser):
    weight = 1
    wait_time = between(2, 5)

    @task
    def health_and_landing(self) -> None:
        self.client.get("/health/", name="GET /health")
        self.client.get("/", name="GET / (landing)")


@events.quitting.add_listener
def _quality_gate(environment, **_kw) -> None:  # type: ignore[no-untyped-def]
    total = environment.stats.total
    p95 = total.get_response_time_percentile(0.95) or 0
    ratio = total.fail_ratio
    ok = p95 <= P95_TARGET_MS and ratio <= FAIL_RATIO_TARGET
    print(
        f"\nPerformance gate: p95 {p95:.0f} ms (target {P95_TARGET_MS}), "
        f"failures {ratio:.2%} (target {FAIL_RATIO_TARGET:.0%}), "
        f"{total.num_requests} requests, {total.total_rps:.1f} req/s -> {'PASS' if ok else 'FAIL'}"
    )
    environment.process_exit_code = 0 if ok else 1
