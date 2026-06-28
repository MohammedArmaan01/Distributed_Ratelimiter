# Distributed Rate Limiter

A production-pattern API rate limiter using the **token bucket algorithm**, backed by Redis for distributed state. Built to demonstrate real backend system design — not a tutorial copy.

This is the same core mechanism used by Stripe, GitHub, and most major API providers to throttle requests per user/API key.

---

## Why Token Bucket?

There are three common rate limiting strategies. This project specifically implements token bucket because it's the most commonly asked about in system design interviews:

| Strategy | Problem |
|---|---|
| **Fixed window** | Allows 2x burst at window boundaries (e.g. 100 requests at 0:59, another 100 at 1:00 = 200 in 2 seconds) |
| **Sliding window** | More accurate, but expensive — requires storing a timestamp log per request |
| **Token bucket** ✓ | O(1) memory per user, allows controlled bursts (good UX), smooths long-term rate — what this project implements |

**How it works:** Each user has a "bucket" holding up to `max_tokens`. Tokens refill continuously at `refill_rate` tokens/second. Every request consumes 1 token. Empty bucket = request denied with a `429` and a `Retry-After` header telling the client exactly when to try again.

---

## Architecture

```
Client Request
     │
     ▼
Flask API (server.py)
     │
     ▼
TokenBucketLimiter (rate_limiter.py)
     │
     ▼
Redis (atomic Lua script — prevents race conditions)
```

**The race condition problem and how it's solved:**
If two requests arrive simultaneously and both read "1 token remaining," both could be approved — over-spending the bucket. This project solves it with a **Redis Lua script** that performs the read-check-decrement as a single atomic operation, so Redis guarantees no other operation can interleave.

---

## Project Structure

```
ratelimiter/
├── rate_limiter.py     # Core token bucket algorithm (Lua script + Redis)
├── server.py           # Flask API exposing rate-limited endpoints
├── demo_test.py         # Automated test proving the limiter works
├── requirements.txt
└── README.md
```

---

## Setup

### 1. Install Redis

**On Kali/Debian/Ubuntu:**
```bash
sudo apt-get update
sudo apt-get install -y redis-server
sudo systemctl start redis-server
# or run directly:
redis-server --daemonize yes
```

**Verify Redis is running:**
```bash
redis-cli ping
# should return: PONG
```

### 2. Install Python dependencies

```bash
cd ratelimiter
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. Run the server

```bash
python3 server.py
```

You should see:
```
==================================================
  Distributed Rate Limiter API
  Token Bucket Algorithm + Redis
==================================================
  Tiers: ['free', 'pro', 'default']
  Server: http://localhost:5001
==================================================
```

### 4. Run the demo test (in a second terminal)

```bash
source venv/bin/activate
python3 demo_test.py
```

This fires real requests against the live server and shows exactly when/why requests get blocked — proving the refill mechanism works by waiting and retrying.

---

## API Endpoints

### `GET /api/resource`
The protected, rate-limited endpoint.

**Headers:**
- `X-API-Key` — identifies the caller (defaults to IP if missing)
- `X-Tier` — `free`, `pro`, or `default`

```bash
curl http://localhost:5001/api/resource \
  -H "X-API-Key: user123" \
  -H "X-Tier: pro"
```

**Success response (200):**
```json
{
  "message": "Request successful",
  "data": {"resource_id": 42, "content": "..."},
  "rate_limit": {
    "remaining_tokens": 49.0,
    "max_tokens": 50,
    "refill_rate": 1.0
  }
}
```

**Blocked response (429):**
```json
{
  "error": "rate_limit_exceeded",
  "message": "Too many requests. Retry after 8.98s",
  "retry_after_seconds": 8.98
}
```

### `GET /api/status`
Check remaining tokens **without** consuming one.

### `POST /api/admin/reset`
Reset a user's bucket (testing/support use).
```bash
curl -X POST http://localhost:5001/api/admin/reset \
  -H "Content-Type: application/json" \
  -d '{"api_key": "user123"}'
```

### `GET /health`
Service + Redis connectivity check.

---

## Rate Limit Tiers (configurable in `server.py`)

| Tier | Burst (max tokens) | Steady rate |
|---|---|---|
| `free` | 5 requests | 1 per 10 seconds |
| `default` | 10 requests | 1 per 2 seconds |
| `pro` | 50 requests | 1 per second |

Modify `LIMITER_TIERS` in `server.py` to add your own tiers.

---

## What This Demonstrates (for interviews)

- **Distributed state management** — rate limit state lives in Redis, not in-process memory, so it works correctly across multiple API server instances (horizontal scaling)
- **Atomicity / race condition handling** — using Redis Lua scripting to make check-and-decrement a single atomic operation
- **Algorithm tradeoffs** — token bucket vs fixed/sliding window, and why token bucket is preferred for APIs that need to allow bursts
- **Proper HTTP semantics** — `429 Too Many Requests` with `Retry-After` header, matching real-world API standards (GitHub, Stripe, Twitter all do this)
- **Tiered service design** — modeling how real SaaS products gate features by plan

---

## Possible Extensions

- Add a sliding window log limiter alongside token bucket, benchmark both
- Add Prometheus metrics endpoint to track block rate over time
- Containerize with Docker Compose (Flask + Redis in one `docker-compose up`)
- Add JWT auth so `X-API-Key` is verified, not just trusted from the header

---

## Author

**Mohammed Armaan**
Cybersecurity & ML Security Engineer
[GitHub](https://github.com/MohammedArmaan01) · [LinkedIn](https://www.linkedin.com/in/mohammedarmaan00/)
