from types import SimpleNamespace

from django.contrib.sessions.backends.signed_cookies import SessionStore
from django.test import SimpleTestCase

from orders.cart import Cart


class CartTests(SimpleTestCase):
    def setUp(self):
        self.cart = Cart(SimpleNamespace(session=SessionStore()))

    def test_add_product(self):
        self.cart.add(5, 2)

        self.assertEqual(self.cart.cart, {"5": 2})
        self.assertEqual(self.cart.session["cart"], {"5": 2})

    def test_add_same_product_twice_sums_quantity(self):
        self.cart.add(5)
        self.cart.add(5, 3)

        self.assertEqual(self.cart.cart["5"], 4)

    def test_set_quantity(self):
        self.cart.add(5)
        self.cart.set_quantity(5, 7)

        self.assertEqual(self.cart.cart["5"], 7)

    def test_set_quantity_below_one_removes_product(self):
        self.cart.add(5)
        self.cart.set_quantity(5, 0)

        self.assertNotIn("5", self.cart.cart)

    def test_clear(self):
        self.cart.add(1)
        self.cart.add(2)
        self.cart.clear()

        self.assertEqual(self.cart.cart, {})
        self.assertNotIn("cart", self.cart.session)
