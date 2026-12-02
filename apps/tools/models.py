from django.db import models
from django.urls import reverse


class Tool(models.Model):
    class Status(models.TextChoices):
        LIVE = 'live', 'Live'
        COMING_SOON = 'coming_soon', 'Coming soon'

    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.COMING_SOON)
    order = models.PositiveSmallIntegerField(default=0, help_text='Position on the /tools/ page (lowest first).')

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

    @property
    def is_live(self):
        return self.status == self.Status.LIVE

    def get_absolute_url(self):
        """/tools/<slug>/ (only live tools have a page behind this URL)."""
        return f'{reverse("tools:index")}{self.slug}/'
