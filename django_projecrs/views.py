from django.utils import translation
from django.views.i18n import set_language as django_set_language


def set_language(request):
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    path_language = translation.get_language_from_path(next_url)
    with translation.override(path_language or translation.get_language()):
        return django_set_language(request)
