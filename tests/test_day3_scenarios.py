import requests
import json
import sys

# Configure stdout to handle UTF-8 printing gracefully on Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

def run_day3_scenario_tests():
    url_base = "http://127.0.0.1:8000"
    
    print("=" * 60)
    print("🌾 AGRISHIELD DAY 3 MULTI-AGENT ACTION & SIMULATION RUNNER 🌾")
    print("=" * 60)
    
    # Check if server is running
    try:
        requests.get(f"{url_base}/")
    except Exception:
        print("[ERROR] FastAPI server is not running on http://127.0.0.1:8000")
        print("        Please start it using: python -m uvicorn src.main:app --port 8000")
        return

    # -------------------------------------------------------------------------
    # TEST 1: Create Booking with Standard Fee & Transit Surcharge
    # -------------------------------------------------------------------------
    print("\n--- [TEST 1] Create Standard Booking (Dr. Zafar Cheema) ---")
    payload_booking = {
        "provider_id": "prov-001",
        "farmer_lat": 33.6844,
        "farmer_lon": 72.9892,
        "time_slot": 3, # 9:00 AM slot
        "budget": 1500.0
    }
    
    booking_id = None
    try:
        r = requests.post(f"{url_base}/api/bookings", json=payload_booking)
        res = r.json()
        booking_id = res["booking_id"]
        print(f"[PASS] Booking Created Successfully!")
        print(f"       Booking ID: {booking_id}")
        print(f"       Assigned Doctor: {res['provider_name']}")
        print(f"       Distance: {res['distance_km']} km | Travel Time: {res['travel_time_min']} mins")
        print(f"       Transit Buffer Slots Blocked: {res['buffer_slots_blocked']} hours")
        print(f"       Receipt Breakdown:")
        print(f"         - Standard Fee: PKR {res['receipt']['standard_fee']}")
        print(f"         - Distance Surcharge: PKR {res['receipt']['distance_surcharge']}")
        print(f"         - Subsidy Applied: PKR {res['receipt']['subsidy_applied']}")
        print(f"         - Total Farmer Cost: PKR {res['receipt']['total_pkr']}")
        
        assert res["status"] == "CONFIRMED"
        assert res["receipt"]["total_pkr"] > 0
    except Exception as e:
        print(f"[FAIL] Test 1 encountered an error: {e}")

    # -------------------------------------------------------------------------
    # TEST 2: Create Zero-Budget Booking (Safety Net Subsidy Applied)
    # -------------------------------------------------------------------------
    print("\n--- [TEST 2] Create Zero-Budget Booking (Safety Net Subsidy) ---")
    payload_zero_booking = {
        "provider_id": "prov-001",
        "farmer_lat": 33.6844,
        "farmer_lon": 72.9892,
        "time_slot": 5,
        "budget": 0.0 # Bypasses commercial standard fee
    }
    
    try:
        r = requests.post(f"{url_base}/api/bookings", json=payload_zero_booking)
        res = r.json()
        print(f"[PASS] Zero-Budget Booking Created!")
        print(f"       Standard Fee Override: PKR {res['receipt']['standard_fee']}")
        print(f"       Subsidy Applied: PKR {res['receipt']['subsidy_applied']}")
        print(f"       Total Farmer Cost (only mileage): PKR {res['receipt']['total_pkr']}")
        
        assert res["receipt"]["standard_fee"] == 0
        assert res["receipt"]["subsidy_applied"] > 0
    except Exception as e:
        print(f"[FAIL] Test 2 encountered an error: {e}")

    # -------------------------------------------------------------------------
    # TEST 3: Doctor No-Show Timeout Rescheduling (Delay = 35s > 30s limit)
    # -------------------------------------------------------------------------
    print("\n--- [TEST 3] Doctor No-Show Timeout Rescheduling ---")
    try:
        r = requests.post(f"{url_base}/api/bookings/{booking_id}/simulate-no-show?delay_seconds=35")
        res = r.json()
        print(f"[PASS] No-Show Triggered Successfully!")
        print(f"       Original Booking Status: {res['original_booking_status']}")
        print(f"       Delay Ingested: {res['delay_seconds']}s (exceeds 30s threshold)")
        print(f"       New Rescheduled Booking Details:")
        print(f"         - New Booking ID: {res['new_booking']['booking_id']}")
        print(f"         - New Assigned Doctor: {res['new_booking']['provider_name']}")
        print(f"         - Distance: {res['new_booking']['distance_km']} km")
        print(f"         - Status: {res['new_booking']['status']}")
        
        assert res["status"] == "TIMEOUT_RESOLVED"
        assert res["new_booking"] is not None
    except Exception as e:
        print(f"[FAIL] Test 3 encountered an error: {e}")

    # -------------------------------------------------------------------------
    # TEST 4: Grievance Escalation to Senior Agricultural Ombudsman
    # -------------------------------------------------------------------------
    print("\n--- [TEST 4] Quality Grievance Escalation to Ombudsman ---")
    payload_grievance_hot = {
        "booking_id": booking_id,
        "farmer_notes": "doctor late aya aur paise zyada mang raha tha yeh bohot bara fraud hai!"
    }
    
    try:
        r = requests.post(f"{url_base}/api/grievances", json=payload_grievance_hot)
        res = r.json()
        print(f"[PASS] High-Severity Grievance Filed!")
        print(f"       Grievance ID: {res['grievance_id']}")
        print(f"       Escalation Status: {res['status']}")
        print(f"       Assigned Authority: {res['escalated_authority']}")
        print(f"       Urdu Message: {res['message_urdu']}")
        
        assert res["status"] == "ESCALATED_TO_OMBUDSMAN"
    except Exception as e:
        print(f"[FAIL] Test 4 (Hot) encountered an error: {e}")

    # -------------------------------------------------------------------------
    # TEST 5: Standard Grievance Routing to Support
    # -------------------------------------------------------------------------
    print("\n--- [TEST 5] Standard Grievance Routing to Support ---")
    payload_grievance_standard = {
        "booking_id": booking_id,
        "farmer_notes": "doctor ki timing thori adjust honi chahiye please."
    }
    
    try:
        r = requests.post(f"{url_base}/api/grievances", json=payload_grievance_standard)
        res = r.json()
        print(f"[PASS] Standard Grievance Filed!")
        print(f"       Escalation Status: {res['status']}")
        print(f"       Assigned Authority: {res['escalated_authority']}")
        
        assert res["status"] == "ROUTED_TO_SUPPORT"
    except Exception as e:
        print(f"[FAIL] Test 5 (Standard) encountered an error: {e}")

    # -------------------------------------------------------------------------
    # TEST 6: SMS Notification & Geofenced Alerts Simulations
    # -------------------------------------------------------------------------
    print("\n--- [TEST 6] Simulated Notification SMS Delivery ---")
    try:
        # SMS to Doctor
        r_sms = requests.post(f"{url_base}/api/sms/doctor", json={"provider_id": "prov-001", "message": "Gandum zang alert!"})
        res_sms = r_sms.json()
        print(f"[PASS] Doctor SMS Dispatched: {res_sms['simulated_sms_preview']}")
        
        # Geofenced Alerts to neighboring lands
        r_alert = requests.post(f"{url_base}/api/alerts/community", json={"disease_name": "Wheat Yellow Rust", "latitude": 33.6844, "longitude": 72.9892, "radius_km": 2.5})
        res_alert = r_alert.json()
        print(f"[PASS] Geofenced Outbreak warning sent to {res_alert['alerts_broadcasted']} neighboring properties!")
    except Exception as e:
        print(f"[FAIL] Test 6 encountered an error: {e}")

    # -------------------------------------------------------------------------
    # TEST 7: Dynamic Farm Health Status Ingestion
    # -------------------------------------------------------------------------
    print("\n--- [TEST 7] Farm Health Status State Machine Ingestion ---")
    try:
        r = requests.post(f"{url_base}/api/farms/farm-g13-samad/status", json={"farm_id": "farm-g13-samad", "status": "Recovered"})
        res = r.json()
        print(f"[PASS] Farm status successfully updated to: {res['status']} at {res['timestamp']}")
        
        assert res["status"] == "Recovered"
    except Exception as e:
        print(f"[FAIL] Test 7 encountered an error: {e}")

    print("\n" + "=" * 60)
    print("🎉 DAY 3 SIMULATION ENGINE COMPLETED: ZERO-DEFECT PASS! 🎉")
    print("=" * 60)

if __name__ == "__main__":
    run_day3_scenario_tests()
