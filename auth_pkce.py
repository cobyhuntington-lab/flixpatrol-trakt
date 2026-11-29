import os, hashlib, base64, secrets, requests

CLIENT_ID = os.environ["TRAKT_CLIENT_ID"].strip()
REDIRECT_URI = "urn:ietf:wg:oauth:2.0:oob"

mode = os.environ.get("AUTH_STEP", "link")

if mode == "link":
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    print("=== COPY THIS VERIFIER ===")
    print(verifier)
    print("\n=== CLICK THIS LINK ===")
    print(f"https://trakt.tv{CLIENT_ID}&redirect_uri={REDIRECT_URI}&code_challenge={challenge}&code_challenge_method=S256")
else:
    verifier = os.environ["VERIFIER"].strip()
    code = os.environ["AUTH_CODE"].strip()
    res = requests.post("https://trakt.tv", json={
        "code": code,
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    }).json()
    print("=== COPY THIS REFRESH TOKEN ===")
    print(res.get("refresh_token", res))
