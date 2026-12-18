from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .assistant import answer
from .views import get_business


@login_required
def assistant_page(request):
    business = get_business(request.user)
    if not business:
        return redirect("product_list")
    question = request.POST.get("question", "").strip()[:300]
    reply, source = answer(business, question) if question else ("", "")
    return render(request, "inventory/assistant.html",
                  {"question": question, "reply": reply, "source": source})