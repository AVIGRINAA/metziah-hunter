
import os
import requests
import time
from datetime import date
from urllib.parse import urlparse, parse_qs, unquote
from bs4 import BeautifulSoup

BASEROW_URL = "https://api.baserow.io"
TOKEN = os.getenv("BASEROW_TOKEN")
PRODUCTS_TABLE_ID = os.getenv("PRODUCTS_TABLE_ID")
RESULTS_TABLE_ID = os.getenv("RESULTS_TABLE_ID")

session = requests.Session()
session.headers.update({
    "Authorization": f"Token {TOKEN}",
    "User-Agent": "Mozilla/5.0"
})


def get_rows(table_id):
    url = f"{BASEROW_URL}/api/database/rows/table/{table_id}/"
    rows = []

    while url:
        response = session.get(
            url,
            params={"user_field_names": "true", "size": 200}
        )
        response.raise_for_status()
        data = response.json()
        rows.extend(data.get("results", []))
        url = data.get("next")

    return rows


def clean_url(url):
    parsed = urlparse(url)

    if "duckduckgo.com" in parsed.netloc:
        target = parse_qs(parsed.query).get("uddg", [])
        if target:
            url = unquote(target[0])

    return url.split("#")[0].rstrip("/")


def search_web(query):
    url = "https://html.duckduckgo.com/html/"

    response = requests.get(
        url,
        params={"q": query, "kl": "il-he"},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=30
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    results = []

    for item in soup.select(".result"):
        title_element = item.select_one(".result__a")
        snippet_element = item.select_one(".result__snippet")

        if not title_element:
            continue

        title = title_element.get_text(" ", strip=True)
        link = clean_url(title_element.get("href", ""))

        if not link.startswith(("http://", "https://")):
            continue

        snippet = (
            snippet_element.get_text(" ", strip=True)
            if snippet_element else ""
        )

        results.append({
            "title": title,
            "url": link,
            "snippet": snippet
        })

    return results


def create_result(product, result):
    url = f"{BASEROW_URL}/api/database/rows/table/{RESULTS_TABLE_ID}/"

    domain = urlparse(result["url"]).netloc.replace("www.", "")

    row = {
        "כותרת המודעה": result["title"],
        "שם המוצר": product.get("שם המוצר", ""),
        "שם האתר": domain,
        "קטע מהטקסט": result["snippet"],
        "קישור ישיר": result["url"],
        "תאריך גילוי": date.today().isoformat(),
        "מוצר": [product["id"]]
    }

    response = session.post(
        url,
        params={"user_field_names": "true"},
        json=row,
        timeout=30
    )
    response.raise_for_status()


def main():
    if not TOKEN or not PRODUCTS_TABLE_ID or not RESULTS_TABLE_ID:
        raise RuntimeError("חסרים פרטי חיבור ל-Baserow")

    products = get_rows(PRODUCTS_TABLE_ID)
    existing_rows = get_rows(RESULTS_TABLE_ID)

    known_urls = {
        clean_url(row.get("קישור ישיר", ""))
        for row in existing_rows
        if row.get("קישור ישיר")
    }

    active_products = [
        p for p in products
        if p.get("שם המוצר")
    ]

    print(f"נמצאו {len(active_products)} מוצרים למעקב")
    print(f"נמצאו {len(known_urls)} קישורים שכבר נשמרו")

    new_count = 0

    for product in active_products:
        name = str(product.get("שם המוצר", "")).strip()
        extra = str(product.get("מילות חיפוש נוספות", "")).strip()

        query = f"{name} {extra}".strip()
        print(f"מחפש: {query}")

        try:
            results = search_web(query)
            print(f"נמצאו {len(results)} תוצאות")

            for result in results:
                link = clean_url(result["url"])

                if link in known_urls:
                    continue

                result["url"] = link

                try:
                    create_result(product, result)
                    known_urls.add(link)
                    new_count += 1
                    print(f"נשמרה תוצאה חדשה: {result['title']}")

                except Exception as error:
                    print(f"שגיאה בשמירת תוצאה: {error}")

            time.sleep(3)

        except Exception as error:
            print(f"שגיאה בחיפוש {name}: {error}")

    print(f"הסריקה הסתיימה. נשמרו {new_count} תוצאות חדשות.")


if __name__ == "__main__":
    main()
