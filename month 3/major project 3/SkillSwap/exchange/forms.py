from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import *
class Register(UserCreationForm):
    email=forms.EmailField(required=True)
    class Meta(UserCreationForm.Meta): model=User; fields=('username','email')
    def clean_email(self):
        email=self.cleaned_data['email'].lower()
        if User.objects.filter(email__iexact=email).exists(): raise forms.ValidationError('Email already registered.')
        return email
class ProfileForm(forms.ModelForm):
    class Meta: model=Profile; fields=['bio']
class SkillForm(forms.Form):
    skill=forms.ModelChoiceField(queryset=Skill.objects.all())
    level=forms.ChoiceField(choices=[(1,'Beginner'),(2,'Intermediate'),(3,'Advanced')])
    teaching=forms.ChoiceField(choices=[('yes','Teach this skill'),('no','Learn this skill')])
class SlotForm(forms.ModelForm):
    class Meta:
        model=Availability; fields=['start','end']
        widgets={x:forms.DateTimeInput(attrs={'type':'datetime-local'},format='%Y-%m-%dT%H:%M') for x in ['start','end']}
    def clean(self):
        d=super().clean()
        if d.get('start') and d.get('end') and (d['end']<=d['start'] or d['start']<=timezone.now()): raise forms.ValidationError('Choose a future time range.')
        return d
from django.utils import timezone
class BookingForm(forms.Form):
    skill=forms.ModelChoiceField(queryset=Skill.objects.all())
    start=forms.DateTimeField(widget=forms.DateTimeInput(attrs={'type':'datetime-local'},format='%Y-%m-%dT%H:%M'))
    hours=forms.ChoiceField(choices=[(1,'1 hour'),(2,'2 hours'),(3,'3 hours')])
    def clean_start(self):
        d=self.cleaned_data['start']
        if d<=timezone.now(): raise forms.ValidationError('Choose a future time.')
        return d
class FeedbackForm(forms.ModelForm):
    class Meta: model=Feedback; fields=['rating','comment']
