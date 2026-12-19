from django.shortcuts import render


def about(request):
    return render(request, "inventory/about.html")