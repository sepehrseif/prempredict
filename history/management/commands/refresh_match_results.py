import csv
import sqlite3
import time
from http.client import HTTPException

from django.core.management.base import BaseCommand, CommandError

from prempredict.match_feed import CHECK_INTERVAL, refresh_results


class Command(BaseCommand):
    help = "Check Football-Data for completed matches and refresh the recent-form database."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Repeat the check every six hours.")

    def handle(self, *args, watch=False, **options):
        while True:
            try:
                refresh_results()
            except (OSError, ValueError, csv.Error, sqlite3.Error, HTTPException) as error:
                if not watch:
                    raise CommandError(str(error)) from error
                self.stderr.write(f"Match refresh failed: {error}. Retrying in 15 minutes.")
                time.sleep(900)
            else:
                self.stdout.write("Premier League results checked.")
                if not watch:
                    return
                time.sleep(CHECK_INTERVAL.total_seconds())
