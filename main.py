import os
import requests
import sys

BASEROW_URL = "https://api.baserow.io"
BASEROW_TOKEN = os.getenv("BASEROW_TOKEN")

PRODUCTS_TABLE_ID = os.getenv("PRODUCTS_TABLE_ID")
RESULTS_TABLE_ID = os.getenv("RESULTS_TABLE_ID")

def get_rows(table_id):
    url = f"{BASEROW_URL}/api/database/rows/table/{table_id}/"
    headers = {
        "Authorization": f"Token {BASEROW_TOKEN}"
    }

    response = requests.get(
        url,
        headers=headers,
        params={"user_field_names": "true", "size": 200}
    )
    response.raise_for_status()
    return response.json().get("results", [])

def main():
    if not BASEROW_TOKEN:
        raise RuntimeError("Missing BASEROW_TOKEN")

    if not PRODUCTS_TABLE_ID or not RESULTS_TABLE_ID:
        raise RuntimeError("Missing table IDs")

    products = get_rows(PRODUCTS_TABLE_ID)

    active_products = [
        p for p in products
        if str(p.get("סטטוס פעיל/לא פעיל", "")).lower()
        not in ("לא פעיל", "false", "0", "")
    ]

    print(f"נמצאו {len(active_products)} מוצרים פעילים")

    for product in active_products:
        name = product.get("שם המוצר", "")
        extra = product.get("מילות חיפוש נוספות", "")
        print(f"מיועד לחיפוש: {name} {extra}")

    print("בדיקת החיבור הסתיימה.")

if __name__ == "__main__":
    main()
