import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import translation

pytestmark = [pytest.mark.django_db, pytest.mark.integration]


def en_url(name, *args):
    with translation.override("en"):
        return reverse(name, args=args)


def test_urls_have_language_prefix():
    assert reverse("catalog:book_list") == "/uk/catalog/"
    assert en_url("catalog:book_list") == "/en/catalog/"


def test_webhook_url_has_no_language_prefix():
    assert reverse("stripe_webhook") == "/orders/stripe/webhook/"


def test_root_redirects_to_default_language(client, db):
    response = client.get("/")
    assert response.status_code == 302
    assert response.url == "/uk/"


def test_root_redirect_respects_accept_language(client, db):
    response = client.get("/", HTTP_ACCEPT_LANGUAGE="en")
    assert response.url == "/en/"


def test_ukrainian_page(client, book):
    content = client.get(reverse("catalog:book_list")).content.decode()
    assert '<html lang="uk">' in content
    assert "Книжковий магазин" in content
    assert "Усі книги" in content


def test_english_page(client, book):
    content = client.get(en_url("catalog:book_list")).content.decode()
    assert '<html lang="en">' in content
    assert "Bookshop" in content
    assert "All books" in content


def test_set_language_switches_url_prefix(client, book):
    response = client.post(
        reverse("set_language"),
        {"language": "en", "next": reverse("orders:cart")},
    )
    assert response.status_code == 302
    assert response.url == "/en/orders/cart/"
    assert client.cookies[settings.LANGUAGE_COOKIE_NAME].value == "en"
    assert "Your cart is empty." in client.get(response.url).content.decode()


@pytest.mark.parametrize("browser_language", ["en-US,en;q=0.9", "uk"])
def test_set_language_works_with_any_browser_language(client, db, browser_language):
    response = client.post(
        reverse("set_language"),
        {"language": "en", "next": "/uk/catalog/?q=test"},
        HTTP_ACCEPT_LANGUAGE=browser_language,
    )
    assert response.url == "/en/catalog/?q=test"

    response = client.post(
        reverse("set_language"),
        {"language": "uk", "next": "/en/catalog/"},
        HTTP_ACCEPT_LANGUAGE=browser_language,
    )
    assert response.url == "/uk/catalog/"


def test_flash_message_is_translated_to_english(client, book):
    response = client.post(en_url("orders:cart_add", book.pk), follow=True)
    assert "Item added to cart." in response.content.decode()


def test_greeting_for_logged_in_user(auth_client, user):
    content = auth_client.get(en_url("catalog:home")).content.decode()
    assert f"Welcome, {user.username}!" in content


def test_async_api_error_is_translated(client, db):
    response = client.get(en_url("catalog:api_book_detail", 999))
    assert response.json() == {"error": "Book not found."}


def test_checkout_form_labels_in_english(client, book):
    client.post(reverse("orders:cart_add", args=[book.pk]))
    content = client.get(en_url("orders:checkout")).content.decode()
    assert "Delivery method" in content
    assert "Cash on delivery" in content
