import os, re, base64, requests

# UK Streaming Providers
PROVIDERS = [
    
    ("Disney+ UK Top 10", "dnp"),
    ("Apple TV+ UK Top 10", "atp"),
    ("Paramount+ UK Top 10", "pmp"),
    ("Netflix UK Top 10", "nfx"),
    ("Prime Video UK Top 10", "amp"),
]

CLIENT_ID = os.environ["TRAKT_CLIENT_ID"].strip()
ACCESS_TOKEN = os.environ["TRAKT_REFRESH_TOKEN"].strip()
API = base64.b64decode("aHR0cHM6Ly9hcGkudHJha3QudHY=").decode()
JW_API = base64.b64decode("aHR0cHM6Ly9hcGlzLmp1c3R3YXRjaC5jb20vZ3JhcGhxbA==").decode()

headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {ACCESS_TOKEN}",
    "trakt-api-version": "2",
    "trakt-api-key": CLIENT_ID,
    "User-Agent": "flixpatrol-sync/1.0",
}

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
          originalReleaseYear
          externalIds {
            imdbId
          }
        }
      }
    }
  }
}
"""

for list_name, pkg in PROVIDERS:
    slug = re.sub(r"[^a-z0-9]+", "-", list_name.lower()).strip("-")
    print(f"\n--- Syncing {list_name} ---")

    payload = {
        "query": QUERY,
        "variables": {
            "country": "GB",
            "language": "en",
            "first": 15,
            "popularTitlesFilter": {"packages": [pkg]},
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
            print(f"Could not create '{list_name}' (Free Trakt limit is 2 lists):", create_res.text)
            continue
        existing_slugs.add(slug)

    movies, shows = [], []
    for edge in edges:
        node = edge["node"]
        content = node["content"]
        imdb_id = (content.get("externalIds") or {}).get("imdbId")
        title = content.get("title")
        print(f"  - {title} ({node['objectType']})")

        if imdb_id:
            if node["objectType"] == "MOVIE":
                movies.append({"ids": {"imdb": imdb_id}})
            else:
                shows.append({"ids": {"imdb": imdb_id}})

    existing = requests.get(f"{API}/users/me/lists/{slug}/items", headers=headers).json()
    old_movies = [{"ids": i["movie"]["ids"]} for i in existing if i["type"] == "movie"]
    old_shows = [{"ids": i["show"]["ids"]} for i in existing if i["type"] == "show"]

    if old_movies or old_shows:
        requests.post(f"{API}/users/me/lists/{slug}/items/remove", headers=headers, json={"movies": old_movies, "shows": old_shows})

    requests.post(f"{API}/users/me/lists/{slug}/items", headers=headers, json={"movies": movies, "shows": shows})
    print(f"Synced {len(movies)} movies and {len(shows)} shows to '{list_name}'.")
