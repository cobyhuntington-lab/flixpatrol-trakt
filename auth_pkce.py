import os, hashlib, base64, secrets, requests

CLIENT_ID = os.environ["TRAKT_CLIENT_ID"].strip()
REDIRECT_URI = "urn:ietf:wg:oauth:2.0:oob"

verifier = secrets.token_urlsafe(64)
challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()

auth_url = (
    f"https://trakt.tv"
    f"&client_id={CLIENT_ID}&redirect_uri={REDIRECT_URI}"
    f"&code_challenge={challenge}&code_challenge_method=S256"
)

print("\n1. OPEN THIS URL IN YOUR PHONE BROWSER:\n", auth_url)
code = os.environ.get("TRAKT_AUTH_CODE", "").strip()

if code:
    res = requests.post("https://trakt.tv", json={
        "code": code,
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    }).json()
    print("\nSUCCESS! Copy this Refresh Token into your GitHub Secret (TRAKT_REFRESH_TOKEN):\n")
    print(res.get("refresh_token", res))
