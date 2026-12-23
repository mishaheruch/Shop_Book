import pytest
from django.utils import translation

from tests.factories import (
    BookFactory,
    CategoryFactory,
    ContentManagerFactory,
    UserFactory,
)


@pytest.fixture(autouse=True)
def default_language():
    with translation.override("uk"):
        yield


@pytest.fixture
def user(db):
    return UserFactory()


@pytest.fixture
def auth_client(client, user):
    client.force_login(user)
    return client


@pytest.fixture
def manager(db):
    return ContentManagerFactory()


@pytest.fixture
def manager_client(client, manager):
    client.force_login(manager)
    return client


@pytest.fixture
def category(db):
    return CategoryFactory(name="Фантастика", slug="fantasy")


@pytest.fixture
def book(category):
    return BookFactory(title="Дюна", author="Френк Герберт", price="300.00", stock=5, category=category)


@pytest.fixture
def stripe_session():
    class FakeSession:
        id = "cs_test_123"
        url = "https://checkout.stripe.com/c/pay/cs_test_123"

    return FakeSession()
