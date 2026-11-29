import os, re, time, requests
from bs4 import BeautifulSoup

DOMAIN = "flix" + "patrol.com"
CHARTS = [
    ("Netflix UK Top 10", "/top10/netflix/united-kingdom/"),
    ("Prime Video UK Top 10", "/top10/amazon-prime/united-kingdom/"),
    ("Disney+ UK Top 10", "/top10/disney/united-kingdom/"),
    ("Apple TV+ UK Top 10", "/top10/apple-tv/united-kingdom/"),
    ("Paramount+ UK Top 10", "/top10/paramount-plus/united-kingdom/"),
]

CLIENT_ID = os.environ["TRAKT_CLIENT_ID"].strip()
REFRESH_TOKEN = os.environ["TRAKT_REFRESH_TOKEN"].strip()
API = "https://" + "api.trakt.tv"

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
    print("NOTE - NEW REFRESH TOKEN (save if needed):", token_res["refresh_token"])

headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {token_res['access_token']}",
    "trakt-api-version": "2",
    "trakt-api-key": CLIENT_ID,
    "User-Agent": "flixpatrol-sync/1.0",
}

user_lists = requests.get(API + "/users/me/lists", headers=headers).json()
existing_slugs = {lst["ids"]["slug"] for lst in user_lists}

# 2. Sync Each Platform
for list_name, path in CHARTS:
    url = "https://" + DOMAIN + path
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
