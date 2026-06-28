"""
rate_limiter.py
===============
Core token bucket rate limiting algorithm, backed by Redis.

Token bucket: each user has a "bucket" that holds up to `max_tokens`.
Tokens refill continuously over time at `refill_rate` tokens/second.
Each request consumes 1 token. If the bucket is empty, request is denied.

Why token bucket over fixed/sliding window:
- Fixed window: resets at i.e. every 60s — allows a burst of 2x the limit
  right at the window boundary (e.g. 100 requests at 0:59, another 100 at 1:00)
- Sliding window: smoother, but more expensive to compute (needs request log)
- Token bucket: allows controlled bursts (good UX), smooths long-term rate,
  O(1) memory per user, cheap to compute
"""

import time
import redis


class TokenBucketLimiter:
    def __init__(self, redis_client: redis.Redis, max_tokens: int = 10, refill_rate: float = 1.0):
        """
        max_tokens   — bucket capacity (max burst size)
        refill_rate  — tokens added per second (steady-state allowed rate)
        """
        self.r = redis_client
        self.max_tokens = max_tokens
        self.refill_rate = refill_rate

    def is_allowed(self, key: str) -> tuple[bool, dict]:
        """
        Returns (allowed: bool, info: dict)
        info contains remaining tokens and seconds until next token, for headers.
        """
        bucket_key = f"bucket:{key}"
        now = time.time()

        # Lua script for atomicity — read+update must happen as one operation,
        # otherwise two simultaneous requests could both read "1 token left"
        # and both get allowed, over-spending the bucket (race condition).
        lua_script = """
        local key = KEYS[1]
        local max_tokens = tonumber(ARGV[1])
        local refill_rate = tonumber(ARGV[2])
        local now = tonumber(ARGV[3])

        local bucket = redis.call('HMGET', key, 'tokens', 'last_refill')
        local tokens = tonumber(bucket[1])
        local last_refill = tonumber(bucket[2])

        if tokens == nil then
            tokens = max_tokens
            last_refill = now
        end

        -- Refill based on elapsed time
        local elapsed = now - last_refill
        tokens = math.min(max_tokens, tokens + elapsed * refill_rate)

        local allowed = 0
        if tokens >= 1 then
            tokens = tokens - 1
            allowed = 1
        end

        redis.call('HSET', key, 'tokens', tokens, 'last_refill', now)
        redis.call('EXPIRE', key, 3600)

        return {allowed, tostring(tokens)}
        """

        result = self.r.eval(
            lua_script, 1, bucket_key,
            self.max_tokens, self.refill_rate, now
        )

        allowed = bool(int(result[0]))
        remaining = float(result[1])

        seconds_to_next_token = 0
        if remaining < 1:
            seconds_to_next_token = round((1 - remaining) / self.refill_rate, 2)

        return allowed, {
            "remaining_tokens": round(remaining, 2),
            "max_tokens": self.max_tokens,
            "refill_rate": self.refill_rate,
            "retry_after_seconds": seconds_to_next_token,
        }

    def reset(self, key: str):
        """Manually reset a user's bucket — useful for testing/admin override."""
        self.r.delete(f"bucket:{key}")
