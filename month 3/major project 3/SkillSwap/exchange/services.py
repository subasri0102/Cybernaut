from datetime import timedelta
from django.db import transaction
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone
from .models import *

ACTIVE=['Accepted','In progress','Disputed']
def log(user,action): AuditLog.objects.create(actor=user,action=action[:250])
def notify(user,message): Notification.objects.create(user=user,message=message[:250])
def issue(user):
    w,_=Wallet.objects.get_or_create(user=user)
    if not w.issued:
        w.available=3; w.issued=True; w.save()
        Transaction.objects.create(wallet=w,kind='Starter',amount=3)

def conflict(user,start,end,exclude=None):
    qs=Session.objects.filter(Q(learner=user)|Q(mentor=user),status__in=ACTIVE,start__lt=end)
    if exclude: qs=qs.exclude(pk=exclude)
    return any(s.end>start for s in qs)

@transaction.atomic
def operate(sid,actor,action,reason=''):
    s=Session.objects.select_for_update().get(pk=sid)
    if actor.pk not in (s.learner_id,s.mentor_id) and not actor.is_staff: raise ValueError('Not authorized.')
    if action=='accept':
        if actor.pk!=s.mentor_id or s.status!='Requested': raise ValueError('Cannot accept.')
        # Serialize bookings for both participants, in a stable order.
        list(get_user_model().objects.select_for_update().filter(pk__in=[s.learner_id,s.mentor_id]).order_by('pk'))
        if s.start<=timezone.now(): raise ValueError('Session time has passed.')
        if not Availability.objects.filter(user=s.mentor,start__lte=s.start,end__gte=s.end).exists(): raise ValueError('Mentor is not available.')
        if conflict(s.learner,s.start,s.end,s.pk) or conflict(s.mentor,s.start,s.end,s.pk): raise ValueError('Schedule conflict.')
        w=Wallet.objects.select_for_update().get(user=s.learner)
        if w.available<s.hours: raise ValueError('Insufficient credits.')
        w.available-=s.hours; w.reserved+=s.hours; w.save()
        Transaction.objects.create(wallet=w,session=s,kind='Reserve',amount=-s.hours)
        s.status='Accepted'
    elif action=='reject':
        if actor.pk!=s.mentor_id or s.status!='Requested': raise ValueError('Cannot reject.')
        s.status='Rejected'
    elif action=='cancel':
        if s.status not in ['Requested','Accepted']: raise ValueError('Cannot cancel.')
        if s.status=='Accepted': settle(s,False)
        s.status='Cancelled'
    elif action=='start':
        if actor.pk!=s.mentor_id or s.status!='Accepted' or timezone.now()<s.start: raise ValueError('Session cannot start yet.')
        s.status='In progress'
    elif action=='confirm':
        if actor.pk not in (s.learner_id,s.mentor_id) or s.status not in ['Accepted','In progress'] or timezone.now()<s.end: raise ValueError('Confirm after the session ends.')
        if actor.pk==s.learner_id: s.learner_confirmed=True
        else: s.mentor_confirmed=True
        if s.learner_confirmed and s.mentor_confirmed:
            settle(s,True); s.status='Completed'
    elif action=='dispute':
        if actor.pk not in (s.learner_id,s.mentor_id) or s.status not in ['Accepted','In progress'] or not reason.strip(): raise ValueError('Cannot raise dispute.')
        Dispute.objects.create(session=s,raised_by=actor,reason=reason[:500]); s.status='Disputed'
    elif action in ['resolve_transfer','resolve_release']:
        if not actor.is_staff or s.status!='Disputed': raise ValueError('Not authorized.')
        settle(s,action=='resolve_transfer'); s.status='Completed' if action=='resolve_transfer' else 'Cancelled'
        Dispute.objects.filter(session=s).update(resolved=True,resolution=action)
    else: raise ValueError('Unknown action.')
    s.save()
    for u in [s.learner,s.mentor]: notify(u,f'{s.skill.name}: {s.status}')
    log(actor,f'Session {s.pk}: {action}')

def settle(s,transfer):
    wallets=list(Wallet.objects.select_for_update().filter(user_id__in=[s.learner_id,s.mentor_id]).order_by('user_id'))
    by_id={w.user_id:w for w in wallets}; learner=by_id[s.learner_id]; mentor=by_id[s.mentor_id]
    if learner.reserved<s.hours: raise ValueError('Invalid reserved balance.')
    learner.reserved-=s.hours
    if transfer:
        mentor.available+=s.hours; mentor.save()
        Transaction.objects.create(wallet=mentor,session=s,kind='Earn',amount=s.hours)
        Transaction.objects.create(wallet=learner,session=s,kind='Spend',amount=-s.hours)
    else:
        learner.available+=s.hours
        Transaction.objects.create(wallet=learner,session=s,kind='Release',amount=s.hours)
    learner.save()
