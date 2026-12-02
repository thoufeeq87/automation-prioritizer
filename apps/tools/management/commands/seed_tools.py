from django.core.management.base import BaseCommand
from django.db import transaction

from apps.tools.catalog import TOOLS
from apps.tools.models import Tool


class Command(BaseCommand):
    help = (
        'Load the tool catalogue. Safe to run on every deploy: tools are matched by slug, so it never '
        'creates duplicates, and existing tools are left alone (so edits made in the admin survive). '
        'Use --update to overwrite name, description, status and order from the catalogue.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--update', action='store_true',
                            help='Overwrite existing tools with the catalogue values.')

    @transaction.atomic
    def handle(self, *args, **options):
        created = updated = unchanged = 0
        for order, (slug, name, status, description) in enumerate(TOOLS, start=1):
            values = {'name': name, 'status': status, 'description': description, 'order': order}
            tool, was_created = Tool.objects.get_or_create(slug=slug, defaults=values)
            if was_created:
                created += 1
            elif options['update'] and any(getattr(tool, k) != v for k, v in values.items()):
                for k, v in values.items():
                    setattr(tool, k, v)
                tool.save()
                updated += 1
            else:
                unchanged += 1
        self.stdout.write(self.style.SUCCESS(
            f'Tools: {created} created, {updated} updated, {unchanged} unchanged '
            f'({Tool.objects.count()} total).'))
