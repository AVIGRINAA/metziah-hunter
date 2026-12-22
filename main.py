
import os
import time
import requests
from datetime import datetime, timezone
from urllib.parse import urlparse, parse_qs, unquote, urlencode, urlunparse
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
    "User-Agent": "Mozilla/5.0 MetziahHunter/2.0"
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
# ניקוי ונרמול כתובות
# ==========================================

def clean_url(url):
    if not url:
        return ""

    url = unquote(str(url).strip())

    if url.startswith("//"):
        url = "https:" + url

    parsed = urlparse(url)

    if "duckduckgo.com" in parsed.netloc:
        target = parse_qs(parsed.query).get("uddg", [])
        if target:
            url = unquote(target[0])
            parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        return ""

    # הסרת פרמטרים נפוצים למעקב
    tracking = (
        "utm_source", "utm_medium", "utm_campaign",
        "utm_term", "utm_content", "fbclid", "gclid"
    )

    query = [
        (key, value)
        for key, value in parse_qs(parsed.query, keep_blank_values=True).items()
        if key.lower() not in tracking
    ]

    query_string = urlencode(
        [(key, value) for key, values in query for value in values]
    )

    return urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower().removeprefix("www."),
        parsed.path.rstrip("/"),
        "",
        query_string,
        ""
    ))


# ==========================================
# בדיקת סטטוס מוצר
# ==========================================

def is_active(product):
    status = product.get("סטטוס", "")

    # Baserow עשוי להחזיר בחירה כאובייקט
    if isinstance(status, dict):
        status = status.get("value", "")

    return str(status).strip() == "פעיל"


# ==========================================
# חיפוש ב-DuckDuckGo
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
        timeout=40
    )

    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    page_text = soup.get_text(" ", strip=True).lower()

    if any(word in page_text for word in [
        "captcha",
        "automated requests",
        "unusual traffic",
        "anomaly"
    ]):
        raise RuntimeError(
            "DuckDuckGo כנראה חסם את הבקשה או הציג בדיקת CAPTCHA"
        )

    found = []

    # שני מבנים אפשריים של תוצאות DuckDuckGo
    links = soup.select(
        "a.result__a, a[data-testid='result-title-a']"
    )

    for link_element in links:
        title = link_element.get_text(" ", strip=True)
        link = clean_url(link_element.get("href", ""))

        if not title or not link:
            continue

        # חיפוש קטע הטקסט בתוך התוצאה
        result_container = link_element.find_parent(
            class_="result"
        )

        snippet = ""

        if result_container:
            snippet_element = result_container.select_one(
                ".result__snippet"
            )
            if snippet_element:
                snippet = snippet_element.get_text(
                    " ", strip=True
                )

        found.append({
            "title": title,
            "url": link,
            "snippet": snippet
        })

    # מניעת כפילויות בתוך אותה תשובת חיפוש
    unique = {}
    for item in found:
        unique[item["url"]] = item

    found = list(unique.values())

    print(f"מספר תוצאות שנמצאו: {len(found)}")

    if not found:
        page_title = soup.title.get_text(
            " ", strip=True
        ) if soup.title else "לא נמצא כותרת"

        print("אזהרה: מנוע החיפוש החזיר אפס תוצאות.")
        print(f"כותרת הדף שהתקבל: {page_title}")
        print(
            "תחילת תוכן הדף: "
            + soup.get_text(" ", strip=True)[:500]
        )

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
        "קטע מהטקסט": result["snippet"][:2000],
        "קישור ישיר": result["url"],
        "תאריך גילוי": datetime.now(
            timezone.utc
        ).isoformat()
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
    print("=" * 50)
    print("צייד המציאות - מתחיל סריקה")
    print("=" * 50)

    products = get_rows(PRODUCTS_ID)
    existing = get_rows(RESULTS_ID)

    print(f"סה״כ מוצרים בטבלת המעקב: {len(products)}")
    print(f"סה״כ תוצאות קיימות: {len(existing)}")

    # בניית רשימת קישורים שכבר נשמרו
    known = set()

    for row in existing:
        product_name = str(
            row.get("שם המוצר", "")
        ).strip().lower()

        link = clean_url(row.get("קישור ישיר", ""))

        if product_name and link:
            known.add((product_name, link))

    new_count = 0
    failed_count = 0
    searched_count = 0
    inactive_count = 0

    for product in products:

        name = str(
            product.get("שם המוצר", "")
        ).strip()

        extra = str(
            product.get("מילות חיפוש נוספות", "")
        ).strip()

        if not name:
            print("אזהרה: נמצא מוצר ללא שם. מדלג.")
            continue

        # סריקה רק של מוצרים פעילים
        if not is_active(product):
            inactive_count += 1
            print(f"מדלג על מוצר לא פעיל: {name}")
            continue

        # בניית שאילתת החיפוש
        query = f"{name} {extra}".strip()

        print("\n" + "-" * 50)
        print(f"מוצר: {name}")
        print(f"שאילתת חיפוש: {query}")

        try:
            results = search_web(query)
            searched_count += 1

        except Exception as error:
            failed_count += 1
            print(f"שגיאה בחיפוש המוצר {name}: {error}")
            time.sleep(4)
            continue

        saved_for_product = 0

        for result in results:
            link = clean_url(result["url"])

            if not link:
                continue

            key = (name.lower(), link)

            if key in known:
                continue

            result["url"] = link

            try:
                save_result(name, result)

                known.add(key)
                new_count += 1
                saved_for_product += 1

                print(f"נשמרה תוצאה: {result['title']}")

            except Exception as error:
                failed_count += 1
                print(f"שגיאה בשמירה ב-Baserow: {error}")

        print(
            f"סיכום {name}: "
            f"{len(results)} נמצאו, "
            f"{saved_for_product} נשמרו"
        )

        # השהיה בין מוצרים
        time.sleep(4)

    # ======================================
    # סיכום סופי
    # ======================================

    print("\n" + "=" * 50)
    print("הסריקה הסתיימה")
    print(f"מוצרים בטבלה: {len(products)}")
    print(f"מוצרים לא פעילים: {inactive_count}")
    print(f"מוצרים שנבדקו: {searched_count}")
    print(f"תוצאות חדשות שנשמרו: {new_count}")
    print(f"כמות שגיאות: {failed_count}")
    print("=" * 50)

    if failed_count > 0:
        raise RuntimeError(
            f"הסריקה הסתיימה עם {failed_count} שגיאות"
        )


if __name__ == "__main__":
    main()
