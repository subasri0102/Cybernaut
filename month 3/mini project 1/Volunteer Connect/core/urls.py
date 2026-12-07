from django.urls import path
from . import views
urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register, name='register'),
    path('login/', views.user_login, name='login'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('logout/', views.user_logout, name='logout'),
    path('shifts/', views.book_shift, name='shifts'),
    path('create-event/', views.create_event, name='create_event'),
    path('create-shift/', views.create_shift, name='create_shift'),
    path('manage-attendance/', views.manage_attendance, name='manage_attendance'),
    path('create-zone/', views.create_zone, name='create_zone'),
    path('create-announcement/', views.create_announcement, name='create_announcement'),
]
    