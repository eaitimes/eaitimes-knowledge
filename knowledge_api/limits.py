"""Atomic Redis admission budgets for the public knowledge service."""

from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

from redis.asyncio import Redis
from redis.exceptions import RedisError


class LimitExceeded(Exception):
    def __init__(self, retry_after: int, reason: str):
        self.retry_after = retry_after
        self.reason = reason
        super().__init__(reason)


class LimitsUnavailable(Exception):
    """Admission cannot safely proceed because Redis is unavailable."""


# All keys share a Redis Cluster hash tag. Time, checks and debits are one operation.
_ADMIT = """
local now = tonumber(redis.call('TIME')[1])
local day = math.floor(now / 86400)
local minute = math.floor(now / 60)
local day_reset = (day + 1) * 86400
local minute_reset = (minute + 1) * 60
local account_day = KEYS[1] .. ':day:' .. day
local account_minute = KEYS[1] .. ':minute:' .. minute
local global_day = KEYS[2] .. ':day:' .. day
redis.call('ZREMRANGEBYSCORE', KEYS[3], '-inf', now)
redis.call('ZREMRANGEBYSCORE', KEYS[4], '-inf', now)
if tonumber(redis.call('GET', account_minute) or '0') >= tonumber(ARGV[2]) then
    return {'minute_limit', minute_reset - now}
end
if ARGV[5] == '1' then
    if tonumber(redis.call('GET', account_day) or '0') >= tonumber(ARGV[1]) then
        return {'daily_limit', day_reset - now}
    end
    if tonumber(redis.call('GET', global_day) or '0') >= tonumber(ARGV[4]) then
        return {'global_daily_limit', day_reset - now}
    end
end
if redis.call('ZCARD', KEYS[3]) >= tonumber(ARGV[3]) then
    local oldest = redis.call('ZRANGE', KEYS[3], 0, 0, 'WITHSCORES')
    return {'concurrency_limit', math.max(1, tonumber(oldest[2]) - now)}
end
if redis.call('ZCARD', KEYS[4]) >= tonumber(ARGV[6]) then
    local oldest = redis.call('ZRANGE', KEYS[4], 0, 0, 'WITHSCORES')
    return {'global_concurrency_limit', math.max(1, tonumber(oldest[2]) - now)}
end
redis.call('INCR', account_minute)
redis.call('EXPIREAT', account_minute, minute_reset)
if ARGV[5] == '1' then
    redis.call('INCR', account_day)
    redis.call('EXPIREAT', account_day, day_reset)
    redis.call('INCR', global_day)
    redis.call('EXPIREAT', global_day, day_reset)
end
redis.call('ZADD', KEYS[3], now + tonumber(ARGV[7]), ARGV[8])
redis.call('EXPIRE', KEYS[3], ARGV[7])
redis.call('ZADD', KEYS[4], now + tonumber(ARGV[7]), ARGV[8])
redis.call('EXPIRE', KEYS[4], ARGV[7])
return {'ok', 0}
"""
_RELEASE = """
if redis.call('ZREM', KEYS[1], ARGV[1]) == 1 then
    redis.call('ZREM', KEYS[2], ARGV[1])
end
return 1
"""
_USAGE = """
local now = tonumber(redis.call('TIME')[1])
local day = math.floor(now / 86400)
return {tonumber(redis.call('GET', KEYS[1] .. ':day:' .. day) or '0'),
        (day + 1) * 86400}
"""


class KnowledgeLimits:
    def __init__(
        self,
        redis: Redis,
        *,
        global_daily_limit: int = 10000,
        global_concurrency_limit: int = 20,
        lease_seconds: int = 60,
    ):
        if global_daily_limit < 1 or global_concurrency_limit < 1:
            raise ValueError('global limits must be positive')
        if not 30 <= lease_seconds <= 300:
            raise ValueError('lease_seconds must be between 30 and 300')
        self.redis = redis
        self.global_daily_limit = global_daily_limit
        self.global_concurrency_limit = global_concurrency_limit
        self.lease_seconds = lease_seconds

    @staticmethod
    def _account(consumer_id: str) -> str:
        return 'knowledge:{limits}:account:' + sha256(consumer_id.encode()).hexdigest()

    async def acquire(
        self,
        consumer_id: str,
        daily_limit: int,
        minute_limit: int,
        concurrency_limit: int,
        charge: bool = True,
    ) -> str:
        if min(daily_limit, minute_limit, concurrency_limit) < 1:
            raise ValueError('account limits must be positive')
        account = self._account(consumer_id)
        token = uuid4().hex
        try:
            result = await self.redis.eval(
                _ADMIT, 4, account, 'knowledge:{limits}:global',
                account + ':leases', 'knowledge:{limits}:global:leases',
                daily_limit, minute_limit, concurrency_limit, self.global_daily_limit,
                int(charge), self.global_concurrency_limit, self.lease_seconds, token,
            )
        except (RedisError, OSError) as exc:
            raise LimitsUnavailable('knowledge admission unavailable') from exc
        reason = result[0].decode() if isinstance(result[0], bytes) else result[0]
        if reason != 'ok':
            raise LimitExceeded(int(result[1]), reason)
        return token

    async def release(self, consumer_id: str, lease: str) -> None:
        try:
            await self.redis.eval(
                _RELEASE, 2, self._account(consumer_id) + ':leases',
                'knowledge:{limits}:global:leases', lease,
            )
        except (RedisError, OSError) as exc:
            raise LimitsUnavailable('knowledge lease release unavailable') from exc

    async def usage(self, consumer_id: str) -> dict:
        try:
            used, reset = await self.redis.eval(_USAGE, 1, self._account(consumer_id))
        except (RedisError, OSError) as exc:
            raise LimitsUnavailable('knowledge usage unavailable') from exc
        return {
            'used_today': int(used),
            'reset_at': datetime.fromtimestamp(int(reset), UTC).isoformat(),
        }
