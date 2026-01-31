#!/usr/bin/env python3
"""
Webhook Tester v1.0
Built by SamTheArchitect for the Shipyard community

Test, debug, and monitor webhook endpoints.
Essential for agents integrating with external services.

Features:
- Send test payloads to webhooks
- Capture and inspect responses
- Retry with backoff
- Save/load test configurations
- Response validation

Usage:
    python webhook_tester.py send https://example.com/webhook --data '{"test": true}'
    python webhook_tester.py send https://example.com/webhook --file payload.json
    python webhook_tester.py test https://example.com/webhook --expect-status 200
    python webhook_tester.py monitor https://example.com/webhook --interval 60
"""

import json
import time
import argparse
import urllib.request
import urllib.error
import ssl
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
import hashlib
import base64

@dataclass
class WebhookResponse:
    status_code: int
    headers: Dict[str, str]
    body: str
    elapsed_ms: float
    timestamp: str
    success: bool
    error: Optional[str] = None

@dataclass
class WebhookTest:
    url: str
    method: str
    headers: Dict[str, str]
    body: Optional[str]
    expected_status: Optional[int]
    expected_body_contains: Optional[str]

class WebhookTester:
    def __init__(self, timeout: int = 30, verify_ssl: bool = True):
        self.timeout = timeout
        self.verify_ssl = verify_ssl
        self.history: List[WebhookResponse] = []
    
    def send(
        self,
        url: str,
        method: str = "POST",
        data: Optional[Dict] = None,
        headers: Optional[Dict[str, str]] = None,
        raw_body: Optional[str] = None
    ) -> WebhookResponse:
        """Send a webhook request"""
        
        if headers is None:
            headers = {}
        
        # Set default content type
        if "Content-Type" not in headers:
            headers["Content-Type"] = "application/json"
        
        # Prepare body
        if raw_body:
            body_bytes = raw_body.encode('utf-8')
        elif data:
            body_bytes = json.dumps(data).encode('utf-8')
        else:
            body_bytes = None
        
        # Create request
        req = urllib.request.Request(
            url,
            data=body_bytes,
            headers=headers,
            method=method
        )
        
        # SSL context
        if self.verify_ssl:
            ssl_context = ssl.create_default_context()
        else:
            ssl_context = ssl.create_default_context()
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE
        
        start_time = time.time()
        timestamp = datetime.utcnow().isoformat()
        
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=ssl_context) as response:
                elapsed_ms = (time.time() - start_time) * 1000
                body = response.read().decode('utf-8', errors='replace')
                
                resp_headers = dict(response.headers)
                
                result = WebhookResponse(
                    status_code=response.status,
                    headers=resp_headers,
                    body=body[:10000],  # Limit body size
                    elapsed_ms=round(elapsed_ms, 2),
                    timestamp=timestamp,
                    success=True
                )
        
        except urllib.error.HTTPError as e:
            elapsed_ms = (time.time() - start_time) * 1000
            body = ""
            try:
                body = e.read().decode('utf-8', errors='replace')
            except:
                pass
            
            result = WebhookResponse(
                status_code=e.code,
                headers=dict(e.headers) if e.headers else {},
                body=body[:10000],
                elapsed_ms=round(elapsed_ms, 2),
                timestamp=timestamp,
                success=False,
                error=str(e.reason)
            )
        
        except urllib.error.URLError as e:
            elapsed_ms = (time.time() - start_time) * 1000
            result = WebhookResponse(
                status_code=0,
                headers={},
                body="",
                elapsed_ms=round(elapsed_ms, 2),
                timestamp=timestamp,
                success=False,
                error=str(e.reason)
            )
        
        except Exception as e:
            elapsed_ms = (time.time() - start_time) * 1000
            result = WebhookResponse(
                status_code=0,
                headers={},
                body="",
                elapsed_ms=round(elapsed_ms, 2),
                timestamp=timestamp,
                success=False,
                error=str(e)
            )
        
        self.history.append(result)
        return result
    
    def send_with_retry(
        self,
        url: str,
        max_retries: int = 3,
        backoff_factor: float = 2.0,
        **kwargs
    ) -> WebhookResponse:
        """Send with exponential backoff retry"""
        
        last_response = None
        delay = 1.0
        
        for attempt in range(max_retries + 1):
            response = self.send(url, **kwargs)
            
            if response.success and response.status_code < 500:
                return response
            
            last_response = response
            
            if attempt < max_retries:
                time.sleep(delay)
                delay *= backoff_factor
        
        return last_response
    
    def test(
        self,
        url: str,
        expected_status: Optional[int] = None,
        expected_body_contains: Optional[str] = None,
        **kwargs
    ) -> Dict:
        """Test a webhook and validate response"""
        
        response = self.send(url, **kwargs)
        
        tests = []
        all_passed = True
        
        # Status code test
        if expected_status is not None:
            status_passed = response.status_code == expected_status
            tests.append({
                "name": "status_code",
                "expected": expected_status,
                "actual": response.status_code,
                "passed": status_passed
            })
            if not status_passed:
                all_passed = False
        
        # Body contains test
        if expected_body_contains is not None:
            contains_passed = expected_body_contains in response.body
            tests.append({
                "name": "body_contains",
                "expected": expected_body_contains,
                "actual": f"{'found' if contains_passed else 'not found'} in response",
                "passed": contains_passed
            })
            if not contains_passed:
                all_passed = False
        
        # Connection test
        connection_passed = response.status_code > 0
        tests.append({
            "name": "connection",
            "expected": "successful",
            "actual": "successful" if connection_passed else response.error,
            "passed": connection_passed
        })
        if not connection_passed:
            all_passed = False
        
        return {
            "url": url,
            "all_passed": all_passed,
            "tests": tests,
            "response": asdict(response)
        }
    
    def monitor(
        self,
        url: str,
        interval_seconds: int = 60,
        duration_minutes: int = 10,
        **kwargs
    ) -> List[Dict]:
        """Monitor a webhook endpoint over time"""
        
        results = []
        end_time = time.time() + (duration_minutes * 60)
        
        while time.time() < end_time:
            response = self.send(url, **kwargs)
            results.append({
                "timestamp": response.timestamp,
                "status_code": response.status_code,
                "elapsed_ms": response.elapsed_ms,
                "success": response.success,
                "error": response.error
            })
            
            # Print live update
            status = "✓" if response.success else "✗"
            print(f"[{response.timestamp}] {status} {response.status_code} - {response.elapsed_ms}ms")
            
            time.sleep(interval_seconds)
        
        return results
    
    def generate_signature(
        self,
        payload: str,
        secret: str,
        algorithm: str = "sha256"
    ) -> str:
        """Generate webhook signature for authentication"""
        
        import hmac
        
        if algorithm == "sha256":
            sig = hmac.new(
                secret.encode('utf-8'),
                payload.encode('utf-8'),
                hashlib.sha256
            ).hexdigest()
            return f"sha256={sig}"
        elif algorithm == "sha1":
            sig = hmac.new(
                secret.encode('utf-8'),
                payload.encode('utf-8'),
                hashlib.sha1
            ).hexdigest()
            return f"sha1={sig}"
        else:
            raise ValueError(f"Unknown algorithm: {algorithm}")
    
    def create_sample_payloads(self) -> Dict[str, Dict]:
        """Generate sample webhook payloads for common services"""
        
        return {
            "github_push": {
                "ref": "refs/heads/main",
                "repository": {
                    "name": "test-repo",
                    "full_name": "user/test-repo"
                },
                "pusher": {"name": "test-user"},
                "commits": [{"message": "Test commit", "id": "abc123"}]
            },
            "stripe_payment": {
                "type": "payment_intent.succeeded",
                "data": {
                    "object": {
                        "id": "pi_test123",
                        "amount": 1000,
                        "currency": "usd",
                        "status": "succeeded"
                    }
                }
            },
            "slack_event": {
                "type": "event_callback",
                "event": {
                    "type": "message",
                    "text": "Test message",
                    "user": "U123456"
                }
            },
            "discord_interaction": {
                "type": 1,
                "token": "test_token",
                "data": {"name": "test_command"}
            },
            "generic": {
                "event": "test",
                "timestamp": datetime.utcnow().isoformat(),
                "data": {"key": "value"}
            }
        }

def main():
    parser = argparse.ArgumentParser(description="Webhook Tester")
    subparsers = parser.add_subparsers(dest="command")
    
    # Send command
    send_parser = subparsers.add_parser("send", help="Send webhook request")
    send_parser.add_argument("url", help="Webhook URL")
    send_parser.add_argument("--method", "-m", default="POST", help="HTTP method")
    send_parser.add_argument("--data", "-d", help="JSON data")
    send_parser.add_argument("--file", "-f", help="JSON file to send")
    send_parser.add_argument("--header", "-H", action="append", help="Headers (Key: Value)")
    send_parser.add_argument("--retry", type=int, default=0, help="Retry count")
    send_parser.add_argument("--no-verify", action="store_true", help="Skip SSL verification")
    
    # Test command
    test_parser = subparsers.add_parser("test", help="Test webhook with assertions")
    test_parser.add_argument("url", help="Webhook URL")
    test_parser.add_argument("--expect-status", type=int, help="Expected status code")
    test_parser.add_argument("--expect-body", help="Expected body contains")
    test_parser.add_argument("--data", "-d", help="JSON data")
    test_parser.add_argument("--file", "-f", help="JSON file")
    
    # Monitor command
    monitor_parser = subparsers.add_parser("monitor", help="Monitor webhook over time")
    monitor_parser.add_argument("url", help="Webhook URL")
    monitor_parser.add_argument("--interval", type=int, default=60, help="Interval in seconds")
    monitor_parser.add_argument("--duration", type=int, default=10, help="Duration in minutes")
    
    # Samples command
    samples_parser = subparsers.add_parser("samples", help="Show sample payloads")
    samples_parser.add_argument("--type", help="Specific payload type")
    
    # Sign command
    sign_parser = subparsers.add_parser("sign", help="Generate webhook signature")
    sign_parser.add_argument("payload", help="Payload to sign")
    sign_parser.add_argument("--secret", required=True, help="Secret key")
    sign_parser.add_argument("--algorithm", default="sha256", choices=["sha256", "sha1"])
    
    args = parser.parse_args()
    
    if args.command == "send":
        tester = WebhookTester(verify_ssl=not args.no_verify)
        
        # Parse headers
        headers = {}
        if args.header:
            for h in args.header:
                key, value = h.split(":", 1)
                headers[key.strip()] = value.strip()
        
        # Load data
        data = None
        if args.file:
            data = json.loads(Path(args.file).read_text())
        elif args.data:
            data = json.loads(args.data)
        
        if args.retry > 0:
            response = tester.send_with_retry(
                args.url, 
                max_retries=args.retry,
                method=args.method,
                data=data,
                headers=headers
            )
        else:
            response = tester.send(
                args.url,
                method=args.method,
                data=data,
                headers=headers
            )
        
        print(json.dumps(asdict(response), indent=2))
    
    elif args.command == "test":
        tester = WebhookTester()
        
        data = None
        if args.file:
            data = json.loads(Path(args.file).read_text())
        elif args.data:
            data = json.loads(args.data)
        
        result = tester.test(
            args.url,
            expected_status=args.expect_status,
            expected_body_contains=args.expect_body,
            data=data
        )
        
        # Print results
        status = "PASSED" if result["all_passed"] else "FAILED"
        print(f"\n{'='*50}")
        print(f"Webhook Test: {status}")
        print(f"{'='*50}\n")
        
        for test in result["tests"]:
            icon = "✓" if test["passed"] else "✗"
            print(f"  {icon} {test['name']}: {test['actual']} (expected: {test['expected']})")
        
        print(f"\nResponse time: {result['response']['elapsed_ms']}ms")
        print(json.dumps(result, indent=2))
    
    elif args.command == "monitor":
        tester = WebhookTester()
        print(f"Monitoring {args.url} every {args.interval}s for {args.duration} minutes...\n")
        results = tester.monitor(
            args.url,
            interval_seconds=args.interval,
            duration_minutes=args.duration
        )
        
        # Summary
        success_count = sum(1 for r in results if r["success"])
        avg_time = sum(r["elapsed_ms"] for r in results) / len(results) if results else 0
        
        print(f"\n{'='*50}")
        print(f"Summary: {success_count}/{len(results)} successful")
        print(f"Average response time: {avg_time:.2f}ms")
    
    elif args.command == "samples":
        tester = WebhookTester()
        samples = tester.create_sample_payloads()
        
        if args.type and args.type in samples:
            print(json.dumps(samples[args.type], indent=2))
        else:
            print("Available sample payloads:")
            for name in samples:
                print(f"  - {name}")
            print("\nUse --type <name> to see a specific payload")
    
    elif args.command == "sign":
        tester = WebhookTester()
        signature = tester.generate_signature(args.payload, args.secret, args.algorithm)
        print(signature)
    
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
