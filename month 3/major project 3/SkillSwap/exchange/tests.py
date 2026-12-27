from django.test import TestCase
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta
from .models import *
from .services import issue,operate,conflict
class ExchangeTests(TestCase):
    def setUp(self):
        self.a=User.objects.create_user('learner',password='TestPass123!')
        self.b=User.objects.create_user('mentor',password='TestPass123!')
        for u in (self.a,self.b): Profile.objects.create(user=u,verified=True); issue(u)
        self.skill=Skill.objects.create(name='Python')
        self.start=timezone.now()+timedelta(days=1)
        Availability.objects.create(user=self.b,start=self.start,end=self.start+timedelta(hours=4))
        self.s=Session.objects.create(learner=self.a,mentor=self.b,skill=self.skill,start=self.start,hours=1)
    def test_login(self): self.assertTrue(self.client.login(username='learner',password='TestPass123!'))
    def test_dashboard_requires_login(self): self.assertEqual(self.client.get('/dashboard/').status_code,302)
    def test_dashboard(self): self.client.force_login(self.a); self.assertEqual(self.client.get('/dashboard/').status_code,200)
    def test_admin_restricted(self): self.client.force_login(self.a); self.assertEqual(self.client.get('/manage/').status_code,403)
    def test_starter_once(self): issue(self.a); self.assertEqual(Wallet.objects.get(user=self.a).available,3)
    def test_accept(self):
        operate(self.s.pk,self.b,'accept'); w=Wallet.objects.get(user=self.a); self.assertEqual((w.available,w.reserved),(2,1))
    def test_reject(self): operate(self.s.pk,self.b,'reject'); self.assertEqual(Wallet.objects.get(user=self.a).available,3)
    def test_cancel(self):
        operate(self.s.pk,self.b,'accept'); operate(self.s.pk,self.a,'cancel'); w=Wallet.objects.get(user=self.a); self.assertEqual((w.available,w.reserved),(3,0))
    def test_wrong_actor(self):
        with self.assertRaises(ValueError): operate(self.s.pk,self.a,'accept')
    def test_duplicate_accept(self):
        operate(self.s.pk,self.b,'accept')
        with self.assertRaises(ValueError): operate(self.s.pk,self.b,'accept')
    def test_insufficient(self):
        Wallet.objects.filter(user=self.a).update(available=0)
        with self.assertRaises(ValueError): operate(self.s.pk,self.b,'accept')
    def test_conflict(self):
        operate(self.s.pk,self.b,'accept'); self.assertTrue(conflict(self.a,self.start,self.start+timedelta(hours=1)))
    def test_completion(self):
        operate(self.s.pk,self.b,'accept')
        Session.objects.filter(pk=self.s.pk).update(start=timezone.now()-timedelta(hours=2))
        operate(self.s.pk,self.a,'confirm'); operate(self.s.pk,self.b,'confirm')
        self.assertEqual(Wallet.objects.get(user=self.b).available,4)
        with self.assertRaises(ValueError): operate(self.s.pk,self.b,'confirm')
    def test_dispute(self):
        operate(self.s.pk,self.b,'accept'); operate(self.s.pk,self.a,'dispute','Not completed')
        self.assertEqual(Wallet.objects.get(user=self.a).reserved,1)
    def test_early_completion(self):
        operate(self.s.pk,self.b,'accept')
        with self.assertRaises(ValueError): operate(self.s.pk,self.a,'confirm')
    def test_notifications(self):
        operate(self.s.pk,self.b,'accept'); self.client.force_login(self.a)
        self.assertGreater(self.client.get('/notifications/poll/').json()['unread'],0)
    def test_analytics(self): self.client.force_login(self.a); self.assertEqual(self.client.get('/analytics/').status_code,200)
