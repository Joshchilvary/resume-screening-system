from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('screening/', views.screening, name='screening'),
    path('history/', views.history, name='history'),
    path('view/<str:filename>/', views.view_result, name='view_result'),
    path('download/<str:filename>/', views.download_result, name='download_result'),
    path('analytics/', views.analytics, name='analytics'),
]
