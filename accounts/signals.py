from django.contrib.auth.models import Group, Permission
from django.db.models.signals import post_migrate
from django.dispatch import receiver


@receiver(post_migrate, dispatch_uid="accounts.create_shop_groups")
def create_shop_groups(sender, using, **kwargs):
    if sender.label != "catalog":
        return

    permissions = Permission.objects.using(using).filter(
        content_type__app_label="catalog",
        codename__in=(
            "view_book",
            "add_book",
            "change_book",
            "view_category",
            "add_category",
            "change_category",
        ),
    )
    if permissions.count() != 6:
        return

    permission_by_name = {permission.codename: permission for permission in permissions}
    customers, _ = Group.objects.using(using).get_or_create(name="Customers")
    customers.permissions.set(
        [permission_by_name["view_book"], permission_by_name["view_category"]]
    )

    content_managers, _ = Group.objects.using(using).get_or_create(name="ContentManagers")
    content_managers.permissions.set(permissions)
