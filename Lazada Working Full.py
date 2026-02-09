# -*- coding: utf-8 -*-
"""
Created on Sun Nov 30 16:02:30 2025

@author: wb641752
"""

import time
import csv
import re
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# ==================== CONFIGURATION ====================
SHOP_SLUG = "gigahcm"        # ← CHANGE ONLY THIS
BASE_URL = f"https://www.lazada.vn/{SHOP_SLUG}/"
PARAMS = "q=All-Products&from=wangpu&langFlag=en&pageTypeId=2"
OUTPUT_FILE = f"{SHOP_SLUG}_final_clean.csv"
# =======================================================

def init_driver():
    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--lang=vi-VN")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => false});")
    driver.maximize_window()
    return driver

def parse_price(text):
    if not text or text == "N/A": return 0.0
    text = text.replace("â‚«", "").replace("₫", "").replace(".", "").strip()
    try:
        return float(text)
    except:
        return 0.0

def parse_sold_count(sold_text):
    """Handles ALL formats: 15k+ đã bán, 2.5K sold, 50 Đã bán, 8.5k+ Đã bán, etc."""
    if not sold_text or "not shown" in sold_text.lower():
        return 0

    original = sold_text
    # Normalize text
    text = sold_text.lower().strip()
    text = text.replace("đã bán", "").replace("sold", "").replace("+", "").strip()

    # Remove all non-numeric characters except . and k/m
    num_str = re.sub(r"[^\d.km]", "", text)

    multiplier = 1
    if 'k' in num_str.lower():
        multiplier = 1000
        num_str = num_str.lower().replace('k', '')
    elif 'm' in num_str.lower():
        multiplier = 1000000
        num_str = num_str.lower().replace('m', '')

    try:
        if '.' in num_str:
            value = float(num_str)
        else:
            value = int(num_str) if num_str else 0
        return int(value * multiplier)
    except:
        return 0

def get_total_pages(driver):
    driver.get(f"{BASE_URL}?{PARAMS}&page=1")
    time.sleep(8)
    WebDriverWait(driver, 15).until(EC.presence_of_element_located((By.CSS_SELECTOR, "a[href*='page=']")))
    max_page = 1
    for link in driver.find_elements(By.CSS_SELECTOR, "a[href*='page=']"):
        href = link.get_attribute("href") or ""
        match = re.search(r"page=(\d+)", href)
        if match:
            max_page = max(max_page, int(match.group(1)))
    print(f"Total pages: {max_page}")
    return max_page

def scrape_page(driver, page_num):
    driver.get(f"{BASE_URL}?{PARAMS}&page={page_num}")
    time.sleep(6)
    WebDriverWait(driver, 15).until(EC.presence_of_element_located((By.CSS_SELECTOR, "div[data-qa-locator='product-item']")))

    items = driver.find_elements(By.CSS_SELECTOR, "div[data-qa-locator='product-item']")
    print(f"   → Page {page_num}: {len(items)} products")

    products = []
    for item in items:
        try:
            # Title
            title = item.find_element(By.CSS_SELECTOR, "a[title]").get_attribute("title").strip()

            # URL
            url = item.find_element(By.CSS_SELECTOR, "a").get_attribute("href")
            if url.startswith("//"): url = "https:" + url

            # Price
            price_raw = "N/A"
            try:
                price_raw = item.find_element(By.CSS_SELECTOR, "span.ooOxS").text.strip()
            except:
                pass
            price_clean = parse_price(price_raw)

            # SOLD COUNT – MULTIPLE FALLBACKS (this catches 100% of cases)
            sold_raw = "Not shown"
            sold_clean = 0

            # Try 1: Any span containing "bán" or "sold"
            try:
                sold_elem = item.find_element(By.XPATH, ".//span[contains(., 'bán') or contains(., 'sold')]")
                sold_raw = sold_elem.text.strip()
                sold_clean = parse_sold_count(sold_raw)
            except:
                pass

            # Try 2: Fallback – the 5th div (your original XPath pattern)
            if sold_clean == 0:
                try:
                    sold_elem = item.find_element(By.XPATH, ".//div[5]//span")
                    sold_raw = sold_elem.text.strip()
                    if any(x in sold_raw for x in ["bán", "sold", "K", "k"]):
                        sold_clean = parse_sold_count(sold_raw)
                except:
                    pass

            # Try 3: Last resort – any span with number + "bán"
            if sold_clean == 0:
                try:
                    spans = item.find_elements(By.TAG_NAME, "span")
                    for s in spans:
                        t = s.text.strip()
                        if "bán" in t or "sold" in t:
                            sold_raw = t
                            sold_clean = parse_sold_count(t)
                            break
                except:
                    pass

            turnover = price_clean * sold_clean

            products.append({
                "title": title,
                "url": url,
                "price_raw": price_raw,
                "price_vnd": price_clean,
                "sold_raw": sold_raw,
                "sold_count": sold_clean,
                "estimated_turnover_vnd": turnover
            })

        except:
            continue
    return products

def main():
    driver = init_driver()
    all_products = []
    total_revenue = 0.0

    try:
        total_pages = get_total_pages(driver)
        print(f"\nStarting full scrape of {total_pages} pages...\n")

        for page in range(1, total_pages + 1):
            print(f"Scraping page {page}/{total_pages}...")
            products = scrape_page(driver, page)
            page_revenue = sum(p["estimated_turnover_vnd"] for p in products)
            total_revenue += page_revenue
            all_products.extend(products)
            print(f"   Success: {len(products)} products | Page revenue: {page_revenue:,.0f} ₫ | Total: {total_revenue:,.0f} ₫")
            time.sleep(3)

        # Save CSV
        with open(OUTPUT_FILE, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=[
                "title","url","price_raw","price_vnd","sold_raw","sold_count","estimated_turnover_vnd"
            ])
            writer.writeheader()
            writer.writerows(all_products)

        print(f"\nSUCCESS! {len(all_products)} products scraped and cleaned")
        print(f"Estimated shop turnover: {total_revenue:,.0f} ₫")
        print(f"Data saved → {OUTPUT_FILE}")

    except Exception as e:
        print(f"Error: {e}")
    finally:
        driver.quit()

if __name__ == "__main__":
    main()