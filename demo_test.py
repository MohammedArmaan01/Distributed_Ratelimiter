"""
demo_test.py
============
Demonstrates the rate limiter working end-to-end by firing
rapid requests and showing exactly when/why they get blocked.

Run: python3 demo_test.py
(Make sure server.py is running first on port 5001)
"""

import requests
import time

BASE_URL = "http://localhost:5001"


def fire_requests(tier="default", count=15, api_key="demo-user-1"):
    print(f"\n{'='*60}")
    print(f"  Testing tier: {tier}  |  API key: {api_key}")
    print(f"{'='*60}")

    headers = {"X-API-Key": api_key, "X-Tier": tier}

    for i in range(count):
        r = requests.get(f"{BASE_URL}/api/resource", headers=headers)

        if r.status_code == 200:
            data = r.json()
            remaining = data["rate_limit"]["remaining_tokens"]
            print(f"  [{i+1:2d}] ✓ 200 OK     | tokens remaining: {remaining}")
        elif r.status_code == 429:
            data = r.json()
            print(f"  [{i+1:2d}] ✗ 429 BLOCKED | retry after: {data['retry_after_seconds']}s")
        else:
            print(f"  [{i+1:2d}] ? {r.status_code} {r.text[:60]}")

        time.sleep(0.2)  # rapid-fire, simulating burst traffic


def test_refill():
    print(f"\n{'='*60}")
    print("  Testing token refill over time")
    print(f"{'='*60}")

    headers = {"X-API-Key": "refill-test-user", "X-Tier": "free"}

    print("  Draining bucket (free tier = 5 tokens)...")
    for i in range(6):
        r = requests.get(f"{BASE_URL}/api/resource", headers=headers)
        status = "OK" if r.status_code == 200 else "BLOCKED"
        print(f"  Request {i+1}: {status} ({r.status_code})")

    print("\n  Waiting 12 seconds for refill (free tier = 1 token per 10s)...")
    time.sleep(12)

    r = requests.get(f"{BASE_URL}/api/resource", headers=headers)
    status = "OK" if r.status_code == 200 else "BLOCKED"
    print(f"  Request after wait: {status} ({r.status_code})")
    if r.status_code == 200:
        print("  ✓ Refill confirmed — token became available after waiting")


def reset_demo_users():
    for key in ["demo-user-1", "demo-user-2", "refill-test-user"]:
        requests.post(f"{BASE_URL}/api/admin/reset", json={"api_key": key})
    print("Demo users reset.\n")


if __name__ == "__main__":
    print("Checking server health...")
    try:
        r = requests.get(f"{BASE_URL}/health", timeout=3)
        print(f"Server status: {r.json()}\n")
    except requests.exceptions.ConnectionError:
        print("ERROR: Server not running. Start it with: python3 server.py")
        exit(1)

    reset_demo_users()

    # Test 1 — free tier gets blocked fast (5 token burst limit)
    fire_requests(tier="free", count=8, api_key="demo-user-1")

    # Test 2 — pro tier handles much higher burst (50 tokens)
    fire_requests(tier="pro", count=15, api_key="demo-user-2")

    # Test 3 — prove tokens actually refill over time
    test_refill()

    print(f"\n{'='*60}")
    print("  Demo complete.")
    print(f"{'='*60}\n")
