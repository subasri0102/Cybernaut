from django.shortcuts import render, redirect
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User, Group
from django.db import transaction
from .models import Volunteer, Event, Shift, Announcement, Signup, Attendance, Zone
def home(request):
    return render(request, 'home.html')
def register(request):
    if request.method == 'POST':
        full_name = request.POST.get('full_name')
        email = request.POST.get('email')
        phone = request.POST.get('phone')
        username = request.POST.get('username')
        password = request.POST.get('password')
        confirm_password = request.POST.get('confirm_password')

        if password != confirm_password:
            return render(request, 'register.html', {
                'error': 'Passwords do not match!'
            })

        if User.objects.filter(username=username).exists():
            return render(request, 'register.html', {
                'error': 'Username already exists!'
            })

        if User.objects.filter(email=email).exists():
            return render(request, 'register.html', {
                'error': 'Email already exists!'
            })

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password
        )
        volunteer_group, created = Group.objects.get_or_create(name='Volunteer')
        user.groups.add(volunteer_group)

        Volunteer.objects.create(
            full_name=full_name,
            email=email,
            phone=phone
        )

        return render(request, 'register.html', {
            'success': 'Registration successful!'
        })

    return render(request, 'register.html')
def user_login(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return redirect('dashboard')

        return render(request, 'login.html', {
            'error': 'Invalid username or password!'
        })

    return render(request, 'login.html')
@login_required
def create_event(request):
    if not request.user.groups.filter(name='Organizer').exists() and not request.user.is_superuser:
        return redirect('dashboard')

    if request.method == 'POST':
        Event.objects.create(
            event_name=request.POST.get('event_name'),
            description=request.POST.get('description'),
            event_date=request.POST.get('event_date'),
            location=request.POST.get('location')
        )
        return redirect('dashboard')

    return render(request, 'create_event.html')
@login_required
def create_shift(request):
    if not request.user.groups.filter(name='Organizer').exists() and not request.user.is_superuser:
        return redirect('dashboard')

    events = Event.objects.all()

    if request.method == 'POST':
        event_id = request.POST.get('event')
        shift_name = request.POST.get('shift_name')
        start_time = request.POST.get('start_time')
        end_time = request.POST.get('end_time')
        capacity = request.POST.get('capacity')

        try:
            event = Event.objects.get(id=event_id)

            Shift.objects.create(
                event=event,
                shift_name=shift_name,
                start_time=start_time,
                end_time=end_time,
                capacity=capacity
            )

            return redirect('dashboard')

        except Event.DoesNotExist:
            error = "Please select a valid event."

            return render(request, 'create_shift.html', {
                'events': events,
                'error': error
            })

    return render(request, 'create_shift.html', {
        'events': events
    })

@login_required
def dashboard(request):
    events = Event.objects.all().order_by('event_date')
    zones = Zone.objects.all().select_related('event')
    announcements = Announcement.objects.all().order_by('-created_at')
    my_shifts = Signup.objects.filter(
        volunteer__email=request.user.email
    ).select_related('shift', 'shift__event')
    my_attendance= Attendance.objects.filter(
    signup__volunteer__email=request.user.email
    ).select_related('signup', 'signup__shift')

    return render(request, 'dashboard.html', {
        'events': events,
        'zones': zones,
        'announcements': announcements,
        'my_shifts': my_shifts,
        'my_attendance': my_attendance,
    })
@login_required
def book_shift(request):
    volunteer = Volunteer.objects.filter(
        email=request.user.email
    ).first()

    if not volunteer:
        return render(request, 'shifts.html', {
            'error': 'Volunteer profile not found!'
        })

    if request.method == 'POST':
        shift_id = request.POST.get('shift_id')

        try:
            with transaction.atomic():
                shift = Shift.objects.get(id=shift_id)

                existing_signup = Signup.objects.filter(
                    volunteer=volunteer,
                    shift=shift
                ).exists()

                if existing_signup:
                    error = 'You have already booked this shift!'

                elif Signup.objects.filter(
                    shift=shift,
                    status__iexact='confirmed'
                ).count() >= shift.capacity:
                    error = 'Sorry! This shift is full.'

                elif Signup.objects.filter(
                    volunteer=volunteer,
                    status__iexact='confirmed',
                    shift__start_time__lt=shift.end_time,
                    shift__end_time__gt=shift.start_time
                ).exists():
                    error = 'This shift overlaps with your existing booking!'

                else:
                    Signup.objects.create(
                        volunteer=volunteer,
                        shift=shift,
                        status='confirmed'
                    )
                    return redirect('dashboard')

        except Shift.DoesNotExist:
            error = 'Selected shift does not exist!'

        shifts = Shift.objects.all().select_related('event')
        return render(request, 'shifts.html', {
            'shifts': shifts,
            'error': error
        })

    shifts = Shift.objects.all().select_related('event')

    return render(request, 'shifts.html', {
        'shifts': shifts
    })
@login_required
def manage_attendance(request):
    if not request.user.groups.filter(name='Organizer').exists() and not request.user.is_superuser:
        return redirect('dashboard')

    signups = Signup.objects.filter(
        status='confirmed'
    ).select_related('volunteer', 'shift', 'shift__event')

    if request.method == 'POST':
        signup_id = request.POST.get('signup_id')
        status = request.POST.get('status')

        signup = Signup.objects.get(id=signup_id)

        attendance, created = Attendance.objects.get_or_create(
            signup=signup
        )

        if status == 'present':
            attendance.is_present = True
        else:
            attendance.is_present = False

        attendance.save()

        return redirect('manage_attendance')

    return render(request, 'manage_attendance.html', {
        'signups': signups
    })
@login_required
def create_zone(request):
    if not request.user.groups.filter(name='Organizer').exists() and not request.user.is_superuser:
        return redirect('dashboard')

    events = Event.objects.all()

    if request.method == 'POST':
        event_id = request.POST.get('event')
        zone_name = request.POST.get('zone_name')
        description = request.POST.get('description')

        try:
            event = Event.objects.get(id=event_id)

            Zone.objects.create(
                event=event,
                zone_name=zone_name,
                description=description
            )

            return redirect('dashboard')

        except Event.DoesNotExist:
            return render(request, 'create_zone.html', {
                'events': events,
                'error': 'Please select a valid event.'
            })

    return render(request, 'create_zone.html', {
        'events': events
    })
@login_required
def create_announcement(request):
    if not request.user.groups.filter(name='Organizer').exists() and not request.user.is_superuser:
        return redirect('dashboard')

    events = Event.objects.all()

    if request.method == 'POST':
        event_id = request.POST.get('event')
        title = request.POST.get('title')
        message = request.POST.get('message')

        try:
            event = Event.objects.get(id=event_id)

            Announcement.objects.create(
                event=event,
                title=title,
                message=message
            )

            return redirect('dashboard')

        except Event.DoesNotExist:
            return render(request, 'create_announcement.html', {
                'events': events,
                'error': 'Please select a valid event.'
            })

    return render(request, 'create_announcement.html', {
        'events': events
    })
def user_logout(request):
    logout(request)
    return redirect('login')

