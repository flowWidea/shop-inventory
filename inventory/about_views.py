from django.shortcuts import render


def about(request):
    return render(request, "inventory/about.html")


def food_management(request):
    return render(request, "inventory/food_management.html")