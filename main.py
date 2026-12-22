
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

HEADERS = {
    "Authorization": f"Token {TOKEN}",
    "Content-Type": "application/json"
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


def get_rows(table_id):
    url = f"{API}/api/database/rows/table/{table_id}/"
    rows = []

    while url:
        response = SESSION.get(
            url,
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

    page_text = soup.get_text(" ", strip=True).lower()
    if "captcha" in page_text or "automated requests" in page_text:
        raise RuntimeError("DuckDuckGo חסם את החיפוש או הציג CAPTCHA")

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

    if not found:
        print("אזהרה: מנוע החיפוש לא החזיר תוצאות.")
        print("כותרת הדף:", soup.title.get_text(strip=True) if soup.title else "אין כותרת")
        print("תחילת תגובת האתר:", response.text[:300])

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

    response = SESSION.post(
        url,
        params={"user_field_names": "true"},
        json=row,
        timeout=30
    )

    if not response.ok:
        raise RuntimeError(
            f"Baserow HTTP {response.status_code}: {response.text[:1000]}"
        )

    return response.json()


def main():
    print("מתחיל סריקה...", flush=True)

    products = get_rows(PRODUCTS_ID)
    existing = get_rows(RESULTS_ID)

    known = {
        (
            str(row.get("שם המוצר", "")).strip().lower(),
            clean_url(row.get("קישור ישיר", ""))
        )
        for row in existing
        if row.get("קישור ישיר")
    }

    new_count = 0
    failed_count = 0
    search_count = 0

    print(f"נמצאו {len(products)} מוצרים למעקב")
    print(f"נמצאו {len(existing)} תוצאות קיימות")

    for product in products:
        name = str(product.get("שם המוצר", "")).strip()
        extra = str(product.get("מילות חיפוש נוס        print(f"\nמחפש: {query}", flush=True)

        try:
            results = search_web(query)
            search_count += 1
            print(f"מנוע החיפוש החזיר {len(results)} תוצאות")

            saved_for_product = 0

            for result in results:
                link = clean_url(result["url"])
                key = (name.lower(), link)

                if key in known:
                    continue

                result["url"] = link

                try:
                    save_result(name, result)
                    known.add(key)
                    new_count += 1
                    saved_for_product += 1
                    print(f"נשמרה מודעה: {result['title']}")

                except Exception as error:
                    failed_count += 1
                    print(f"שגיאה בשמירת מודעה: {error}")

            print(f"נשמרו {saved_for_product} מודעות חדשות עבור {name}")

        except Exception as error:
            failed_count += 1
            print(f"שגיאה בחיפוש {name}: {error}")

        time.sleep(3)

    print("\n========== סיכום סריקה ==========")
    print(f"מוצרים שנבדקו: {search_count}")
    print(f"תוצאות חדשות שנשמרו: {new_count}")
    print(f"כשלונות: {failed_count}")
    print("הסריקה הסתיימה.")

    if failed_count:
        raise RuntimeError(f"הסריקה הסתיימה עם {failed_count} שגיאות")


if __name__ == "__main__":
    main()
