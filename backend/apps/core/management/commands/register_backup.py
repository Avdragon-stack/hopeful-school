from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.core.models import BackupRecord

class Command(BaseCommand):
    help = "Register the result of an external database backup job."
    def add_arguments(self, parser):
        parser.add_argument("--type", choices=["automatic", "manual"], default="automatic")
        parser.add_argument("--status", choices=["successful", "failed"], required=True)
        parser.add_argument("--location", default="")
        parser.add_argument("--size", type=int)
        parser.add_argument("--checksum", default="")
        parser.add_argument("--failure-reason", default="")
    def handle(self, *args, **options):
        record = BackupRecord.objects.create(
            backup_type=options["type"], status=options["status"], storage_location=options["location"],
            size_bytes=options.get("size"), checksum_sha256=options["checksum"],
            failure_reason=options["failure_reason"], completed_at=timezone.now(),
        )
        self.stdout.write(self.style.SUCCESS(f"Registered backup {record.id}: {record.status}"))
