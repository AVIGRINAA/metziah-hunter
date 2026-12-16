
import os
import time
import requests
from datetime import date
from urllib.parse import urlparse, parse_qs, unquote
from bs4 import BeautifulSoup

API = "https://api.baserow.io"
TOKEN = os.environ["BASEROW_TOKEN"]
PRODUCTS_ID = os.environ["PRODUCTS_TABLE_ID"]
RESULTS_ID = os.environ["RESULTS_TABLE_ID"]

headers = {
    "Authorization": f"Token {TOKEN}",
    "Content-Type": "application/json"
}


def get_rows(table_id):
    url = f"{API}/api/database/rows/table/{table_id}/"
    rows = []

    while url:
        response = requests.get(
            url,
            headers=headers,
            params={"user_field_names": "true", "size": 200},
            timeout=30
        )
        response.raise_for_status()
        data = response.json()
        rows.extend(data["results"])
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
    response = requests.get(
        "https://html.duckduckgo.com/html/",
        params={"q": query},
        headers={"User-Agent": "Mozilla/5.0"},
        timeout=30
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    found = []

    for item in soup.select(".result"):
        title_element = item.select_one(".result__a")
        snippet_element = item.select_one(".result__snippet")

        if not title_element:
            continue

        title = title_element.get_text(" ", strip=True)
        link = clean_url(title_element.get("href", ""))

        if not link.startswith("http"):
            continue

        snippet = ""
        if snippet_element:
            snippet = snippet_element.get_text(" ", strip=True)

        found.append({
            "title": title,
            "url": link,
            "snippet": snippet
        })

    return found


def save_result(product_name, result):
    domain = urlparse(result["url"]).netloc.replace("www.", "")

    row = {
        "כותרת המודעה": result["title"],
        "שם המוצר": product_name,
        "שם האתר": domain,
        "קטע מהטקסט": result["snippet"],
        "קישור ישיר": result["url"],
        "תאריך גילוי": date.today().isoformat()
    }

    url = f"{API}/api/database/rows/table/{RESULTS_ID}/"

    response = requests.post(
        url,
        headers=headers,
        params={"user_field_names": "true"},
        json=row,
        timeout=30
    )
    response.raise_for_status()


def main():
    products = get_rows(PRODUCTS_ID)
    existing = get_rows(RESULTS_ID)

    known = {
        clean_url(row.get("קישור ישיר", ""))
        for row in existing
        if row.get("קישור ישיר")
    }

    new_count = 0

    print(f"נמצאו {len(products)} מוצרים")

    for product in products:
        name = str(product.get("שם המוצר", "")).strip()
        extra = str(product.get("מילות חיפוש נוספות", "")).strip()

        if not name:
            continue

        query = f"{name} {extra}".strip()
        print(f"מחפש: {query}")

        try:
            results = search_web(query)

            for result in results:
                link = clean_url(result["url"])

                if link in known:
                    continue

                result["url"] = link
                save_result(name, result)
                known.add(link)
                new_count += 1

            print(f"נמצאו {len(results)} תוצאות")
        except Exception as error:
            print(f"שגיאה בחיפוש {name}: {error}")

        time.sleep(3)

    print(f"הסריקה הסתיימה. נשמרו {new_count} תוצאות חדשות.")


if __name__ == "__main__":
    main()
