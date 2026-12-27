from django.contrib import admin
from .models import *
for model in [Profile,Skill,UserSkill,Availability,Wallet,Session,Transaction,Feedback,Notification,Dispute,AuditLog]:
    admin.site.register(model)
