import os, re, time, base64, requests
from bs4 import BeautifulSoup
from nacl import encoding, public

CHARTS = [
    ("Netflix UK Top 10", "://flixpatrol.com"),
    ("Prime Video UK Top 10", "://flixpatrol.com"),
    ("Disney+ UK Top 10", "://flixpatrol.com"),
    ("Apple TV+ UK Top 10", "://flixpatrol.com"),
    ("Paramount+ UK Top 10", "://flixpatrol.com"),
]

CLIENT_ID = os.environ["TRAKT_CLIENT_ID"].strip()
REFRESH_TOKEN = os.environ["TRAKT_REFRESH_TOKEN"].strip()
API = "https://" + "api.trakt.tv"

def update_gh_secret(secret_name, secret_value):
    gh_token = os.environ.get("GH_PAT", "").strip()
    repo = os.environ.get("GH_REPO", "").strip()
    if not gh_token or not repo:
        print("Warning: GH_PAT not set; rotated refresh token was not saved automatically.")
        return
    gh_headers = {"Authorization": f"Bearer {gh_token}", "Accept": "application/vnd.github+json"}
    pub = requests.get(f"https://github.com{repo}/actions/secrets/public-key", headers=gh_headers).json()
    pk = public.PublicKey(pub["key"].encode("utf-8"), encoding.Base64Encoder())
    encrypted = base64.b64encode(public.SealedBox(pk).encrypt(secret_value.encode("utf-8"))).decode("utf-8")
    r = requests.put(f"https://github.com{repo}/actions/secrets/{secret_name}", headers=gh_headers, json={
        "encrypted_value": encrypted, "key_id": pub["key_id"]
    })
    print("Rotated refresh token saved to GitHub Secrets:", r.status_code)

# 1. Refresh Access Token
token_res = requests.post(API + "/oauth/token", json={
    "refresh_token": REFRESH_TOKEN,
    "client_id": CLIENT_ID,
    "redirect_uri": "urn:ietf:wg:oauth:2.0:oob",
    "grant_type": "refresh_token",
}, headers={"Content-Type": "application/json", "User-Agent": "flixpatrol-sync/1.0"}).json()

if "access_token" not in token_res:
    print("Auth error:", token_res)
    exit(1)

if "refresh_token" in token_res:
    update_gh_secret("TRAKT_REFRESH_TOKEN", token_res["refresh_token"])

headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {token_res['access_token']}",
    "trakt-api-version": "2",
    "trakt-api-key": CLIENT_ID,
    "User-Agent": "flixpatrol-sync/1.0",
}

user_lists = requests.get(API + "/users/me/lists", headers=headers).json()
existing_slugs = {lst["ids"]["slug"] for lst in user_lists}

# 2. Loop Through Each Streaming Platform
for list_name, path in CHARTS:
    url = "https://" + path
    slug = re.sub(r"[^a-z0-9]+", "-", list_name.lower()).strip("-")
    print(f"\n--- Syncing {list_name} ---")

    html = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}).text
    soup = BeautifulSoup(html, "html.parser")
    titles = []
    for a in soup.select("a[href^='/title/']"):
        name = a.get_text(strip=True)
        if name and name not in titles:
            titles.append(name)

    if not titles:
        print(f"No titles found for {list_name}.")
        continue

    if slug not in existing_slugs:
        create_res = requests.post(API + "/users/me/lists", headers=headers, json={
            "name": list_name, "privacy": "private"
        })
        if create_res.status_code not in (200, 201):
            print(f"Could not create '{list_name}' (Free Trakt limit is 2 lists):", create_res.text)
            continue
        existing_slugs.add(slug)

    movies, shows = [], []
    for title in titles[:20]:
        search = requests.get(API + "/search/movie,show", params={"query": title}, headers=headers).json()
        if search:
            top = search
            if top["type"] == "movie":
                movies.append({"ids": top["movie"]["ids"]})
            elif top["type"] == "show":
                shows.append({"ids": top["show"]["ids"]})
        time.sleep(0.2)

    existing = requests.get(f"{API}/users/me/lists/{slug}/items", headers=headers).json()
    old_movies = [{"ids": i["movie"]["ids"]} for i in existing if i["type"] == "movie"]
    old_shows = [{"ids": i["show"]["ids"]} for i in existing if i["type"] == "show"]

    if old_movies or old_shows:
        requests.post(f"{API}/users/me/lists/{slug}/items/remove", headers=headers, json={"movies": old_movies, "shows": old_shows})

    requests.post(f"{API}/users/me/lists/{slug}/items", headers=headers, json={"movies": movies, "shows": shows})
    print(f"Synced {len(movies)} movies and {len(shows)} shows to '{list_name}'.")
