
import os
import time
import requests
from datetime import date
from urllib.parse import urlparse, parse_qs, unquote
from bs4 import BeautifulSoup

# ==========================================
# הגדרות
# ==========================================

API = "https://api.baserow.io"
TOKEN = os.environ["BASEROW_TOKEN"]
PRODUCTS_ID = os.environ["PRODUCTS_TABLE_ID"]
RESULTS_ID = os.environ["RESULTS_TABLE_ID"]

HEADERS = {
    "Authorization": f"Token {TOKEN}",
    "Content-Type": "application/json",
    "User-Agent": "MetziahHunter/1.0"
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

# ==========================================
# קריאת נתונים מ-Baserow
# ==========================================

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

        rows.extend(data.get("results", []))
        url = data.get("next")

    return rows


# ==========================================
# ניקוי כתובות אינטרנט
# ==========================================

def clean_url(url):
    if not url:
        return ""

    parsed = urlparse(url)

    if "duckduckgo.com" in parsed.netloc:
        target = parse_qs(parsed.query).get("uddg", [])

        if target:
            url = unquote(target[0])

    return url.split("#")[0].rstrip("/")


# ==========================================
# חיפוש באינטרנט
# ==========================================

def search_web(query):
    response = requests.get(
        "https://html.duckduckgo.com/html/",
        params={"q": query},
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
            )
        },
        timeout=30
    )

    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    page_text = soup.get_text(" ", strip=True).lower()

    if "captcha" in page_text or "automated requests" in page_text:
        raise RuntimeError("DuckDuckGo חסם את החיפוש")

    found = []

    for item in soup.select(".result"):
        title_element = item.select_one(".result__a")
        snippet_element = item.select_one(".result__snippet")

        if not title_element:
            continue

        title = title_element.get_text(" ", strip=True)
        link = clean_url(title_element.get("href", ""))

        if not link.startswith(("http://", "https://")):
            continue

        snippet = ""

        if snippet_element:
            snippet = snippet_element.get_text(" ", strip=True)

        found.append({
            "title": title,
            "url": link,
            "snippet": snippet
        })

    print(f"מנוע החיפוש החזיר {len(found)} תוצאות")

    return found


# ==========================================
# שמירת תוצאה ב-Baserow
# ==========================================

def save_result(product_name, result):
    domain = urlparse(result["url"]).netloc.lower()
    domain = domain.removeprefix("www.")

    row = {
        "כותרת המודעה": result["title"][:255],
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
            f"Baserow HTTP {response.status_code}: "
            f"{response.text[:1000]}"
        )

    return response.json()


# ==========================================
# מנגנון הסריקה
# ==========================================

def main():
    print("=" * 45)
    print("צייד המציאות - מתחיל סריקה")
    print("=" * 45)

    products = get_rows(PRODUCTS_ID)
    existing = get_rows(RESULTS_ID)

    known = set()

    for row in existing:
        product_name = str(
            row.get("שם המוצר", "")
        ).strip().lower()

        link = clean_url(row.get("קישור ישיר", ""))

        if product_name and link:
            known.add((product_name, link))

    print(f"מוצרים למעקב: {len(products)}")
    print(f"תוצאות קיימות: {len(existing)}")

    new_count = 0
    failed_count = 0
    searched_count = 0

    for product in products:

        name = str(
            product.get("שם המוצר", "")
        ).strip()

        extra = str(
            product.get("מילות חיפוש נוסextra}".strip()

        print("\n" + "-" * 40)
        print(f"מחפש מוצר: {query}")

        try:
            results = search_web(query)
            searched_count += 1

        except Exception as error:
            failed_count += 1
            print(f"שגיאת חיפוש: {error}")
            time.sleep(3)
            continue

        saved_for_product = 0

        for result in results:

            link = clean_url(result["url"])
            key = (name.lower(), link)

            if not link or key in known:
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

        print(
            f"סיכום {name}: "
            f"{len(results)} נמצאו, "
            f"{saved_for_product} נשמרו"
        )

        time.sleep(3)

    # ======================================
    # סיכום סופי
    # ======================================

    print("\n" + "=" * 45)
    print("הסריקה הסתיימה")
    print(f"מוצרים שנבדקו: {searched_count}")
    print(f"תוצאות חדשות שנשמרו: {new_count}")
    print(f"כמות שגיאות: {failed_count}")
    print("=" * 45)

    if failed_count > 0:
        raise RuntimeError(
            f"הסריקה הסתיימה עם {failed_count} שגיאות"
        )


if __name__ == "__main__":
    main()
