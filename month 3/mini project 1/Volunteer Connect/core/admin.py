from django.contrib import admin
from .models import Event, Shift, Zone, Volunteer, Signup, Attendance, Announcement
admin.site.register(Event)
admin.site.register(Shift)
admin.site.register(Zone)
admin.site.register(Volunteer)
admin.site.register(Signup)
admin.site.register(Attendance)
admin.site.register(Announcement)
# Register your models here.
