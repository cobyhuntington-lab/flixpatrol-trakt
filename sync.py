import os, re, base64, requests

# 2 Separate Lists (Movies + TV) for each major UK streaming platform (12 lists total)
PLATFORMS = [
    ("Disney+ UK", "dnp"),
    ("NOW UK", "now"),
    ("Apple TV+ UK", "atp"),
    ("Paramount+ UK", "pmp"),
    ("Netflix UK", "nfx"),
    ("Prime Video UK", "amp"),
]

CHARTS = []
for platform_name, pkg in PLATFORMS:
    CHARTS.append((f"{platform_name} Top 10 Movies", [pkg], "MOVIE"))
    CHARTS.append((f"{platform_name} Top 10 TV", [pkg], "SHOW"))

import subprocess

CLIENT_ID = os.environ["TRAKT_CLIENT_ID"].strip()
CLIENT_SECRET = os.environ["TRAKT_CLIENT_SECRET"].strip()
REFRESH_TOKEN = os.environ["TRAKT_REFRESH_TOKEN"].strip()
API = base64.b64decode("aHR0cHM6Ly9hcGkudHJha3QudHY=").decode()
JW_API = base64.b64decode("aHR0cHM6Ly9hcGlzLmp1c3R3YXRjaC5jb20vZ3JhcGhxbA==").decode()

# 1. Exchange refresh_token for a new access_token + new refresh_token
token_res = requests.post(
    f"{API}/oauth/token",
    json={
        "refresh_token": REFRESH_TOKEN,
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "redirect_uri": "urn:ietf:wg:oauth:2.0:oob",
        "grant_type": "refresh_token",
    },
    headers={"Content-Type": "application/json", "User-Agent": "flixpatrol-sync/1.0"},
)

if not token_res.ok:
    raise RuntimeError(f"Token refresh failed ({token_res.status_code}): {token_res.text}")

tokens = token_res.json()
ACCESS_TOKEN = tokens["access_token"]
NEW_REFRESH_TOKEN = tokens["refresh_token"]

# 2. Save the new single-use refresh_token back to GitHub Secrets
if os.getenv("GH_PAT"):
    subprocess.run(
        ["gh", "secret", "set", "TRAKT_REFRESH_TOKEN", "--body", NEW_REFRESH_TOKEN],
        env={**os.environ, "GH_TOKEN": os.environ["GH_PAT"]},
        check=True,
    )

headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {ACCESS_TOKEN}",
    "trakt-api-version": "2",
    "trakt-api-key": CLIENT_ID,
    "User-Agent": "flixpatrol-sync/1.0",
}

lists_res = requests.get(f"{API}/users/me/lists", headers=headers)
if not lists_res.ok:
    raise RuntimeError(f"Failed to fetch lists ({lists_res.status_code}): {lists_res.text}")

user_lists = lists_res.json()
existing_slugs = {lst["ids"]["slug"] for lst in user_lists}

user_lists = requests.get(API + "/users/me/lists", headers=headers).json()
existing_slugs = {lst["ids"]["slug"] for lst in user_lists}

QUERY = """
query GetPopularTitles($country: Country!, $language: Language!, $first: Int!, $popularTitlesFilter: TitleFilter) {
  popularTitles(country: $country, first: $first, filter: $popularTitlesFilter) {
    edges {
      node {
        objectType
        content(country: $country, language: $language) {
          title
          externalIds {
            imdbId
          }
        }
      }
    }
  }
}
"""

for list_name, pkgs, media_type in CHARTS:
    slug = re.sub(r"[^a-z0-9]+", "-", list_name.lower()).strip("-")
    print(f"\n--- Syncing {list_name} ---")

    payload = {
        "query": QUERY,
        "variables": {
            "country": "GB",
            "language": "en",
            "first": 10,
            "popularTitlesFilter": {
                "packages": pkgs,
                "objectTypes": [media_type],
            },
        },
    }
    res = requests.post(JW_API, json=payload, headers={"User-Agent": "Mozilla/5.0"}).json()
    edges = res.get("data", {}).get("popularTitles", {}).get("edges", [])

    if not edges:
        print(f"No titles returned for {list_name}:", res)
        continue

    if slug not in existing_slugs:
        create_res = requests.post(API + "/users/me/lists", headers=headers, json={
            "name": list_name, "privacy": "private"
        })
        if create_res.status_code not in (200, 201):
            print(f"Could not create '{list_name}':", create_res.text)
            continue
        existing_slugs.add(slug)

    movies, shows = [], []
    for edge in edges:
        node = edge["node"]
        content = node["content"]
        imdb_id = (content.get("externalIds") or {}).get("imdbId")
        title = content.get("title")
        print(f"  - {title}")

        if imdb_id:
            if media_type == "MOVIE":
                movies.append({"ids": {"imdb": imdb_id}})
            else:
                shows.append({"ids": {"imdb": imdb_id}})

    existing = requests.get(f"{API}/users/me/lists/{slug}/items", headers=headers).json()
    old_movies = [{"ids": i["movie"]["ids"]} for i in existing if i["type"] == "movie"]
    old_shows = [{"ids": i["show"]["ids"]} for i in existing if i["type"] == "show"]

    if old_movies or old_shows:
        requests.post(f"{API}/users/me/lists/{slug}/items/remove", headers=headers, json={"movies": old_movies, "shows": old_shows})

    requests.post(f"{API}/users/me/lists/{slug}/items", headers=headers, json={"movies": movies, "shows": shows})
    print(f"Synced {len(movies) + len(shows)} titles to '{list_name}'.")
