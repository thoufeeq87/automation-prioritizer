"""Per-IP rate limiting for AI calls, shared by every gunicorn worker.

Counters live in Django's database cache table (CACHES['default'], created with
`manage.py createcachetable`). `cache.add()` is an INSERT guarded by the table's unique key,
so exactly one caller wins each key even across processes. A limit of N is therefore enforced
by letting a caller claim one of the slots `<prefix>:1 .. <prefix>:N`; when every slot is
taken the request is refused. (A read-increment-write counter would race between workers.)
"""
import ipaddress
import logging
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone as dt_timezone

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.utils import timezone

logger = logging.getLogger(__name__)

MINUTE_TTL = 120          # a one-minute window plus slack
DAY_TTL = 60 * 60 * 26    # a UTC day plus slack
PURGE_ODDS = 200          # on average, purge expired rows once per this many checks


@dataclass(frozen=True)
class Decision:
    allowed: bool
    message: str = ''
    retry_after: int = 0


def _valid_ip(value):
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def get_client_ip(request):
    """Client IP, honouring X-Forwarded-For only for the configured number of trusted proxies.

    With N trusted proxies the Nth entry from the right is the address the outermost trusted
    proxy saw, which a client cannot forge. If the header is too short (the request bypassed
    the proxy) fall back to the socket address.
    """
    remote = request.META.get('REMOTE_ADDR', '')
    count = settings.TRUSTED_PROXY_COUNT
    if count > 0:
        parts = [p.strip() for p in request.META.get('HTTP_X_FORWARDED_FOR', '').split(',') if p.strip()]
        if len(parts) >= count and _valid_ip(parts[-count]):
            return parts[-count]
    return remote or 'unknown'


def _claim(prefix, limit, ttl):
    """Atomically claim one of `limit` slots. False when all are taken."""
    return any(cache.add(f'{prefix}:{slot}', 1, ttl) for slot in range(1, limit + 1))


def _seconds_to_next_utc_day(now):
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((tomorrow - now).total_seconds()))


def purge_expired():
    """Delete expired counter rows (the cache only removes them when culling)."""
    table = connection.ops.quote_name(settings.CACHES['default']['LOCATION'])
    now = connection.ops.adapt_datetimefield_value(timezone.now())
    with connection.cursor() as cursor:
        cursor.execute(f'DELETE FROM {table} WHERE expires < %s', [now])


def check_ai_rate_limit(request):
    """Consume one AI call for this client IP, or explain why it is refused."""
    per_minute, per_day = settings.AI_RATE_LIMIT_PER_MINUTE, settings.AI_RATE_LIMIT_PER_DAY
    ip = get_client_ip(request)
    now = datetime.now(dt_timezone.utc)

    if per_minute > 0:
        window = int(now.timestamp() // 60)
        if not _claim(f'rl:ai:min:{ip}:{window}', per_minute, MINUTE_TTL):
            wait = 60 - int(now.timestamp() % 60)
            return Decision(False, f'You are sending requests too quickly. '
                                   f'Please wait about {wait} seconds and try again.', wait)
    if per_day > 0:
        if not _claim(f'rl:ai:day:{ip}:{now.date().isoformat()}', per_day, DAY_TTL):
            return Decision(False, f'Daily limit reached ({per_day} analyses per day). '
                                   f'Please try again tomorrow.', _seconds_to_next_utc_day(now))

    if random.randrange(PURGE_ODDS) == 0:
        try:
            purge_expired()
        except Exception:  # housekeeping must never break a request
            logger.exception('Could not purge expired rate-limit rows')
    return Decision(True)
