from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('healthz/', views.healthz, name='healthz'),
    path('register/', views.register, name='register'),
    path('login/', views.UserLoginView.as_view(), name='login'),
    path('logout/', views.UserLogoutView.as_view(), name='logout'),
    path('screening/', views.screening, name='screening'),
    path('history/', views.history, name='history'),
    path('view/<uuid:run_id>/', views.view_result, name='view_result'),
    path('download/<uuid:run_id>/', views.download_result, name='download_result'),
    path('analytics/', views.analytics, name='analytics'),
]
