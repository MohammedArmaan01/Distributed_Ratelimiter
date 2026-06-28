"""
server.py
=========
Flask API demonstrating the token bucket rate limiter in action.

Endpoints:
  GET  /api/resource       — protected endpoint, rate limited per API key
  GET  /api/status         — check remaining tokens without consuming one
  POST /api/admin/reset    — reset a user's bucket (admin/testing)
  GET  /health             — service health check

Run: python3 server.py
Requires: Redis running on localhost:6379 (see README for setup)
"""

import redis
from flask import Flask, request, jsonify
from rate_limiter import TokenBucketLimiter

app = Flask(__name__)

# Connect to Redis
redis_client = redis.Redis(host='localhost', port=6379, db=0, decode_responses=False)

# Different rate limit tiers — simulating API plans like real services do
# (Stripe, GitHub, etc. all have tiered rate limits per API key type)
LIMITER_TIERS = {
    "free":    TokenBucketLimiter(redis_client, max_tokens=5,  refill_rate=0.1),   # 5 burst, 1 per 10s steady
    "pro":     TokenBucketLimiter(redis_client, max_tokens=50, refill_rate=1.0),   # 50 burst, 1 per second
    "default": TokenBucketLimiter(redis_client, max_tokens=10, refill_rate=0.5),   # 10 burst, 1 per 2s steady
}


def get_api_key():
    """Extract API key from header, default to IP if missing (for demo purposes)."""
    return request.headers.get("X-API-Key", request.remote_addr)


def get_tier():
    """Determine rate limit tier from API key header."""
    return request.headers.get("X-Tier", "default")


@app.route("/health", methods=["GET"])
def health():
    try:
        redis_client.ping()
        return jsonify({"status": "ok", "redis": "connected"})
    except redis.ConnectionError:
        return jsonify({"status": "error", "redis": "disconnected"}), 503


@app.route("/api/resource", methods=["GET"])
def get_resource():
    api_key = get_api_key()
    tier = get_tier()
    limiter = LIMITER_TIERS.get(tier, LIMITER_TIERS["default"])

    allowed, info = limiter.is_allowed(api_key)

    headers = {
        "X-RateLimit-Limit": str(info["max_tokens"]),
        "X-RateLimit-Remaining": str(info["remaining_tokens"]),
        "X-RateLimit-Tier": tier,
    }

    if not allowed:
        headers["Retry-After"] = str(info["retry_after_seconds"])
        return jsonify({
            "error": "rate_limit_exceeded",
            "message": f"Too many requests. Retry after {info['retry_after_seconds']}s",
            "tier": tier,
            **info
        }), 429, headers

    return jsonify({
        "message": "Request successful",
        "data": {"resource_id": 42, "content": "This is your protected resource"},
        "rate_limit": info
    }), 200, headers


@app.route("/api/status", methods=["GET"])
def status():
    """Check current bucket state without consuming a token."""
    api_key = get_api_key()
    tier = get_tier()
    bucket_key = f"bucket:{api_key}"

    bucket = redis_client.hgetall(bucket_key)
    if not bucket:
        max_tokens = LIMITER_TIERS.get(tier, LIMITER_TIERS["default"]).max_tokens
        return jsonify({
            "api_key": api_key,
            "tier": tier,
            "remaining_tokens": max_tokens,
            "note": "no requests made yet, bucket is full"
        })

    tokens = float(bucket.get(b'tokens', 0))
    return jsonify({
        "api_key": api_key,
        "tier": tier,
        "remaining_tokens": round(tokens, 2),
    })


@app.route("/api/admin/reset", methods=["POST"])
def admin_reset():
    """Reset a specific user's bucket — useful for testing or support overrides."""
    body = request.get_json(force=True)
    target_key = body.get("api_key")
    if not target_key:
        return jsonify({"error": "api_key required in body"}), 400

    for limiter in LIMITER_TIERS.values():
        limiter.reset(target_key)

    return jsonify({"message": f"Rate limit reset for {target_key}"})


if __name__ == "__main__":
    print("=" * 50)
    print("  Distributed Rate Limiter API")
    print("  Token Bucket Algorithm + Redis")
    print("=" * 50)
    print(f"  Tiers: {list(LIMITER_TIERS.keys())}")
    print("  Server: http://localhost:5001")
    print("=" * 50)
    app.run(host="0.0.0.0", port=5001, debug=False, threaded=True)
