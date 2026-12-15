from django.urls import path
from . import views

urlpatterns = [
    path('normal/', views.normal_api, name='normal-api'),
    path('optimized/', views.optimized_api, name='optimized-api'),
    path('cached/', views.cached_api, name='cached-api'),
]
