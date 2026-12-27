from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    verified = models.BooleanField(default=False)
    bio = models.CharField(max_length=300, blank=True)

    def __str__(self):
        return self.user.username


class Skill(models.Model):
    name = models.CharField(max_length=80, unique=True)
    category = models.CharField(max_length=80, default='General')

    def __str__(self):
        return self.name


class UserSkill(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE)
    level = models.IntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(3)]
    )
    teaching = models.BooleanField(default=True)

    class Meta:
        unique_together = ('user', 'skill', 'teaching')

    def __str__(self):
        return f'{self.user}: {self.skill}'


class Availability(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    start = models.DateTimeField()
    end = models.DateTimeField()


class Wallet(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    available = models.PositiveIntegerField(default=0)
    reserved = models.PositiveIntegerField(default=0)
    issued = models.BooleanField(default=False)


class Session(models.Model):
    learner = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='learning_sessions'
    )
    mentor = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='teaching_sessions'
    )
    skill = models.ForeignKey(Skill, on_delete=models.PROTECT)
    start = models.DateTimeField()
    hours = models.PositiveIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(3)]
    )
    status = models.CharField(max_length=20, default='Requested')
    learner_confirmed = models.BooleanField(default=False)
    mentor_confirmed = models.BooleanField(default=False)
    meeting_url = models.URLField(
        max_length=500,
        blank=True,
        default=''
    )
    created = models.DateTimeField(auto_now_add=True)

    @property
    def end(self):
        from datetime import timedelta
        return self.start + timedelta(hours=self.hours)

    def __str__(self):
        return f'{self.skill} / {self.learner} & {self.mentor}'


class Transaction(models.Model):
    wallet = models.ForeignKey(Wallet, on_delete=models.CASCADE)
    session = models.ForeignKey(
        Session,
        null=True,
        blank=True,
        on_delete=models.CASCADE
    )
    kind = models.CharField(max_length=20)
    amount = models.IntegerField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('wallet', 'session', 'kind')


class Feedback(models.Model):
    session = models.OneToOneField(Session, on_delete=models.CASCADE)
    rating = models.IntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.CharField(max_length=500, blank=True)


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    message = models.CharField(max_length=250)
    read = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)


class Dispute(models.Model):
    session = models.OneToOneField(Session, on_delete=models.CASCADE)
    raised_by = models.ForeignKey(User, on_delete=models.CASCADE)
    reason = models.CharField(max_length=500)
    resolved = models.BooleanField(default=False)
    resolution = models.CharField(max_length=30, blank=True)


class AuditLog(models.Model):
    actor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True
    )
    action = models.CharField(max_length=250)
    created = models.DateTimeField(auto_now_add=True)