import factory
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission

DEFAULT_PASSWORD = "test-password-123"


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = get_user_model()
        django_get_or_create = ("username",)

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.LazyAttribute(lambda user: f"{user.username}@example.com")
    first_name = "Тест"
    last_name = "Користувач"
    phone = "+380501234567"
    password = factory.django.Password(DEFAULT_PASSWORD)


class SuperUserFactory(UserFactory):
    username = factory.Sequence(lambda n: f"admin{n}")
    is_staff = True
    is_superuser = True


class ContentManagerFactory(UserFactory):
    class Meta:
        skip_postgeneration_save = True

    username = factory.Sequence(lambda n: f"manager{n}")

    @factory.post_generation
    def book_permissions(self, create, extracted, **kwargs):
        if not create:
            return
        codenames = extracted or ("add_book", "change_book", "delete_book")
        self.user_permissions.add(
            *Permission.objects.filter(content_type__app_label="catalog", codename__in=codenames)
        )
