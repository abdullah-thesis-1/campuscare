import factory
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.administration.models import Department


class DepartmentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Department
        django_get_or_create = ("code",)

    name = factory.Sequence(lambda n: f"Department {n}")
    code = factory.Sequence(lambda n: f"d{n}")


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User
        django_get_or_create = ("email",)
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f"user{n}@campus.edu.pk")
    full_name = "Test User"
    role = Role.STUDENT
    student_id = factory.Sequence(lambda n: f"22BSCS-{n:04d}")
    email_verified_at = factory.LazyFunction(timezone.now)

    @factory.post_generation
    def password(self, create, extracted, **kwargs):
        self.set_password(extracted or "Sprint#Ready26")
        if create:
            self.save()
