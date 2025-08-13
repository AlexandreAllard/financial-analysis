from django.urls import path
from .views import sse_ticks, history
from .explain.views import explain, explain_llm

urlpatterns = [
	path("sse/ticks", sse_ticks),
	path("history", history),
	path("explain", explain),
	path("explain/llm", explain_llm),
]
