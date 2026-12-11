class Cart:
    """Session-backed cart operations for catalog books."""

    session_key = "cart"

    def __init__(self, request):
        self.session = request.session
        self.cart = self.session.get(self.session_key, {})

    @staticmethod
    def _key(product):
        return str(getattr(product, "pk", product))

    def add(self, product, quantity=1):
        key = self._key(product)
        self.cart[key] = int(self.cart.get(key, 0)) + int(quantity)
        self._save()

    def set_quantity(self, product, quantity):
        key = self._key(product)
        if quantity < 1:
            self.remove(product)
            return
        self.cart[key] = int(quantity)
        self._save()

    def remove(self, product):
        self.cart.pop(self._key(product), None)
        self._save()

    def clear(self):
        self.session.pop(self.session_key, None)
        self.cart = {}
        self.session.modified = True

    def _save(self):
        self.session[self.session_key] = self.cart
        self.session.modified = True
