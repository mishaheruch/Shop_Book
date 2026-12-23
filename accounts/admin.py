from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.translation import gettext_lazy as _

from .models import CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + ((_("Додаткова інформація"), {"fields": ("phone",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + ((_("Додаткова інформація"), {"fields": ("phone",)}),)
    list_display = ("username", "email", "first_name", "last_name", "is_staff")
