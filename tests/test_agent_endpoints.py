import requests
import json
import time
import sys

# Reconfigure sys.stdout to handle UTF-8 console output on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

def test_agent_flow():
    # Start server and run test
    url_base = "http://127.0.0.1:8000"
    
    print("\n--- Starting Integrated Multi-Agent REST API Tests ---")
    
    # 1. Test Health endpoint
    try:
        r = requests.get(f"{url_base}/")
        print(f"[PASS] GET / -> status_code={r.status_code}")
        print(f"       Response: {r.json()}")
    except Exception as e:
        print(f"[FAIL] GET / -> Error connecting to server: {e}")
        return

    # 2. Test POST /api/agent/diagnose with commercial budget (PKR 1500)
    print("\n[TEST] Submitting diagnostic request with standard budget (PKR 1500)...")
    payload = {
        "inputText": "gandum ke patay pe peela powder agaya hai",
        "budget": 1500.0,
        "latitude": 33.6844,
        "longitude": 72.9892
    }
    
    try:
        r = requests.post(f"{url_base}/api/agent/diagnose", data=payload)
        print(f"[STATUS] POST /api/agent/diagnose -> status_code={r.status_code}")
        res = r.json()
        assert res["success"] is True
        assert "disease" in res
        assert "trace" in res
        print(f"[PASS] Successfully diagnosed: {res['disease']['disease_name']}")
        print(f"       Urdu Disease Name: {res['disease']['disease_name_urdu']}")
        print(f"       Urdu Urgency Level: {res['disease']['urgency_level_urdu']}")
        print(f"       Urdu Contagion Rate: {res['disease']['contagion_rate_urdu']}")
        print(f"       Treatments Urdu: {res['disease']['treatments_urdu']}")
        
        trace_id = res["trace"]["trace_id"]
        print(f"       Generated Trace ID: {trace_id}")
        print(f"       Active Workplan Steps:")
        for task in res["trace"]["tasks"]:
            print(f"         - Step {task['step']}: {task['action']} ({task['status']})")
        print(f"       Active Reasoning Steps:")
        for step in res["trace"]["reasoningSteps"]:
            print(f"         - [{step['type']}]: {step['content']}")
            
        # 3. Test GET /api/agent/logs/{trace_id}
        print(f"\n[TEST] Retrieving cognitive reasoning log trace for '{trace_id}'...")
        r_logs = requests.get(f"{url_base}/api/agent/logs/{trace_id}")
        print(f"[STATUS] GET /api/agent/logs/{trace_id} -> status_code={r_logs.status_code}")
        logs_res = r_logs.json()
        assert logs_res["trace_id"] == trace_id
        assert len(logs_res["traces"]) > 0
        print(f"[PASS] Successfully retrieved {len(logs_res['traces'])} logs from cognitive cache!")
        for idx, log in enumerate(logs_res["traces"][:3]):
            print(f"         Log {idx+1}: [{log['agent']} - {log['type']}]: {log['content']}")
            
    except AssertionError as e:
        print(f"[FAIL] Assertion failed: {e}")
    except Exception as e:
        print(f"[FAIL] Error occurred during test: {e}")

if __name__ == "__main__":
    test_agent_flow()
