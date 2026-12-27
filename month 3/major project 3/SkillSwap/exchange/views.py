from datetime import timedelta
from urllib.parse import urlparse
import re

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.http import JsonResponse, HttpResponseForbidden
from django.views.decorators.http import require_POST
from django.db import transaction
from django.db.models import Q, Avg, Count, Sum
from django.utils import timezone

from .models import *
from .forms import *
from .services import issue, operate, log, notify, ACTIVE


def home(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'exchange/home.html')


def register(request):
    form = Register(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            u = form.save()
            Profile.objects.create(user=u)
            Wallet.objects.create(user=u)

        messages.success(
            request, 'Account created. Sign in to continue.'
        )
        return redirect('login')

    return render(
        request,
        'exchange/form.html',
        {'form': form, 'title': 'Create your account'}
    )


def wallet_for(u):
    return Wallet.objects.get_or_create(user=u)[0]


def profile_for(u):
    return Profile.objects.get_or_create(user=u)[0]


def stats(q):
    return list(
        q.values('skill__name')
        .annotate(n=Count('id'))
        .order_by('-n')[:8]
    )


def dashboard_stats(u):
    mine = Session.objects.filter(Q(learner=u) | Q(mentor=u))

    return {
        'completed': mine.filter(status='Completed').count(),
        'upcoming': mine.filter(status__in=ACTIVE).count(),
        'pending': mine.filter(status='Requested').count(),
        'earned': Transaction.objects.filter(
            wallet__user=u,
            kind='Earn'
        ).aggregate(n=Sum('amount'))['n'] or 0
    }


@login_required
def dashboard(request):
    u = request.user
    w = wallet_for(u)
    p = profile_for(u)

    return render(
        request,
        'exchange/dashboard.html',
        {
            'wallet': w,
            'profile': p,
            'stats': dashboard_stats(u),
            'recent': Notification.objects.filter(
                user=u
            ).order_by('-created')[:4],
            'sessions': Session.objects.filter(
                Q(learner=u) | Q(mentor=u),
                status__in=ACTIVE
            ).order_by('start')[:5],
            'skills': UserSkill.objects.filter(user=u),
            'popular': stats(Session.objects.all())
        }
    )


@login_required
def profile(request):
    u = request.user
    p = profile_for(u)

    pf = ProfileForm(
        request.POST if request.method == 'POST'
        and request.POST.get('kind') == 'profile' else None,
        instance=p
    )

    sf = SkillForm(
        request.POST if request.method == 'POST'
        and request.POST.get('kind') == 'skill' else None
    )

    af = SlotForm(
        request.POST if request.method == 'POST'
        and request.POST.get('kind') == 'slot' else None
    )

    if request.method == 'POST':
        kind = request.POST.get('kind')

        if kind == 'profile' and pf.is_valid():
            pf.save()
            messages.success(request, 'Profile updated.')
            return redirect('profile')

        if kind == 'skill' and sf.is_valid():
            d = sf.cleaned_data

            UserSkill.objects.update_or_create(
                user=u,
                skill=d['skill'],
                teaching=d['teaching'] == 'yes',
                defaults={'level': int(d['level'])}
            )
            return redirect('profile')

        if kind == 'slot' and af.is_valid():
            a = af.save(commit=False)
            a.user = u
            a.save()
            return redirect('profile')

    return render(
        request,
        'exchange/profile.html',
        {
            'profile': p,
            'pf': pf,
            'sf': sf,
            'af': af,
            'skills': UserSkill.objects.filter(user=u),
            'slots': Availability.objects.filter(
                user=u
            ).order_by('start')
        }
    )


@login_required
def mentors(request):
    skill = request.GET.get('skill', '')
    level = request.GET.get('level', '')

    qs = UserSkill.objects.filter(
        teaching=True,
        user__profile__verified=True,
        user__is_active=True
    ).exclude(
        user=request.user
    ).select_related('user', 'skill')

    if skill:
        qs = qs.filter(skill__name__icontains=skill)

    if level in ['1', '2', '3']:
        qs = qs.filter(level=int(level))

    results = []

    for us in qs:
        slots = Availability.objects.filter(
            user=us.user,
            start__gt=timezone.now()
        )

        if not slots.exists():
            continue

        rating = Feedback.objects.filter(
            session__mentor=us.user
        ).aggregate(n=Avg('rating'))['n'] or 3

        relevance = 100 if skill else 80

        score = round(
            .4 * relevance
            + .25 * 100
            + .2 * (
                100 if not level or str(us.level) == level else 60
            )
            + .15 * (rating * 20),
            1
        )

        results.append({
            'us': us,
            'rating': round(rating, 1),
            'score': score,
            'slot': slots.first()
        })

    results.sort(key=lambda x: -x['score'])

    return render(
        request,
        'exchange/mentors.html',
        {'results': results, 'skill': skill, 'level': level}
    )


@login_required
def book(request, uid):
    mentor = get_object_or_404(
        User,
        pk=uid,
        is_active=True,
        profile__verified=True
    )

    if mentor == request.user or not Profile.objects.filter(
        user=request.user,
        verified=True
    ).exists():
        return HttpResponseForbidden()

    form = BookingForm(request.POST or None)

    form.fields['skill'].queryset = Skill.objects.filter(
        userskill__user=mentor,
        userskill__teaching=True
    )

    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        end = d['start'] + timedelta(hours=int(d['hours']))

        if not Availability.objects.filter(
            user=mentor,
            start__lte=d['start'],
            end__gte=end
        ).exists():
            form.add_error(
                'start',
                'Choose a time within the mentor availability.'
            )
        else:
            s = Session.objects.create(
                learner=request.user,
                mentor=mentor,
                skill=d['skill'],
                start=d['start'],
                hours=int(d['hours'])
            )

            notify(mentor, 'New session request')
            log(request.user, f'Requested session {s.pk}')
            messages.success(request, 'Request sent.')
            return redirect('sessions')

    return render(
        request,
        'exchange/form.html',
        {
            'form': form,
            'title': f'Book with {mentor.username}',
            'slots': Availability.objects.filter(
                user=mentor,
                start__gt=timezone.now()
            ).order_by('start')
        }
    )


@login_required
def sessions(request):
    qs = (
        Session.objects.all()
        if request.user.is_staff
        else Session.objects.filter(
            Q(learner=request.user) | Q(mentor=request.user)
        )
    )

    return render(
        request,
        'exchange/sessions.html',
        {
            'sessions': qs.select_related(
                'learner', 'mentor', 'skill'
            ).order_by('-start')
        }
    )


@login_required
@require_POST
def action(request, sid, action):
    get_object_or_404(Session, pk=sid)

    try:
        operate(
            sid,
            request.user,
            action,
            request.POST.get('reason', '')
        )
    except ValueError as e:
        messages.error(request, str(e))
    else:
        messages.success(request, 'Session updated.')

    return redirect('sessions')


# ==========================================
# NEW FEATURE: MENTOR SET MEETING LINK
# ==========================================

@login_required
def set_meeting_link(request, sid):
    s = get_object_or_404(
        Session,
        pk=sid,
        mentor=request.user,
        status__in=['Accepted', 'In progress']
    )

    if request.method == 'POST':
        link = request.POST.get('meeting_url', '').strip()

        try:
            url = urlparse(link)

            valid = (
                url.scheme == 'https'
                and url.netloc.lower() == 'meet.google.com'
                and re.fullmatch(
                    r'/[a-z]{3}-[a-z]{4}-[a-z]{3}',
                    url.path
                )
                and len(link) <= 500
            )

        except ValueError:
            valid = False

        if not valid:
            messages.error(
                request,
                'Please enter a valid Google Meet link.'
            )

            return render(
                request,
                'exchange/meeting_link.html',
                {'session': s}
            )

        s.meeting_url = link
        s.save(update_fields=['meeting_url'])

        notify(
            s.learner,
            'Your mentor has added a meeting link.'
        )

        log(
            request.user,
            f'Updated meeting link for session {s.pk}'
        )

        messages.success(
            request,
            'Meeting link saved successfully.'
        )

        return redirect('sessions')

    return render(
        request,
        'exchange/meeting_link.html',
        {'session': s}
    )


# ==========================================
# NEW FEATURE: MENTOR AND LEARNER JOIN
# ==========================================

@login_required
def join_session(request, sid):
    s = get_object_or_404(Session, pk=sid)

    if request.user not in (s.mentor, s.learner):
        return HttpResponseForbidden('Access denied.')

    if s.status not in ['Accepted', 'In progress']:
        messages.error(
            request,
            'Session is not available.'
        )
        return redirect('sessions')

    if not s.meeting_url:
        messages.error(
            request,
            'Mentor has not added a meeting link.'
        )
        return redirect('sessions')

    return redirect(s.meeting_url)


# ==========================================
# FEEDBACK
# ==========================================

@login_required
def feedback(request, sid):
    s = get_object_or_404(
        Session,
        pk=sid,
        learner=request.user,
        status='Completed'
    )

    existing = Feedback.objects.filter(session=s).first()
    form = FeedbackForm(request.POST or None, instance=existing)

    if request.method == 'POST' and form.is_valid():
        f = form.save(commit=False)
        f.session = s
        f.save()
        return redirect('sessions')

    return render(
        request,
        'exchange/form.html',
        {'form': form, 'title': 'Session feedback'}
    )


# ==========================================
# WALLET
# ==========================================

@login_required
def wallet(request):
    w = wallet_for(request.user)

    return render(
        request,
        'exchange/wallet.html',
        {
            'wallet': w,
            'transactions': Transaction.objects.filter(
                wallet=w
            ).order_by('-created')
        }
    )


# ==========================================
# NOTIFICATIONS
# ==========================================

@login_required
def notifications(request):
    return render(
        request,
        'exchange/notifications.html',
        {
            'items': Notification.objects.filter(
                user=request.user
            ).order_by('-created')[:100]
        }
    )


@login_required
@require_POST
def mark_read(request):
    Notification.objects.filter(
        user=request.user,
        read=False
    ).update(read=True)

    return redirect('notifications')


@login_required
def poll(request):
    return JsonResponse({
        'unread': Notification.objects.filter(
            user=request.user,
            read=False
        ).count()
    })


# ==========================================
# ANALYTICS
# ==========================================

@login_required
def analytics(request):
    qs = (
        Session.objects.all()
        if request.user.is_staff
        else Session.objects.filter(
            Q(learner=request.user) | Q(mentor=request.user)
        )
    )

    statuses = list(
        qs.values('status')
        .annotate(n=Count('id'))
        .order_by('-n')
    )

    popular = stats(qs)

    data = {
        'statuses': statuses,
        'skills': [
            {'name': r['skill__name'], 'n': r['n']}
            for r in popular
        ]
    }

    return render(
        request,
        'exchange/analytics.html',
        {
            'data': data,
            'total': qs.count(),
            'completed': qs.filter(status='Completed').count(),
            'users': (
                User.objects.count()
                if request.user.is_staff else None
            ),
            'logs': (
                AuditLog.objects.order_by('-created')[:15]
                if request.user.is_staff else None
            )
        }
    )


# ==========================================
# ADMIN MANAGEMENT
# ==========================================

@login_required
def manage(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()

    if request.method == 'POST':
        if request.POST.get('kind') == 'verify':
            u = get_object_or_404(
                User,
                pk=request.POST.get('uid')
            )

            p = profile_for(u)

            with transaction.atomic():
                p = Profile.objects.select_for_update().get(
                    pk=p.pk
                )
                p.verified = True
                p.save()

                issue(u)
                log(request.user, f'Verified {u.username}')
                notify(
                    u,
                    'Your profile is verified. Starter credits issued.'
                )

        elif request.POST.get('kind') == 'skill':
            name = request.POST.get('name', '').strip()[:80]
            category = (
                request.POST.get('category', 'General')
                .strip()[:80] or 'General'
            )

            if name:
                Skill.objects.get_or_create(
                    name=name,
                    defaults={'category': category}
                )
                log(request.user, 'Skill added: ' + name)

        return redirect('manage')

    return render(
        request,
        'exchange/manage.html',
        {
            'users': User.objects.filter(
                profile__verified=False
            ),
            'skills': Skill.objects.all(),
            'disputes': Dispute.objects.filter(
                resolved=False
            ).select_related('session')
        }
    )


# ==========================================
# RESCHEDULE
# ==========================================

@login_required
def reschedule(request, sid):
    s = get_object_or_404(
        Session,
        pk=sid,
        learner=request.user,
        status__in=['Requested', 'Accepted']
    )

    form = BookingForm(
        request.POST or None,
        initial={'skill': s.skill, 'hours': s.hours}
    )

    form.fields['skill'].queryset = Skill.objects.filter(
        pk=s.skill_id
    )
    form.fields['skill'].disabled = True
    form.fields['hours'].disabled = True

    if request.method == 'POST' and form.is_valid():
        start = form.cleaned_data['start']
        end = start + timedelta(hours=s.hours)

        if not Availability.objects.filter(
            user=s.mentor,
            start__lte=start,
            end__gte=end
        ).exists():
            form.add_error(
                'start',
                'Choose a time within the mentor availability.'
            )
        else:
            try:
                with transaction.atomic():
                    locked = Session.objects.select_for_update().get(
                        pk=s.pk
                    )

                    if locked.status not in [
                        'Requested', 'Accepted'
                    ]:
                        raise ValueError(
                            'Session cannot be rescheduled.'
                        )

                    operate(locked.pk, request.user, 'cancel')

                    new = Session.objects.create(
                        learner=s.learner,
                        mentor=s.mentor,
                        skill=s.skill,
                        start=start,
                        hours=s.hours
                    )

                    notify(
                        s.mentor,
                        'Rescheduled session request'
                    )

                    log(
                        request.user,
                        f'Rescheduled session {s.pk} as {new.pk}'
                    )

            except ValueError as e:
                messages.error(request, str(e))

            else:
                messages.success(
                    request,
                    'New time requested; mentor must accept again.'
                )
                return redirect('sessions')

    return render(
        request,
        'exchange/form.html',
        {
            'form': form,
            'title': 'Reschedule session',
            'slots': Availability.objects.filter(
                user=s.mentor,
                start__gt=timezone.now()
            ).order_by('start')
        }
    )