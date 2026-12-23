from django.conf import settings
from django.test import TestCase, tag
from django.urls import reverse
from django.utils import translation

from accounts.factories import UserFactory
from catalog.factories import BookFactory


def en_url(name, *args):
    with translation.override("en"):
        return reverse(name, args=args)


@tag("integration")
class LanguageSwitchFlowTests(TestCase):
    def setUp(self):
        self.book = BookFactory(title="Дюна")

    def tearDown(self):
        translation.activate(settings.LANGUAGE_CODE)

    def test_root_redirects_to_default_language(self):
        response = self.client.get("/")

        self.assertRedirects(response, "/uk/", fetch_redirect_response=False)

    def test_pages_in_both_languages(self):
        uk_page = self.client.get(reverse("catalog:book_list"))
        en_page = self.client.get(en_url("catalog:book_list"))

        self.assertContains(uk_page, '<html lang="uk">')
        self.assertContains(uk_page, "Усі книги")
        self.assertContains(en_page, '<html lang="en">')
        self.assertContains(en_page, "All books")

    def test_switch_language_and_back(self):
        response = self.client.post(
            reverse("set_language"),
            {"language": "en", "next": "/uk/catalog/?q=test"},
            HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9",
        )
        self.assertEqual(response.url, "/en/catalog/?q=test")
        self.assertEqual(self.client.cookies[settings.LANGUAGE_COOKIE_NAME].value, "en")

        response = self.client.post(
            reverse("set_language"),
            {"language": "uk", "next": "/en/catalog/"},
            HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9",
        )
        self.assertEqual(response.url, "/uk/catalog/")

    def test_english_flash_message_and_greeting(self):
        user = UserFactory(username="reader")
        self.client.force_login(user)

        response = self.client.post(en_url("orders:cart_add", self.book.pk), follow=True)

        self.assertContains(response, "Item added to cart.")
        self.assertContains(response, "Welcome, reader!")
