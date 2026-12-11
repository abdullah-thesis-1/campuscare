"""Create fictional demo data: `python manage.py seed_demo [--reset]` (constitution Art. 7.4 / master prompt 7.4).

Idempotent: running it twice does not duplicate anything. Sprint 1 seeds reference data and users;
complaints and appointments are added to this command in later sprints.
"""

import os
from datetime import date
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.administration.models import Category, Department, Holiday, ServiceOffice, SLARule

SERVICE_DEPTS = [
    ("IT Support", "it"),
    ("Hostel", "hostel"),
    ("Maintenance", "maint"),
    ("Accounts", "accounts"),
    ("Academics", "academics"),
    ("Student Affairs", "affairs"),
    ("Transport", "transport"),
    ("Cafeteria", "cafe"),
]
ACADEMIC_DEPTS = [
    ("Computer Science", "cs"),
    ("Software Engineering", "se"),
    ("Electrical Engineering", "ee"),
    ("Business Administration", "bba"),
]
CATEGORIES = [  # name, department code, always_confidential, allow_anonymous, needs_sub_label
    ("IT", "it", False, True, False),
    ("Hostel", "hostel", False, True, False),
    ("Maintenance", "maint", False, True, False),
    ("Academics", "academics", False, True, False),
    ("Accounts / Fees", "accounts", False, False, False),
    ("Transport", "transport", False, True, False),
    ("Cafeteria", "cafe", False, True, False),
    ("Harassment", "affairs", True, True, False),
    ("Other", "affairs", False, True, True),
]
OFFICES = [
    ("Counseling", "affairs", 45, "Room A-03"),
    ("IT Help Desk", "it", 30, "Room B-12"),
    ("Hostel Warden", "hostel", 20, "Block C office"),
    ("Accounts", "accounts", 15, "Admin block, counter 2"),
    ("Academic Advisor", "academics", 30, "Faculty wing F-21"),
]
SLA = [
    ("CRITICAL", 2, 24, False),
    ("HIGH", 8, 48, True),
    ("MEDIUM", 24, 40, True),
    ("LOW", 48, 80, True),
]
HOLIDAYS = [
    (date(2026, 12, 25), "Quaid-e-Azam Day"),
    (date(2027, 2, 5), "Kashmir Solidarity Day"),
    (date(2027, 3, 23), "Pakistan Day"),
]
STAFF_NAMES = [
    "Bilal Ahmed",
    "Sara Iqbal",
    "Kamran Javed",
    "Maria Aslam",
    "Faisal Butt",
    "Nida Rehman",
    "Adeel Shah",
    "Saima Khalid",
    "Waqas Anjum",
    "Rida Fatima",
    "Junaid Akram",
    "Amna Riaz",
    "Hassan Raza",
    "Mehwish Ali",
    "Talha Nadeem",
    "Iqra Saleem",
    "Noman Haider",
    "Aliya Gul",
]
STUDENT_NAMES = [
    "Ayesha Khan",
    "Hamza Ali",
    "Zara Ahmed",
    "Usman Tariq",
    "Fatima Noor",
    "Omar Siddiqui",
    "Hina Malik",
    "Zain Raza",
    "Sana Javed",
    "Ali Hassan",
]


class Command(BaseCommand):
    help = "Seed fictional demo data (idempotent)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--reset", action="store_true", help="Delete demo users first (keeps superusers)."
        )

    @transaction.atomic
    def handle(self, *args: Any, **opts: Any) -> None:
        if opts["reset"]:
            from apps.complaints.models import Complaint, ReferenceCounter

            Complaint.objects.all().delete()
            ReferenceCounter.objects.all().delete()
            User.objects.filter(is_superuser=False, email__endswith="@campus.edu.pk").delete()
        depts = self._reference_data()
        self._users(depts, os.environ.get("DEMO_PASSWORD", "Campus#2026"))
        self._complaints()
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {Department.objects.count()} departments, {User.objects.count()} users. "
                "Seeded demo complaints. Log in as student1@campus.edu.pk, staff.it1@campus.edu.pk, dh.it@campus.edu.pk or "
                "admin@campus.edu.pk with DEMO_PASSWORD from .env."
            )
        )

    def _reference_data(self) -> dict[str, Department]:
        depts: dict[str, Department] = {}
        for name, code in SERVICE_DEPTS:
            depts[code], _ = Department.objects.get_or_create(code=code, defaults={"name": name})
        for name, code in ACADEMIC_DEPTS:
            depts[code], _ = Department.objects.get_or_create(
                code=code, defaults={"name": name, "handles_complaints": False}
            )
        for name, code, conf, anon, sub in CATEGORIES:
            Category.objects.get_or_create(
                name=name,
                defaults={
                    "default_department": depts[code],
                    "always_confidential": conf,
                    "allow_anonymous": anon,
                    "needs_sub_label": sub,
                },
            )
        for name, code, minutes, loc in OFFICES:
            ServiceOffice.objects.get_or_create(
                name=name,
                defaults={
                    "department": depts[code],
                    "default_slot_minutes": minutes,
                    "location": loc,
                },
            )
        for prio, first, fix, business in SLA:
            SLARule.objects.get_or_create(
                priority=prio,
                defaults={
                    "first_response_hours": first,
                    "resolution_hours": fix,
                    "business_hours_only": business,
                },
            )
        for d, name in HOLIDAYS:
            Holiday.objects.get_or_create(date=d, defaults={"name": name})
        return depts

    def _complaints(self) -> None:
        """A few complaints in different states, created through the real services."""
        from apps.complaints import services
        from apps.complaints.models import Complaint

        if Complaint.objects.exists():
            return
        cat = {c.name: c for c in Category.objects.all()}
        students = [User.objects.get(email=f"student{i}@campus.edu.pk") for i in range(1, 6)]
        staff = {
            code: User.objects.get(email=f"staff.{code}1@campus.edu.pk")
            for code in ("it", "hostel", "maint")
        }
        heads = {
            code: User.objects.get(email=f"dh.{code}@campus.edu.pk")
            for code in ("it", "hostel", "maint")
        }
        rows = [
            (
                0,
                "Wi-Fi keeps dropping in the library",
                "The library Wi-Fi disconnects every few minutes on the second floor since Monday.",
                "IT",
                "MEDIUM",
                "it",
                "IN_PROGRESS",
            ),
            (
                0,
                "Ceiling fan not working in room C-12",
                "The ceiling fan in hostel block C room 12 stopped working two days ago and it is very hot.",
                "Maintenance",
                "MEDIUM",
                "maint",
                "ASSIGNED",
            ),
            (
                1,
                "LMS login fails with an error",
                "When I log in to the LMS it shows an internal error page. I cannot submit my assignment.",
                "IT",
                "HIGH",
                "it",
                "RESOLVED",
            ),
            (
                2,
                "Hot water unavailable in hostel block A",
                "There has been no hot water in hostel block A washrooms for three days now this week.",
                "Hostel",
                "LOW",
                "hostel",
                "SUBMITTED",
            ),
            (
                3,
                "Projector in room B-204 flickers",
                "The projector in lecture room B-204 flickers constantly so slides cannot be read in class.",
                "IT",
                "LOW",
                "it",
                "SUBMITTED",
            ),
            (
                4,
                "Water leaking from washroom ceiling",
                "Water is leaking from the ceiling of the ground floor washroom in the admin block near the stairs.",
                "Maintenance",
                "HIGH",
                "maint",
                "ON_HOLD",
            ),
        ]
        for idx, title, desc, category, prio, code, target in rows:
            c = services.submit_complaint(
                students[idx], title=title, description=desc, category=cat[category], priority=prio
            )
            if target == "SUBMITTED":
                continue
            services.transition(c, heads[code], "ASSIGNED", assignee=staff[code])
            if target == "ASSIGNED":
                continue
            services.transition(c, staff[code], "IN_PROGRESS")
            if target == "ON_HOLD":
                services.transition(
                    c, staff[code], "ON_HOLD", note="Waiting for the plumber to bring a spare part."
                )
            if target == "RESOLVED":
                services.transition(
                    c,
                    staff[code],
                    "RESOLVED",
                    note="Cleared the stuck LMS session for this account and confirmed login works.",
                )

    def _users(self, depts: dict[str, Department], password: str) -> None:
        now = timezone.now()

        def user(email: str, full_name: str, role: str, **extra: Any) -> User:
            u, created = User.objects.get_or_create(
                email=email,
                defaults={"full_name": full_name, "role": role, "email_verified_at": now, **extra},
            )
            if created:
                u.set_password(password)
                u.save()
            return u

        user(
            "admin@campus.edu.pk",
            "Sana Rauf",
            Role.ADMIN,
            staff_id="STF-0001",
            is_staff=True,
            is_superuser=True,
        )
        heads = {
            "it": ("Imran Qureshi", "STF-0007"),
            "hostel": ("Rabia Anwar", "STF-0008"),
            "maint": ("Tariq Mehmood", "STF-0009"),
            "accounts": ("Hina Saeed", "STF-0010"),
            "academics": ("Asad Khan", "STF-0011"),
            "affairs": ("Nadia Shah", "STF-0012"),
        }
        for code, (name, sid) in heads.items():
            h = user(
                f"dh.{code}@campus.edu.pk",
                name,
                Role.DEPT_HEAD,
                staff_id=sid,
                department=depts[code],
            )
            Department.objects.filter(pk=depts[code].pk, head__isnull=True).update(head=h)
        n = 100
        for code in heads:
            for i in (1, 2, 3):
                name = STAFF_NAMES[n - 100]
                n += 1
                user(
                    f"staff.{code}{i}@campus.edu.pk",
                    name,
                    Role.STAFF,
                    staff_id=f"STF-0{n}",
                    department=depts[code],
                )
        for i, name in enumerate(STUDENT_NAMES, start=1):
            user(
                f"student{i}@campus.edu.pk",
                name,
                Role.STUDENT,
                student_id=f"22BSCS-{400 + i:04d}",
                department=depts["cs"],
            )
