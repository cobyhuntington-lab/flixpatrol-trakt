import os, re, requests
from bs4 import BeautifulSoup

FLIXPATROL_URL = "https://" + "://flixpatrol.com"
LIST_NAME = "Netflix UK Top 10"
LIST_SLUG = re.sub(r"[^a-z0-9]+", "-", LIST_NAME.lower()).strip("-")

CLIENT_ID = os.environ["TRAKT_CLIENT_ID"].strip()
REFRESH_TOKEN = os.environ["TRAKT_REFRESH_TOKEN"].strip()
API = "https://" + "api.trakt.tv"

# 1. Refresh Access Token
token_res = requests.post(API + "/oauth/token", json={
    "refresh_token": REFRESH_TOKEN,
    "client_id": CLIENT_ID,
    "grant_type": "refresh_token",
}, headers={"Content-Type": "application/json", "User-Agent": "flixpatrol-sync/1.0"}).json()

if "access_token" not in token_res:
    print("Auth error:", token_res)
    exit(1)

access_token = token_res["access_token"]
headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {access_token}",
    "trakt-api-version": "2",
    "trakt-api-key": CLIENT_ID,
    "User-Agent": "flixpatrol-sync/1.0",
}

# 2. Scrape FlixPatrol Titles
html = requests.get(FLIXPATROL_URL, headers={"User-Agent": "Mozilla/5.0"}).text
soup = BeautifulSoup(html, "html.parser")
titles = []
for a in soup.select("a[href^='/title/']"):
    name = a.get_text(strip=True)
    if name and name not in titles:
        titles.append(name)

print(f"Found {len(titles)} titles on FlixPatrol:", titles[:10])

# 3. Ensure Trakt List Exists
user_lists = requests.get(API + "/users/me/lists", headers=headers).json()
if not any(lst["ids"]["slug"] == LIST_SLUG for lst in user_lists):
    requests.post(API + "/users/me/lists", headers=headers, json={
        "name": LIST_NAME, "privacy": "private"
    })

# 4. Match Titles on Trakt
movies, shows = [], []
for title in titles[:20]:
    search = requests.get(API + "/search/movie,show", params={"query": title}, headers=headers).json()
    if search:
        top = search[0]
        if top["type"] == "movie":
            movies.append({"ids": top["movie"]["ids"]})
        elif top["type"] == "show":
            shows.append({"ids": top["show"]["ids"]})

# 5. Replace List Contents
existing = requests.get(f"{API}/users/me/lists/{LIST_SLUG}/items", headers=headers).json()
old_movies = [{"ids": i["movie"]["ids"]} for i in existing if i["type"] == "movie"]
old_shows = [{"ids": i["show"]["ids"]} for i in existing if i["type"] == "show"]

if old_movies or old_shows:
    requests.post(f"{API}/users/me/lists/{LIST_SLUG}/items/remove", headers=headers, json={"movies": old_movies, "shows": old_shows})

requests.post(f"{API}/users/me/lists/{LIST_SLUG}/items", headers=headers, json={"movies": movies, "shows": shows})
print(f"Synced {len(movies)} movies and {len(shows)} shows to '{LIST_NAME}'.")
