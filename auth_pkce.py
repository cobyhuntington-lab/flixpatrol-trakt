import os, time, requests

CLIENT_ID = os.environ["TRAKT_CLIENT_ID"].strip()
headers = {"Content-Type": "application/json", "User-Agent": "flixpatrol-sync/1.0"}
BASE = "https://" + "api.trakt.tv/oauth/device"

# 1. Request a Device Code
res = requests.post(BASE + "/code", json={"client_id": CLIENT_ID}, headers=headers).json()

if "user_code" not in res:
    print("Error:", res)
    exit(1)

print("=========================================")
print("1. OPEN THIS PAGE:  trakt.tv/activate")
print(f"2. ENTER THIS CODE: {res['user_code']}")
print("=========================================", flush=True)

# 2. Poll Trakt for up to 5 minutes while you approve it on your phone
device_code = res["device_code"]
interval = res.get("interval", 5)

for _ in range(60):
    time.sleep(interval)
    token_res = requests.post(BASE + "/token", json={
        "code": device_code,
        "client_id": CLIENT_ID
    }, headers=headers)
    
    if token_res.status_code == 200:
        data = token_res.json()
        print("\nSUCCESS! COPY THIS REFRESH TOKEN:")
        print(data["refresh_token"])
        break
    elif token_res.status_code != 400:
        print("Unexpected status:", token_res.status_code, token_res.text)
        break
