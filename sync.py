import os, re, time, requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

DOMAIN = "flix" + "patrol.com"
CHARTS = [
    ("Netflix UK Top 10", "/top10/netflix/united-kingdom/"),
    ("Prime Video UK Top 10", "/top10/amazon-prime/united-kingdom/"),
    ("Disney+ UK Top 10", "/top10/disney/united-kingdom/"),
    ("Apple TV+ UK Top 10", "/top10/apple-tv/united-kingdom/"),
    ("Paramount+ UK Top 10", "/top10/paramount-plus/united-kingdom/"),
]

CLIENT_ID = os.environ["TRAKT_CLIENT_ID"].strip()
ACCESS_TOKEN = os.environ["TRAKT_REFRESH_TOKEN"].strip()
API = "https://" + "api.trakt.tv"

headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {ACCESS_TOKEN}",
    "trakt-api-version": "2",
    "trakt-api-key": CLIENT_ID,
    "User-Agent": "flixpatrol-sync/1.0",
}

user_lists = requests.get(API + "/users/me/lists", headers=headers).json()
existing_slugs = {lst["ids"]["slug"] for lst in user_lists}

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
    page = context.new_page()

    for list_name, path in CHARTS:
        url = "https://" + DOMAIN + path
        slug = re.sub(r"[^a-z0-9]+", "-", list_name.lower()).strip("-")
        print(f"\n--- Syncing {list_name} ---")

        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(4000)
        html = page.content()
        soup = BeautifulSoup(html, "html.parser")

        titles = []
        for a in soup.select("a[href*='/title/']"):
            name = a.get_text(strip=True)
            if name and len(name) > 1 and name not in titles:
                titles.append(name)

        if not titles:
            print(f"No titles found for {list_name} (Title: {page.title()}).")
            continue

        print(f"Found {len(titles)} titles:", titles[:6])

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

    browser.close()
