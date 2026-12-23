from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.models import Group
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import reverse_lazy
from django.utils.translation import gettext as _
from django.views.generic import CreateView

from .forms import RegisterForm


class RegisterView(CreateView):
    """Реєстрація покупця з автоматичним входом після успіху."""

    form_class = RegisterForm
    template_name = "accounts/register.html"
    success_url = reverse_lazy("catalog:home")

    def form_valid(self, form):
        """Створює користувача, додає його до групи ``Customers`` і виконує вхід."""
        response = super().form_valid(form)
        customers, _created = Group.objects.get_or_create(name="Customers")
        self.object.groups.add(customers)
        login(
            self.request,
            self.object,
            backend="django.contrib.auth.backends.ModelBackend",
        )
        messages.success(self.request, _("Реєстрація успішна. Ви увійшли в обліковий запис."))
        return response


class AccountLoginView(LoginView):
    """Вхід за логіном і паролем; після входу повертає на сторінку з ``next``."""

    template_name = "accounts/login.html"
