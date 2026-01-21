#!/usr/bin/env python3
"""
University of Arizona Class Scraper using Selenium
Scrapes course information from the UA class search system.
"""

import os
import re
import csv
import traceback
from typing import List, Dict, Optional
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import csv
import time
import re
from typing import List, Dict, Optional


class UAClassScraperSelenium:
    def __init__(self, headless: bool = True):
        """Initialize the Selenium-based scraper."""
        self.headless = headless
        self.driver = None

    def setup_driver(self):
        """Set up the Chrome driver."""
        print("Setting up Chrome driver...")
        chrome_options = Options()

        if self.headless:
            chrome_options.add_argument("--headless=new")

        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36")

        self.driver = webdriver.Chrome(options=chrome_options)
        # Reduced implicit wait to avoid long delays on optional elements
        self.driver.implicitly_wait(3) 
        self.wait = WebDriverWait(self.driver, 30)
        self.slow_wait = WebDriverWait(self.driver, 45)

    def extract_course_details(self, class_title: str) -> Optional[Dict]:
        try:
            # Debug: Save the details page HTML once
            if not os.path.exists("debug_details_page.html"):
                with open("debug_details_page.html", "w", encoding="utf-8") as f:
                    f.write(self.driver.page_source)
                print("    Saved debug_details_page.html")

            course_match = re.match(r'([A-Z]+)\s+(\d+[A-Z]*)', class_title)
            if not course_match:
                return None
            
            course_number = f"{course_match.group(1)} {course_match.group(2)}"
            
            title_match = re.search(r'-\s+(.+)$', class_title)
            title = title_match.group(1).strip() if title_match else class_title
            
            # Helper to quickly find optional text
            def get_text_safe(by, value):
                try:
                    el = self.driver.find_element(by, value)
                    return el.text.strip()
                except:
                    return None

            instructors = []
            try:
                instructor_rows = self.driver.find_elements(By.CSS_SELECTOR, "span[id^='MTG_INSTR']")
                for instr in instructor_rows:
                    name = instr.text.strip().rstrip(',')
                    if name and name != ' ':
                        instructors.append(name)
            except:
                pass
            instructor_str = ', '.join(instructors) if instructors else 'TBA'
            
            # Enrollment
            enrollment = 'N/A'
            try:
                # 1. Expand Class Availability section (where enrollment usually lives)
                # User indicated this is the correct section
                avail_toggle = self.driver.find_element(By.CSS_SELECTOR, "a[aria-controls='classAvailability']")
                is_expanded = avail_toggle.get_attribute("aria-expanded") == "true"
                
                if not is_expanded:
                    print("    Expanding Class Availability...")
                    self.driver.execute_script("arguments[0].click();", avail_toggle)
                    time.sleep(1)
                
                # 2. Extract enrollment data
                try:
                     # Structure is <dt>Enrollment Total</dt><dd>25</dd>
                     enrollment_elem = self.driver.find_element(By.XPATH, "//dt[contains(text(), 'Enrollment Total')]/following-sibling::dd")
                     enrollment = enrollment_elem.text.strip()
                     
                     # Optional: Get capacity too if needed (e.g. "25/30")
                     # capacity_elem = self.driver.find_element(By.XPATH, "//dt[contains(text(), 'Class Capacity')]/following-sibling::dd")
                     # capacity = capacity_elem.text.strip()
                     # enrollment = f"{enrollment}/{capacity}"
                except:
                    pass

            except Exception as e:
                print(f"    Warning: Could not get enrollment: {e}")
                pass

            meeting_time = 'N/A'
            meeting_location = 'N/A'
            
            try:
                time_elements = self.driver.find_elements(By.CSS_SELECTOR, "span[id^='MTG_SCHED']")
                if time_elements:
                    meeting_time = time_elements[0].text.strip()

                room_elements = self.driver.find_elements(By.CSS_SELECTOR, "span[id^='MTG_ROOM']")
                if room_elements:
                    meeting_location = room_elements[0].text.strip()
                
                if not meeting_location or meeting_location == ' ':
                    bldg_elements = self.driver.find_elements(By.CSS_SELECTOR, "span[id^='MTG_BLDG']")
                    if bldg_elements:
                        meeting_location = bldg_elements[0].text.strip()
            except Exception as e:
                print(f"    Warning: Could not extract meeting info: {e}")

            return {
                'course_number': course_number,
                'title': title,
                'instructor': instructor_str,
                'enrollment': enrollment,
                'meeting_time': meeting_time,
                'meeting_location': meeting_location
            }
        except Exception as e:
            print(f"    Error extracting details: {e}")
            return None

    def close(self):
        """Close the browser."""
        if self.driver:
            self.driver.quit()

    def navigate_to_search(self) -> bool:
        """Navigate to the class search page and select Main Campus."""
        try:
            print("Navigating to class search...")
            self.driver.get("https://studentcenter.arizona.edu/app/ui/public/search")

            # Wait for page to load
            time.sleep(3)

            # The page is an Angular app with links instead of radio buttons
            print("  Looking for Main Campus option...")

            # Find and click the "Main Campus" link
            try:
                main_campus_link = self.wait.until(
                    EC.element_to_be_clickable((By.XPATH, "//a[contains(., 'Main Campus')]"))
                )
                print("  Found Main Campus link")
                main_campus_link.click()
            except Exception as e:
                print(f"  Could not find Main Campus link: {e}")
                # Save page source for debugging
                with open('debug_page.html', 'w', encoding='utf-8') as f:
                    f.write(self.driver.page_source)
                return False

            # Wait for search criteria page to load - this can be slow
            print("  Waiting for search form to load (this may take a while)...")
            time.sleep(8)  # Give Angular time to fully initialize and render

            print("  Search form should be loaded")
            return True

        except Exception as e:
            print(f"Error navigating to search: {e}")
            import traceback
            traceback.print_exc()
            return False

    def search_classes(self, subject_code: str) -> List[Dict]:
        """Search for classes by subject code."""
        print(f"Searching for {subject_code} classes...")

        try:
            # Find the subject dropdown (it's a SELECT element, not input!)
            print("  Looking for subject dropdown...")
            subject_select_elem = self.wait.until(
                EC.presence_of_element_located((By.ID, "SSR_CLSRCH_WRK_SUBJECT_SRCH$0"))
            )

            # Use Select to interact with the dropdown
            subject_select = Select(subject_select_elem)

            # Select by value (the subject code)
            print(f"  Selecting subject: {subject_code}")
            time.sleep(1)
            subject_select.select_by_value(subject_code)
            time.sleep(0.5)

            # Set search type to "T" (less than or equal to) and catalog number to 300
            print("  Setting catalog number filter <= 300...")
            try:
                # Select search type dropdown
                search_type_elem = self.driver.find_element(By.ID, "SSR_CLSRCH_WRK_SSR_EXACT_MATCH1$2")
                search_type_select = Select(search_type_elem)
                search_type_select.select_by_value("T")  # T = less than or equal to
                time.sleep(0.3)

                # Enter catalog number 300
                catalog_input = self.driver.find_element(By.ID, "SSR_CLSRCH_WRK_CATALOG_NBR$2")
                catalog_input.clear()
                catalog_input.send_keys("300")
                time.sleep(0.5)
                print("  Filter set: catalog number <= 300")
            except Exception as e:
                print(f"  Warning: Could not set catalog filter: {e}")

            # Click the search button
            search_button = None
            button_selectors = [
                (By.ID, "CLASS_SRCH_WRK2_SSR_PB_CLASS_SRCH"),
                (By.CSS_SELECTOR, "button[id*='PB_CLASS_SRCH']"),
                (By.XPATH, "//button[contains(., 'Search')]"),
            ]

            for by, selector in button_selectors:
                try:
                    search_button = self.driver.find_element(by, selector)
                    print(f"  Found search button with: {selector}")
                    break
                except NoSuchElementException:
                    continue

            if not search_button:
                print("  Could not find search button")
                return []

            search_button.click()

            # Wait for results to load - this can be slow
            print("  Waiting for search results (this may take 10-15 seconds)...")
            time.sleep(12)  # Increased wait time for slow site

            # Check if we got results - Bootstrap card structure
            try:
                # Look for Bootstrap cards (new structure)
                class_cards = self.driver.find_elements(By.CSS_SELECTOR, "div.card.mb-4")

                if not class_cards:
                    print(f"  No classes found for {subject_code}")
                    # Save page for debugging
                    with open(f'debug_results_{subject_code}.html', 'w', encoding='utf-8') as f:
                        f.write(self.driver.page_source)
                    return []

                print(f"  Found {len(class_cards)} courses, extracting section details...")
                classes = self.extract_class_info(class_cards)
                print(f"  Extracted {len(classes)} class sections")
                return classes

            except Exception as e:
                print(f"  Error processing results: {e}")
                import traceback
                traceback.print_exc()
                return []

        except Exception as e:
            print(f"Error searching for {subject_code}: {e}")
            import traceback
            traceback.print_exc()
            return []

    def extract_class_info(self, class_rows_placeholder: List) -> List[Dict]:
        """
        Extract class information by navigating into each result.
        Re-finds elements to avoid StaleElementReferenceException.
        """
        classes = []
        
        # We need to re-find the list every time because going back/forth destroys the DOM elements
        # So we just loop by index
        num_cards = len(class_rows_placeholder)
        print(f"  Processing {num_cards} cards...")

        for i in range(num_cards):
            try:
                # 1. Re-find the card list to ensure freshness
                current_cards = self.wait.until(
                    EC.presence_of_all_elements_located((By.CSS_SELECTOR, "div.card.mb-4"))
                )
                
                if i >= len(current_cards):
                    print(f"    Warning: Index {i} out of range (found {len(current_cards)} cards). Skipping.")
                    continue

                card = current_cards[i]
                
                # Scroll to element to ensure it's clickable
                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", card)
                time.sleep(0.5)

                try:
                    # 2. Get Title from Header
                    # Title is in: div.card-header > h3 > button > div > div > span
                    header_span = card.find_element(By.CSS_SELECTOR, "div.card-header button span")
                    class_title = header_span.get_attribute("textContent").strip()
                    
                    # Parse to check if we should skip (catalog number filter)
                    course_match = re.match(r'([A-Z]+)\s+(\d+[A-Z]*)', class_title)
                    if course_match:
                        catalog_number = course_match.group(2)
                        numeric_match = re.match(r'(\d+)', catalog_number)
                        if numeric_match and int(numeric_match.group(1)) >= 300:
                            print(f"    Skipping {class_title} (>= 300)")
                            continue
                    
                    # 3. Find 'Class Details' button to click
                    # Use CSS selector for the specific button class style
                    try:
                        # Try finding the specific secondary button in the card
                        details_btn = card.find_element(By.CSS_SELECTOR, "a.btn.btn-secondary")
                    except:
                        # Fallback to text matching via xpath if class fails (unlikely)
                        details_btn = card.find_element(By.XPATH, ".//a[contains(text(), 'Class Details')]")
                    
                    print(f"    Clicking details for {class_title}...")
                    
                    # Click with JS to avoid interception
                    self.driver.execute_script("arguments[0].click();", details_btn)
                    
                    # 4. Wait for Details Page
                    # Wait for the "Return to Class Search" button to appear, which confirms page load
                    self.wait.until(
                        EC.presence_of_element_located((By.ID, "CLASS_SRCH_WRK2_SSR_PB_BACK"))
                    )
                    time.sleep(1) # Extra buffer

                    # 5. Extract Data
                    course_data = self.extract_course_details(class_title)
                    if course_data:
                        classes.append(course_data)
                        print(f"      Got: {course_data.get('course_number', 'Unknown')} - Enrl: {course_data.get('enrollment', 'N/A')}")
                        
                    # 6. Go Back
                    # We are already sure the button exists
                    back_button = self.driver.find_element(By.ID, "CLASS_SRCH_WRK2_SSR_PB_BACK")
                    back_button.click()
                    
                    # 7. Wait for Results to Reload
                    self.wait.until(
                        EC.presence_of_element_located((By.ID, "CLASS_SRCH_WRK2_SSR_PB_MODIFY"))
                    )
                    time.sleep(1) # Let the list re-render

                except Exception as e:
                    print(f"    Error processing card {i}: {e}")
                    # Try to recover: check if we are on details page and need to go back
                    try:
                        if len(self.driver.find_elements(By.ID, "CLASS_SRCH_WRK2_SSR_PB_BACK")) > 0:
                            print("    Attempting recovery: Clicking Back...")
                            self.driver.find_element(By.ID, "CLASS_SRCH_WRK2_SSR_PB_BACK").click()
                            time.sleep(3)
                    except:
                        pass
                    continue
                    
            except Exception as e:
                print(f"    Critical error on index {i}: {e}")
                continue

        return classes



    def scrape_all_classes(self, subject_codes: List[str], output_file: str = 'ua_classes.csv'):
        """Scrape all classes for given subject codes and export to CSV."""
        self.setup_driver()

        try:
            if not self.navigate_to_search():
                print("Failed to navigate to search page. Exiting.")
                return

            all_courses = []

            for i, subject_code in enumerate(subject_codes):
                print(f"\nProcessing {subject_code} ({i+1}/{len(subject_codes)})...")

                classes = self.search_classes(subject_code)
                all_courses.extend(classes)

                # Be polite to the server
                time.sleep(1)

            # Write to CSV
            if all_courses:
                print(f"\n\nWriting {len(all_courses)} courses to {output_file}...")
                with open(output_file, 'w', newline='', encoding='utf-8') as f:
                    fieldnames = ['course_number', 'title', 'instructor', 'enrollment', 'meeting_time', 'meeting_location']
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(all_courses)
                print(f"Done! Data saved to {output_file}")
            else:
                print("No courses found to export.")

        finally:
            self.close()


def main():
    # Load subject codes
    print("Loading subject codes...")
    with open('CourseCodes.txt', 'r') as f:
        content = f.read().strip()
        subject_codes = [code.strip() for code in content.split(',')]

    print(f"Loaded {len(subject_codes)} subject codes")

    # Create scraper and run
    scraper = UAClassScraperSelenium(headless=True)
    scraper.scrape_all_classes(subject_codes[:5], output_file='ua_classes.csv')  # Test with first 5


if __name__ == '__main__':
    main()
