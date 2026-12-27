from django.urls import path
from django.contrib.auth import views as auth
from . import views as v

urlpatterns = [
    path('', v.home, name='home'),

    path('login/', auth.LoginView.as_view(
        template_name='exchange/login.html'
    ), name='login'),

    path('logout/', auth.LogoutView.as_view(), name='logout'),
    path('register/', v.register, name='register'),
    path('dashboard/', v.dashboard, name='dashboard'),
    path('profile/', v.profile, name='profile'),
    path('mentors/', v.mentors, name='mentors'),
    path('book/<int:uid>/', v.book, name='book'),

    path('sessions/', v.sessions, name='sessions'),

    path(
        'session/<int:sid>/meeting-link/',
        v.set_meeting_link,
        name='set_meeting_link'
    ),

    path(
        'session/<int:sid>/join/',
        v.join_session,
        name='join_session'
    ),

    path(
        'session/<int:sid>/<str:action>/',
        v.action,
        name='action'
    ),

    path('feedback/<int:sid>/', v.feedback, name='feedback'),
    path('wallet/', v.wallet, name='wallet'),
    path('notifications/', v.notifications, name='notifications'),
    path('notifications/poll/', v.poll, name='poll'),
    path('analytics/', v.analytics, name='analytics'),
    path('manage/', v.manage, name='manage'),
    path('notifications/read/', v.mark_read, name='mark_read'),

    path(
        'reschedule/<int:sid>/',
        v.reschedule,
        name='reschedule'
    ),
]