from django.db import models
class Event(models.Model):
    event_name = models.CharField(max_length=200)
    description = models.TextField()
    event_date = models.DateField()
    location = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.event_name
class Shift(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    shift_name = models.CharField(max_length=150)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    capacity = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.shift_name
class Zone(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    zone_name = models.CharField(max_length=150)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.zone_name
class Volunteer(models.Model):
    full_name = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=15)
    joined_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.full_name
class Signup(models.Model):
    volunteer = models.ForeignKey(Volunteer, on_delete=models.CASCADE)
    shift = models.ForeignKey(Shift, on_delete=models.CASCADE)
    signed_up_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, default="confirmed")

    def __str__(self):
        return f"{self.volunteer} - {self.shift}"
class Attendance(models.Model):
    signup = models.OneToOneField(Signup, on_delete=models.CASCADE)
    is_present = models.BooleanField(default=False)
    check_in_time = models.DateTimeField(null=True, blank=True)
    check_out_time = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Attendance - {self.signup}"
class Announcement(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title

# Create your models here.
