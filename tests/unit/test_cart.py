from types import SimpleNamespace

import pytest
from django.contrib.sessions.backends.signed_cookies import SessionStore

from orders.cart import Cart


@pytest.fixture
def cart():
    return Cart(SimpleNamespace(session=SessionStore()))


def test_cart_add_new_product(cart):
    cart.add(5, 2)
    assert cart.cart == {"5": 2}
    assert cart.session["cart"] == {"5": 2}


def test_cart_add_same_product_accumulates(cart):
    cart.add(5)
    cart.add(5, 3)
    assert cart.cart["5"] == 4


def test_cart_set_quantity(cart):
    cart.add(5)
    cart.set_quantity(5, 7)
    assert cart.cart["5"] == 7


def test_cart_set_quantity_below_one_removes(cart):
    cart.add(5)
    cart.set_quantity(5, 0)
    assert "5" not in cart.cart


def test_cart_clear(cart):
    cart.add(1)
    cart.add(2)
    cart.clear()
    assert cart.cart == {}
    assert "cart" not in cart.session
