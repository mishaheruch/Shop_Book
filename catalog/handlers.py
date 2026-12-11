import logging

from django.shortcuts import render

logger = logging.getLogger(__name__) # e_shop.handlers


def handler404(request, exception):
    return render(request,"errors/404.html", status=404,)


def handler500(request):
    logger.exception("500:  {}".format(request.path))
    return render(request,"errors/500.html",status=500 , )