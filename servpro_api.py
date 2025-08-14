"""
SERVPRO API automation script - REST API endpoint for form filling
"""

from flask import Flask, request, jsonify, render_template_string
from flask_restx import Api, Resource, fields
import json
import time
import os
import tempfile
import shutil
import zipfile
import requests
import datetime
import uuid
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException, NoAlertPresentException
from selenium.webdriver.support.ui import Select
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
import threading
import traceback
import psutil
import subprocess

# Import all the form filling functions from the original script
from servpro_login import (
    setup_driver, fill_job_creation_form, get_chrome_version, download_chromedriver,
    fill_text_field, fill_dropdown_field, fill_checkbox_field, fill_telerik_text_field,
    fill_telerik_dropdown_field, fill_telerik_date_field, fill_telerik_dropdown_tree_field,
    fill_telerik_masked_phone_field, fill_date_field, fill_general_information,
    fill_customer_information, fill_individual_customer_fields, fill_company_customer_fields,
    fill_job_address_information, fill_individual_job_address_fields, fill_company_job_address_fields,
    fill_internal_participants, fill_external_participants, fill_policy_information,
    fill_division_services, fill_payment_services, fill_loss_description_section
)

app = Flask(__name__)

# Define the welcome route BEFORE Flask-RESTX API initialization
@app.route('/')
def welcome():
    """Welcome page for the root URL"""
    return jsonify({
        "message": "Welcome to SERVPRO Automation API",
        "version": "1.0",
        "status": "running",
        "endpoints": {
            "health_check": "GET /health",
            "fill_form": "POST /fill-form (send JSON data)",
            "documentation": "GET /docs/"
        },
        "usage": "Send JSON data to /fill-form endpoint to automate SERVPRO form filling",
        "browser_mode": "Runs in headless mode by default. Add ?visible=true to show browser window for debugging"
    })

# Initialize Flask-RESTX API after the welcome route
api = Api(
    app, 
    version='1.0', 
    title='SERVPRO Automation API',
    description='REST API for automating SERVPRO job creation form filling',
    doc='/docs/'
)

# Define API models for documentation
general_info_model = api.model('GeneralInformation', {
    'receivedBy': fields.String(description='Who received the job'),
    'jobName': fields.String(description='Job name'),
    'reportedBy': fields.String(description='Who reported the job'),
    'referredBy': fields.String(description='Who referred the job'),
    'jobSize': fields.String(description='Size of the job'),
    'officeName': fields.String(description='Office name (REQUIRED)', required=True),
    'dateOfLoss': fields.String(description='Date of loss (MM/DD/YYYY)'),
    'lossCategory': fields.String(description='Category of loss (REQUIRED)', required=True),
    'environmentalCode': fields.String(description='Environmental code'),
    'priority': fields.String(description='Priority level'),
    'lossType': fields.String(description='Type of loss'),
    'secondaryLossType': fields.String(description='Secondary loss type'),
    'sourceOfLoss': fields.String(description='Source of the loss')
})

phone_model = api.model('PhoneNumber', {
    'number': fields.String(description='Phone number with country code', required=True),
    'extension': fields.String(description='Phone extension'),
    'type': fields.String(description='Phone type')
})

login_model = api.model('LoginCredentials', {
    'username': fields.String(description='SERVPRO login username', required=True),
    'password': fields.String(description='SERVPRO login password', required=True),
    'company_id': fields.String(description='SERVPRO company ID', required=True),
    'login_url': fields.String(description='SERVPRO login URL', required=True, default='https://servpro.ngsapps.net/Enterprise/Module/User/Login.aspx')
})

customer_info_model = api.model('CustomerInformation', {
    'customerType': fields.String(required=True, description='Customer type (REQUIRED)', enum=['Individual', 'Company']),
    'isSameAsJobAddress': fields.Boolean(description='Same as job address'),
    'title': fields.String(description='Customer title (Individual only)'),
    'firstName': fields.String(description='First name (Individual only - REQUIRED)', required=True),
    'lastName': fields.String(description='Last name (Individual only - REQUIRED)', required=True),
    'email': fields.String(description='Email address'),
    'address': fields.String(description='Address (REQUIRED)', required=True),
    'zipCode': fields.String(description='ZIP code (REQUIRED)', required=True),
    'city': fields.String(description='City (REQUIRED)', required=True),
    'countyRegion': fields.String(description='County/Region'),
    'country': fields.String(description='Country (REQUIRED)', required=True),
    'stateProvince': fields.String(description='State/Province (REQUIRED)', required=True),
    'mainPhoneNumber': fields.Nested(phone_model, description='Main phone number (REQUIRED)', required=True),
    'companyName': fields.String(description='Company name (Company only - REQUIRED when customerType is Company)'),
    'companyEmail': fields.String(description='Company email (Company only)')
})

job_address_model = api.model('JobAddressInformation', {
    'customerType': fields.String(required=True, description='Customer type', enum=['Individual', 'Company']),
    'isSameAsCustomerAddress': fields.Boolean(description='Same as customer address'),
    'firstName': fields.String(description='First name (Individual only)'),
    'lastName': fields.String(description='Last name (Individual only)'),
    'address': fields.String(description='Job site address'),
    'zipCode': fields.String(description='ZIP code'),
    'city': fields.String(description='City'),
    'countyRegion': fields.String(description='County/Region'),
    'country': fields.String(description='Country'),
    'stateProvince': fields.String(description='State/Province'),
    'mainPhoneNumber': fields.Nested(phone_model, description='Main phone number')
})

# JSON body model for Swagger documentation (not used for input display)
form_data_model = api.model('FormData', {
    'login': fields.Nested(login_model, required=True, description='SERVPRO login credentials'),
    'generalInformation': fields.Nested(general_info_model, required=True, description='General job information'),
    'customerInformation': fields.Nested(customer_info_model, required=True, description='Customer details'),
    'jobAddressInformation': fields.Nested(job_address_model, description='Job site address information'),
    'internalParticipants': fields.Raw(description='Internal team participants'),
    'externalParticipants': fields.Raw(description='External participants and contacts'),
    'policyInformation': fields.Raw(description='Insurance policy information'),
    'division': fields.Raw(description='Services and divisions (at least one must be selected)'),
    'paymentServices': fields.Raw(description='Payment and billing information'),
    'lossDescriptionSection': fields.Raw(description='Loss description and affected rooms')
})

success_response_model = api.model('SuccessResponse', {
    'success': fields.Boolean(description='Operation success status'),
    'message': fields.String(description='Success message'),
    'customer_type': fields.String(description='Customer type processed'),
    'job_name': fields.String(description='Job name processed'),
    'job_number': fields.String(description='SERVPRO job number from slideboard'),
    'job_id': fields.String(description='SERVPRO job ID from slideboard'),
    'webhook_sent': fields.Boolean(description='Whether webhook notification was sent successfully'),
    'original_input': fields.Raw(description='Original JSON input data that was submitted')
})

error_response_model = api.model('ErrorResponse', {
    'success': fields.Boolean(description='Operation success status'),
    'error': fields.String(description='Error message')
})

health_response_model = api.model('HealthResponse', {
    'status': fields.String(description='API health status'),
    'message': fields.String(description='Health status message')
})

class ServproAutomation:
    def __init__(self, headless=False, submit_form=True, os_type="linux"):
        self.driver = None
        self.wait = None
        self.headless = headless
        self.submit_form = submit_form
        self.forced_os_type = os_type.lower()
        
        
    def setup_browser(self):
        """Initialize the browser with enhanced Chrome driver conflict resolution"""
        try:
            import platform
            
            # Use forced OS type if specified, otherwise detect automatically
            actual_os = platform.system()
            if self.forced_os_type == "linux":
                os_type = "Linux"
            elif self.forced_os_type == "mac":
                os_type = "Darwin"
            elif self.forced_os_type == "windows":
                os_type = "Windows"
            else:
                os_type = actual_os  # Fallback to actual OS
            
            print(f"Actual OS: {actual_os}")
            print(f"Using OS configuration: {os_type} (forced: {self.forced_os_type})")

            # Clean up any existing Chrome processes first
            if os_type == "Linux":
                self._cleanup_chrome_processes()

            # Define chromedriver path based on OS type
            chromedriver_filename = "chromedriver.exe" if os_type == "Windows" else "chromedriver"
            download_dir = os.path.join(os.getcwd(), "chromedriver_download")
            driver_path = None

            if os.path.exists(download_dir):
                for root, dirs, files in os.walk(download_dir):
                    for file in files:
                        if file == chromedriver_filename:
                            driver_path = os.path.join(root, file)
                            break
                    if driver_path:
                        break

            if not driver_path:
                if os_type == "Windows":
                    driver_path = "chromedriver.exe"
                elif os_type == "Darwin":  # macOS
                    driver_path = "/usr/local/bin/chromedriver"  # Common macOS path
                else:  # Linux
                    driver_path = "/usr/bin/chromedriver"

            print(f"Using ChromeDriver path: {driver_path}")

            # Try multiple fallback strategies based on OS type
            if os_type == "Linux":
                strategies = [
                    ("with user data directory", self._try_chrome_with_user_data),
                    ("without user data directory", self._try_chrome_without_user_data),
                    ("minimal options", self._try_chrome_minimal)
                ]
                
                for strategy_name, strategy_func in strategies:
                    print(f"🔄 Trying Chrome setup {strategy_name}...")
                    try:
                        self.driver = strategy_func(driver_path)
                        if self.driver:
                            self.wait = WebDriverWait(self.driver, 10)
                            print(f"✅ Chrome setup successful using {strategy_name}")
                            self._apply_stealth_measures()
                            return True
                    except Exception as e:
                        print(f"❌ Strategy '{strategy_name}' failed: {e}")
                        continue
                
                # Try webdriver-manager as final fallback for Linux
                print("🔄 Trying ChromeDriverManager fallback for Linux...")
                try:
                    from webdriver_manager.chrome import ChromeDriverManager
                    chrome_options = Options()
                    self._add_basic_chrome_options(chrome_options)
                    service = Service(ChromeDriverManager().install())
                    self.driver = webdriver.Chrome(service=service, options=chrome_options)
                    self.wait = WebDriverWait(self.driver, 10)
                    self._apply_stealth_measures()
                    print("✅ Linux Chrome setup successful with webdriver-manager")
                    return True
                except Exception as fallback_error:
                    print(f"❌ ChromeDriverManager fallback also failed: {fallback_error}")
                
                print("❌ All Chrome setup strategies failed")
                return False
            elif os_type == "Darwin":  # macOS
                return self._setup_mac_chrome(driver_path)
            else:  # Windows
                return self._setup_windows_chrome(driver_path)

        except Exception as e:
            print(f"❌ Error setting up browser: {e}")
            return False

    def _cleanup_chrome_processes(self):
        """Clean up existing Chrome processes that might conflict"""
        try:
            print("🧹 Cleaning up existing Chrome processes...")
            
            # Kill Chrome processes using psutil
            killed_count = 0
            for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
                try:
                    if proc.info['name'] and ('chrome' in proc.info['name'].lower() or 'chromium' in proc.info['name'].lower()):
                        proc.kill()
                        killed_count += 1
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    pass
            
            if killed_count > 0:
                print(f"🗑️ Killed {killed_count} Chrome processes")
                time.sleep(2)  # Wait for processes to fully terminate
            
            # Additional cleanup using pkill as backup
            try:
                subprocess.run(['pkill', '-f', 'chrome'], check=False, capture_output=True)
                subprocess.run(['pkill', '-f', 'chromium'], check=False, capture_output=True)
            except:
                pass
                
        except Exception as e:
            print(f"⚠️ Process cleanup warning: {e}")

    def _try_chrome_with_user_data(self, driver_path):
        """Try Chrome setup with user data directory"""
        print("📁 Attempting Chrome with user data directory...")
        
        # Create highly unique user data directory
        timestamp = int(time.time())
        pid = os.getpid()
        unique_id = str(uuid.uuid4())[:8]
        user_data_dir = f"/tmp/chrome_profile_{timestamp}_{pid}_{unique_id}"
        
        chrome_options = Options()
        self._add_basic_chrome_options(chrome_options)
        chrome_options.add_argument(f"--user-data-dir={user_data_dir}")
        chrome_options.add_argument("--remote-debugging-port=0")
        
        self.user_data_dir = user_data_dir
        print(f"🗂️ Using user data directory: {user_data_dir}")
        
        service = Service(driver_path)
        return webdriver.Chrome(service=service, options=chrome_options)

    def _try_chrome_without_user_data(self, driver_path):
        """Try Chrome setup without user data directory"""
        print("🚫 Attempting Chrome without user data directory...")
        
        chrome_options = Options()
        self._add_basic_chrome_options(chrome_options)
        # Don't set user data directory at all
        
        self.user_data_dir = None
        
        service = Service(driver_path)
        return webdriver.Chrome(service=service, options=chrome_options)

    def _try_chrome_minimal(self, driver_path):
        """Try Chrome setup with minimal options"""
        print("⚡ Attempting Chrome with minimal options...")
        
        chrome_options = Options()
        
        # Only essential options
        if self.headless:
            chrome_options.add_argument("--headless=new")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--disable-crash-reporter")
        chrome_options.add_argument("--disable-dev-tools")
        chrome_options.add_argument("--no-zygote")
        
        self.user_data_dir = None
        
        service = Service(driver_path)
        driver = webdriver.Chrome(service=service, options=chrome_options)
        
        # Test if window is stable
        try:
            driver.get("data:text/html,<html><body><h1>Test</h1></body></html>")
            print("✅ Chrome window stability test passed")
            return driver
        except Exception as test_error:
            print(f"❌ Chrome window stability test failed: {test_error}")
            try:
                driver.quit()
            except:
                pass
            raise test_error

    def _add_basic_chrome_options(self, chrome_options):
        """Add comprehensive Chrome options with SERVPRO-specific anti-detection measures for Linux"""
        if self.headless:
            chrome_options.add_argument("--headless")  # Use old headless format
            
        # Essential options
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--enable-unsafe-swiftshader")
        chrome_options.add_argument("--window-size=3840x2160")  # 4K resolution for better desktop mode
        
        # ========== CRITICAL SERVPRO-SPECIFIC SSL/TLS OPTIONS ==========
        # These prevent 403 Forbidden errors with SERVPRO on Linux servers
        chrome_options.add_argument("--ignore-ssl-errors")
        chrome_options.add_argument("--ignore-certificate-errors")
        chrome_options.add_argument("--ignore-certificate-errors-spki-list")
        chrome_options.add_argument("--ignore-certificate-errors-skip-list")
        chrome_options.add_argument("--allow-running-insecure-content")
        chrome_options.add_argument("--disable-web-security")
        chrome_options.add_argument("--disable-features=VizDisplayCompositor")
        chrome_options.add_argument("--disable-extensions")
        chrome_options.add_argument("--disable-plugins")
        
        # Additional SSL/TLS options for SERVPRO compatibility
        chrome_options.add_argument("--ignore-ssl-errors-spki-list")
        chrome_options.add_argument("--ignore-ssl-errors-skip-list") 
        chrome_options.add_argument("--disable-ssl-false-start")
        chrome_options.add_argument("--ignore-certificate-errors-ssl")
        chrome_options.add_argument("--ignore-certificate-errors-tls")
        chrome_options.add_argument("--ignore-urlfetcher-cert-requests")
        chrome_options.add_argument("--reduce-security-for-testing")
        chrome_options.add_argument("--allow-insecure-localhost")
        chrome_options.add_argument("--disable-secure-dns")
        chrome_options.add_argument("--disable-tls13-early-data")
        chrome_options.add_argument("--ssl-version-fallback-min=tls1")
        chrome_options.add_argument("--tls-intolerant-servers=https://servpro.ngsapps.net")
        
        # Network and connection options (from working old.py)
        chrome_options.add_argument("--aggressive-cache-discard")
        chrome_options.add_argument("--disable-background-networking")
        chrome_options.add_argument("--disable-client-side-phishing-detection")
        chrome_options.add_argument("--disable-component-extensions-with-background-pages")
        chrome_options.add_argument("--disable-default-apps")
        chrome_options.add_argument("--disable-domain-reliability")
        chrome_options.add_argument("--disable-sync")
        
        # Performance optimizations
        chrome_options.add_argument("--disable-background-timer-throttling")
        chrome_options.add_argument("--disable-backgrounding-occluded-windows")
        chrome_options.add_argument("--disable-renderer-backgrounding")
        chrome_options.add_argument("--disable-features=TranslateUI")
        chrome_options.add_argument("--disable-hang-monitor")
        chrome_options.add_argument("--disable-popup-blocking")
        
        # Logging options to reduce SSL error noise
        chrome_options.add_argument("--log-level=3")  # Only show fatal errors
        chrome_options.add_argument("--silent")
        chrome_options.add_argument("--disable-logging")
        chrome_options.add_argument("--disable-gpu-sandbox")
        
        # Anti-detection options
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option("useAutomationExtension", False)
        
        if self.headless:
            # ========== LINUX SERVER ANTI-DETECTION HEADERS ==========
            # Use Windows user agent to avoid Linux server detection
            chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
            
            # Comprehensive browser headers for legitimate appearance
            chrome_options.add_argument("--accept-language=en-US,en;q=0.9")
            chrome_options.add_argument("--accept-encoding=gzip, deflate, br")
            chrome_options.add_argument("--accept=text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8")
            chrome_options.add_argument("--upgrade-insecure-requests=1")
            chrome_options.add_argument("--sec-fetch-dest=document")
            chrome_options.add_argument("--sec-fetch-mode=navigate")
            chrome_options.add_argument("--sec-fetch-site=none")
            chrome_options.add_argument("--sec-fetch-user=?1")
            chrome_options.add_argument("--cache-control=max-age=0")
            
            print("🐧 Applied Linux server SERVPRO compatibility options")
        else:
            # Use Windows user agent for visible mode too on Linux servers
            chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

    def _setup_windows_chrome(self, driver_path):
        """Setup Chrome for Windows with comprehensive SERVPRO compatibility"""
        chrome_options = Options()
        
        if self.headless:
            print("🔍 Headless mode enabled with SERVPRO anti-detection")
        else:
            print("🌐 Initializing browser in visible mode...")

        # Use the comprehensive options from _add_basic_chrome_options
        self._add_basic_chrome_options(chrome_options)

        try:
            service = Service(driver_path)
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            self.wait = WebDriverWait(self.driver, 10)
            
            self._apply_stealth_measures()
            
            if not self.headless:
                try:
                    self.driver.maximize_window()
                except Exception as window_error:
                    print(f"⚠️ Could not maximize window: {window_error}")
            
            return True
            
        except Exception as e:
            print(f"❌ Windows Chrome setup failed: {e}")
            
            # Try fallback with webdriver-manager
            try:
                print("🔄 Trying ChromeDriverManager fallback for Windows...")
                from webdriver_manager.chrome import ChromeDriverManager
                service = Service(ChromeDriverManager().install())
                self.driver = webdriver.Chrome(service=service, options=chrome_options)
                self.wait = WebDriverWait(self.driver, 10)
                
                self._apply_stealth_measures()
                
                if not self.headless:
                    try:
                        self.driver.maximize_window()
                    except Exception as window_error:
                        print(f"⚠️ Could not maximize window: {window_error}")
                
                print("✅ Windows Chrome setup successful with webdriver-manager")
                return True
                
            except Exception as fallback_error:
                print(f"❌ ChromeDriverManager fallback also failed: {fallback_error}")
                return False

    def _setup_mac_chrome(self, driver_path):
        """Setup Chrome for macOS with comprehensive SERVPRO compatibility"""
        chrome_options = Options()
        
        if self.headless:
            print("🔍 Headless mode enabled with SERVPRO anti-detection")
        else:
            print("🌐 Initializing browser in visible mode...")

        # Use the comprehensive options from _add_basic_chrome_options
        self._add_basic_chrome_options(chrome_options)

        # macOS specific options
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--no-first-run")
        chrome_options.add_argument("--disable-default-apps")
        chrome_options.add_argument("--remote-debugging-port=9222")
        
        try:
            service = Service(driver_path)
            self.driver = webdriver.Chrome(service=service, options=chrome_options)
            self.wait = WebDriverWait(self.driver, 10)
            
            self._apply_stealth_measures()
            
            if not self.headless:
                try:
                    self.driver.maximize_window()
                except Exception as window_error:
                    print(f"⚠️ Could not maximize window: {window_error}")
            
            return True
            
        except Exception as e:
            print(f"❌ macOS Chrome setup failed: {e}")
            
            # Try fallback with webdriver-manager
            try:
                print("🔄 Trying ChromeDriverManager fallback for macOS...")
                from webdriver_manager.chrome import ChromeDriverManager
                service = Service(ChromeDriverManager().install())
                self.driver = webdriver.Chrome(service=service, options=chrome_options)
                self.wait = WebDriverWait(self.driver, 10)
                
                self._apply_stealth_measures()
                
                if not self.headless:
                    try:
                        self.driver.maximize_window()
                    except Exception as window_error:
                        print(f"⚠️ Could not maximize window: {window_error}")
                
                print("✅ macOS Chrome setup successful with webdriver-manager")
                return True
                
            except Exception as fallback_error:
                print(f"❌ ChromeDriverManager fallback also failed: {fallback_error}")
                return False

    def _apply_stealth_measures(self):
        """Apply comprehensive stealth measures to avoid detection"""
        if self.headless:
            stealth_js = """
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined,
            });
            
            Object.defineProperty(navigator, 'plugins', {
                get: () => [1, 2, 3, 4, 5],
            });
            
            Object.defineProperty(navigator, 'languages', {
                get: () => ['en-US', 'en'],
            });
            
            window.chrome = {
                runtime: {}
            };
            
            Object.defineProperty(navigator, 'permissions', {
                get: () => ({
                    query: () => Promise.resolve({ state: 'granted' }),
                }),
            });
            """
            self.driver.execute_script(stealth_js)
            print("🕵️ Applied comprehensive stealth measures for Linux server")
        else:
            stealth_js = """
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            """
            self.driver.execute_script(stealth_js)
        
        if not self.headless:
            try:
                self.driver.maximize_window()
            except Exception as window_error:
                print(f"⚠️ Could not maximize window: {window_error}")
    
    def login_to_servpro(self, credentials_source="example.json"):
        """Login to SERVPRO using credentials from JSON file or direct JSON data"""
        try:
            import json
            
            # Check if credentials_source is a string (file path) or dict (direct data)
            if isinstance(credentials_source, str):
                # Load credentials from JSON file
                with open(credentials_source, 'r') as file:
                    data = json.load(file)
                    login_creds = data["login"]
                print(f"🔐 Loading credentials from file: {credentials_source}")
            elif isinstance(credentials_source, dict):
                # Use credentials directly from provided data
                login_creds = credentials_source.get("login", {})
                print(f"🔐 Using credentials from direct JSON data")
            else:
                raise ValueError("credentials_source must be either a file path (string) or JSON data (dict)")
            
            # Extract credentials
            login_url = login_creds["login_url"]
            username = login_creds["username"]
            password = login_creds["password"]
            company_id = login_creds["company_id"]
            
            print(f"🔐 Logging in - Username: {username}, Company ID: {company_id}")
            
            # Navigate to login page with retry mechanism
            print("🌐 Navigating to login URL...")
            max_retries = 3
            success = False
            
            for attempt in range(max_retries):
                try:
                    print(f"🔄 Attempt {attempt + 1}/{max_retries} to access login page...")
                    self.driver.get(login_url)
                    time.sleep(3)  # Wait for page to load
                    
                    # Quick check if page loaded successfully
                    page_title = self.driver.title
                    if page_title and "403" not in page_title and "Forbidden" not in page_title:
                        success = True
                        break
                    elif attempt < max_retries - 1:  # Not the last attempt
                        print(f"⚠️ Attempt {attempt + 1} failed (title: {page_title}), retrying...")
                        time.sleep(2)  # Wait before retry
                        
                except Exception as e:
                    if attempt < max_retries - 1:
                        print(f"⚠️ Attempt {attempt + 1} failed with error: {e}, retrying...")
                        time.sleep(2)
                    else:
                        raise
            
            if not success:
                print("❌ All attempts to access login page failed")
            
            # Debug information
            current_url = self.driver.current_url
            page_title = self.driver.title
            print(f"📄 Page title: {page_title}")
            print(f"🔗 Current URL: {current_url}")
            
            # Check if we got a 403 or other error
            if "403" in page_title or "Forbidden" in page_title:
                print("🚨 Detected 403 Forbidden error - trying recovery methods...")
                
                # Try adding a referer header and navigate again
                self.driver.execute_script(f"""
                    var xhr = new XMLHttpRequest();
                    xhr.open('GET', '{login_url}', true);
                    xhr.setRequestHeader('Referer', 'https://servpro.ngsapps.net/');
                    xhr.setRequestHeader('Cache-Control', 'no-cache');
                    xhr.onreadystatechange = function() {{
                        if (xhr.readyState === 4) {{
                            window.location.href = '{login_url}';
                        }}
                    }};
                    xhr.send();
                """)
                time.sleep(3)
                
                # Check again
                page_title = self.driver.title
                current_url = self.driver.current_url
                print(f"📄 After recovery - Page title: {page_title}")
                print(f"🔗 After recovery - URL: {current_url}")
            
            # Final check for access
            if "403" in page_title or "Forbidden" in page_title:
                print("❌ Still getting 403 Forbidden - the website may be blocking headless browsers")
                print("💡 Try using visible mode with ?visible=true for debugging")
                raise Exception("Website returned 403 Forbidden - access denied")
            
            # Fill Company ID
            print("🏢 Filling Company ID...")
            company_selectors = [
                (By.ID, "txtCompanyID"),
                (By.NAME, "CompanyID"),
                (By.XPATH, "//input[@placeholder='Company ID']"),
                (By.XPATH, "//input[contains(@id, 'Company')]"),
                (By.XPATH, "//input[@type='text'][1]")
            ]
            
            company_field = None
            for selector_type, selector_value in company_selectors:
                try:
                    company_field = self.wait.until(EC.presence_of_element_located((selector_type, selector_value)))
                    break
                except:
                    continue
            
            if not company_field:
                raise Exception("Could not find Company ID field")
            
            company_field.clear()
            company_field.send_keys(company_id)
            print(f"✅ Entered company ID: {company_id}")
            
            # Fill Username
            print("👤 Filling Username...")
            username_selectors = [
                (By.ID, "txtUserName"),
                (By.ID, "txtUsername"),
                (By.NAME, "UserName"),
                (By.NAME, "Username"),
                (By.XPATH, "//input[@placeholder='User Name']"),
                (By.XPATH, "//input[contains(@id, 'User')]"),
                (By.XPATH, "//input[@type='text'][2]")
            ]
            
            username_field = None
            for selector_type, selector_value in username_selectors:
                try:
                    username_field = self.wait.until(EC.presence_of_element_located((selector_type, selector_value)))
                    break
                except:
                    continue
            
            if not username_field:
                raise Exception("Could not find Username field")
            
            username_field.clear()
            username_field.send_keys(username)
            print(f"✅ Entered username: {username}")
            
            # Fill Password
            print("🔒 Filling Password...")
            password_selectors = [
                (By.ID, "txtPassword"),
                (By.NAME, "Password"),
                (By.XPATH, "//input[@placeholder='Password']"),
                (By.XPATH, "//input[contains(@id, 'Password')]"),
                (By.XPATH, "//input[@type='password']")
            ]
            
            password_field = None
            for selector_type, selector_value in password_selectors:
                try:
                    password_field = self.wait.until(EC.presence_of_element_located((selector_type, selector_value)))
                    break
                except:
                    continue
            
            if not password_field:
                raise Exception("Could not find Password field")
            
            password_field.clear()
            password_field.send_keys(password)
            print("✅ Entered password")
            
            # Click Login button
            print("🔓 Clicking Login button...")
            login_selectors = [
                (By.ID, "btnLogin"),
                (By.XPATH, "//input[@value='Login']"),
                (By.XPATH, "//button[contains(text(), 'Login')]"),
                (By.XPATH, "//input[@type='submit']"),
                (By.XPATH, "//button[@type='submit']"),
                (By.XPATH, "//input[contains(@value, 'Log')]"),
                (By.XPATH, "//button[contains(@class, 'btn')]")
            ]
            
            login_button = None
            for selector_type, selector_value in login_selectors:
                try:
                    login_button = self.wait.until(EC.element_to_be_clickable((selector_type, selector_value)))
                    break
                except:
                    continue
            
            if not login_button:
                raise Exception("Could not find Login button")
            
            login_button.click()
            print("✅ Clicked Login button")
            
            # Wait for login to complete
            time.sleep(5)
            
            # Check login success
            current_url = self.driver.current_url
            print(f"🔍 Current URL after login: {current_url}")
            
            success_indicators = ["uPostLogin.aspx", "Default.aspx", "Home.aspx", "Main.aspx"]
            login_successful = any(indicator in current_url for indicator in success_indicators) or "/User/Login.aspx" not in current_url
            
            if not login_successful:
                raise Exception("Login was not successful")
            
            print("✅ Login successful!")
            
            # Handle popups
            self.handle_popups()
            
            return True
            
        except Exception as e:
            print(f"❌ Login error: {str(e)}")
            return False
    
    def handle_popups(self):
        """Handle any popups that appear after login"""
        print("🔍 Handling post-login popups...")
        
        # Handle alerts first
        try:
            alert = self.driver.switch_to.alert
            alert_text = alert.text
            print(f"⚠️ Alert found: {alert_text}")
            alert.dismiss()
            print("✅ Alert dismissed")
            time.sleep(1)
        except NoAlertPresentException:
            print("✅ No alert present")
        
        # Handle modal popups
        max_popup_attempts = 5
        
        for attempt in range(max_popup_attempts):
            print(f"🔍 Popup handling attempt {attempt + 1}/{max_popup_attempts}...")
            
            popup_found = False
            popup_selectors = [
                "//div[contains(@class, 'modal') and contains(@style, 'display: block')]",
                "//div[contains(@class, 'modal') and not(contains(@style, 'display: none'))]",
                "//div[contains(@class, 'popup')]",
                "//div[contains(@class, 'dialog')]",
                "//div[contains(@class, 'overlay')]",
                "//*[@id='fe068648-9018-90c3-4d38-d203bd76795d']",
                "//*[@id='b0c2df4f-24fe-e545-2fa8-b6b19f9ae171']",
                "//div[@role='dialog']",
                "//div[contains(@class, 'ui-dialog')]",
                "//div[contains(@id, 'popup')]",
                "//div[contains(@id, 'modal')]"
            ]
            
            for selector in popup_selectors:
                try:
                    popups = self.driver.find_elements(By.XPATH, selector)
                    for popup in popups:
                        if popup.is_displayed():
                            popup_found = True
                            print(f"📋 Found visible popup/modal (attempt {attempt + 1})")
                            
                            close_selectors = [
                                ".//button[contains(@class, 'close')]",
                                ".//button[contains(@aria-label, 'Close')]",
                                ".//button[contains(text(), 'Close')]",
                                ".//button[contains(text(), 'Cancel')]",
                                ".//button[contains(text(), '×')]",
                                ".//button[contains(text(), 'X')]",
                                ".//span[contains(@class, 'close')]",
                                ".//a[contains(@class, 'close')]",
                                ".//i[contains(@class, 'close')]",
                                ".//button[contains(@onclick, 'close')]",
                                ".//input[@type='button' and contains(@value, 'Close')]",
                                ".//input[@type='button' and contains(@value, 'Cancel')]",
                                ".//button[@type='button']"
                            ]
                            
                            closed = False
                            for close_selector in close_selectors:
                                try:
                                    close_buttons = popup.find_elements(By.XPATH, close_selector)
                                    for close_button in close_buttons:
                                        if close_button.is_displayed() and close_button.is_enabled():
                                            close_button.click()
                                            print(f"✅ Closed popup using: {close_selector}")
                                            time.sleep(2)
                                            closed = True
                                            break
                                    if closed:
                                        break
                                except:
                                    continue
                            
                            if not closed:
                                try:
                                    self.driver.execute_script("arguments[0].style.display = 'none';", popup)
                                    print("✅ Hidden popup using JavaScript")
                                    closed = True
                                except:
                                    pass
                            
                            if closed:
                                break
                    
                    if popup_found:
                        break
                except:
                    continue
            
            if not popup_found:
                print(f"✅ No more popups found after attempt {attempt + 1}")
                break
            
            time.sleep(2)
        
        # Final cleanup
        try:
            body = self.driver.find_element(By.TAG_NAME, 'body')
            for i in range(3):
                body.send_keys(Keys.ESCAPE)
                time.sleep(0.5)
            print("✅ Pressed ESC key multiple times")
        except:
            pass
    
    def navigate_to_job_creation(self):
        """Navigate to the job creation page"""
        try:
            job_creation_url = "https://servpro.ngsapps.net/Enterprise/Module/Job/CreateJob.aspx"
            print(f"🎯 Navigating to Job Creation page...")
            print(f"Target URL: {job_creation_url}")
            
            # Try direct navigation
            self.driver.get(job_creation_url)
            time.sleep(3)
            
            if "CreateJob.aspx" in self.driver.current_url:
                print("✅ Successfully navigated to Job Creation page")
                return True
            else:
                # Try JavaScript redirect
                self.driver.execute_script(f"window.location.href = '{job_creation_url}';")
                time.sleep(3)
                
                if "CreateJob.aspx" in self.driver.current_url:
                    print("✅ Successfully navigated using JavaScript redirect")
                    return True
                else:
                    print("❌ Could not navigate to Job Creation page")
                    return False
                    
        except Exception as e:
            print(f"❌ Navigation error: {str(e)}")
            return False
    
    def fill_form_with_data(self, form_data):
        """Fill the job creation form with provided data"""
        try:
            print("🎯 Starting form filling process...")
            fill_job_creation_form(self.driver, form_data)
            print("✅ Form filled successfully!")
            return True
        except Exception as e:
            print(f"❌ Error filling form: {str(e)}")
            traceback.print_exc()
            return False
    
    def save_and_go_to_slideboard(self):
        """Conditionally click the 'Save & Go to Slideboard' button and extract job details"""
        try:
            print("💾 Looking for 'Save & Go to Slideboard' button...")
            
            # Multiple selectors for the save button
            save_button_selectors = [
                (By.ID, "ctl00_ContentPlaceHolder1_JobParentInformation_Button_SaveAndGoToSlideBoardBottom_input"),
                (By.ID, "ctl00_ContentPlaceHolder1_JobParentInformation_Button_SaveAndGoToSlideBoardBottom"),
                (By.XPATH, "//input[@value='Save & Go to Slideboard']"),
                (By.XPATH, "//input[contains(@value, 'Save') and contains(@value, 'Slideboard')]"),
                (By.XPATH, "//span[contains(@id, 'SaveAndGoToSlideBoard')]//input"),
                (By.XPATH, "//button[contains(text(), 'Save & Go to Slideboard')]"),
                (By.XPATH, "//input[contains(@id, 'SaveAndGoToSlideBoard')]"),
                (By.CSS_SELECTOR, "input[value*='Save'][value*='Slideboard']")
            ]
            
            save_button = None
            for selector_type, selector_value in save_button_selectors:
                try:
                    save_button = self.wait.until(EC.element_to_be_clickable((selector_type, selector_value)))
                    print(f"✅ Found save button using: {selector_type} = {selector_value}")
                    break
                except:
                    continue
            
            if not save_button:
                print("❌ Could not find 'Save & Go to Slideboard' button")
                return None, None
            
            # Check if we should actually click the button
            if not self.submit_form:
                print("🚫 TESTING MODE: submit_form=False - Skipping button click")
                print("✅ Form filled successfully but not submitted (testing mode)")
                return "TEST_MODE", "TEST_MODE"
            
            # Scroll to button and click
            self.driver.execute_script("arguments[0].scrollIntoView(true);", save_button)
            time.sleep(1)
            
            print("🖱️ Clicking 'Save & Go to Slideboard' button...")
            try:
                # Try regular click first
                save_button.click()
                print("✅ Button clicked successfully")
            except Exception as click_error:
                print(f"⚠️ Regular click failed: {click_error}")
                try:
                    # Try JavaScript click as backup
                    self.driver.execute_script("arguments[0].click();", save_button)
                    print("✅ JavaScript click succeeded")
                except Exception as js_error:
                    print(f"❌ JavaScript click also failed: {js_error}")
                    return None, None
            
            # Wait for redirect to slideboard page
            print("⏳ Waiting for redirect to slideboard...")
            time.sleep(5)  # Give time for the redirect
            
            # Wait for URL to contain slideboard
            try:
                print("🔍 Checking for URL change...")
                self.wait.until(lambda driver: "jJobSlideBoard.aspx" in driver.current_url)
                print("✅ Successfully redirected to slideboard")
            except Exception as redirect_error:
                print(f"⚠️ Timeout waiting for slideboard redirect: {redirect_error}")
                print("📄 Continuing with current page...")
            
            # Extract job details from URL
            current_url = self.driver.current_url
            print(f"📄 Current URL: {current_url}")
            
            # Check if we're actually on the slideboard page
            if "jJobSlideBoard.aspx" in current_url:
                print("✅ Successfully on slideboard page")
            else:
                print("⚠️ Not on slideboard page - button click may have failed")
                print(f"📄 Current page title: {self.driver.title}")
                # Let's try to find any error messages or alerts
                try:
                    alerts = self.driver.find_elements(By.XPATH, "//*[contains(@class, 'alert') or contains(@class, 'error') or contains(@class, 'message')]")
                    if alerts:
                        for alert in alerts:
                            if alert.is_displayed():
                                print(f"⚠️ Found page message: {alert.text}")
                except:
                    pass
            
            job_number = None
            job_id = None
            
            # Parse URL parameters
            if "?" in current_url:
                url_params = current_url.split("?")[1]
                params = {}
                for param in url_params.split("&"):
                    if "=" in param:
                        key, value = param.split("=", 1)
                        params[key] = value
                
                job_number = params.get("JobNumber")
                job_id = params.get("JobId")
                
                print(f"📋 Extracted Job Number: {job_number}")
                print(f"🆔 Extracted Job ID: {job_id}")
            
            if not job_number or not job_id:
                print("⚠️ Could not extract job details from URL")
            
            return job_number, job_id
            
        except Exception as e:
            print(f"❌ Error saving and going to slideboard: {str(e)}")
            traceback.print_exc()
            return None, None
    
    def cleanup(self):
        """Clean up browser resources"""
        try:
            if self.driver:
                print("⏳ Waiting 5 seconds before closing browser...")
                time.sleep(5)
                print("🧹 Closing browser...")
                self.driver.quit()
                
            # Clean up user data directory on Linux
            if hasattr(self, 'user_data_dir') and self.user_data_dir:
                try:
                    if os.path.exists(self.user_data_dir):
                        shutil.rmtree(self.user_data_dir)
                        print(f"🗑️ Cleaned up user data directory: {self.user_data_dir}")
                except Exception as cleanup_error:
                    print(f"⚠️ Could not clean up user data directory: {cleanup_error}")
                    
        except Exception as e:
            print(f"⚠️ Error during cleanup: {str(e)}")

def send_webhook_notification(response_data):
    """Send notification to Make.com webhook when job is completed"""
    webhook_url = "https://hook.us2.make.com/au1b1s0iq1bj35ruiujlrhqjm19zvcmp"
    
    try:
        print("🔗 Sending webhook notification...")
        
        # Ensure response_data is in JSON format
        if not isinstance(response_data, dict):
            print("⚠️ Response data is not in JSON format, converting...")
            response_data = {"response": str(response_data)}
        
        # Add timestamp to webhook payload
        webhook_payload = {
            "timestamp": datetime.datetime.now().isoformat(),
            "servpro_api_response": response_data
        }
        
        print(f"📤 Webhook payload: {json.dumps(webhook_payload, indent=2)}")
        
        # Send POST request to webhook
        webhook_response = requests.post(
            webhook_url,
            json=webhook_payload,
            headers={
                'Content-Type': 'application/json',
                'User-Agent': 'SERVPRO-API/1.0'
            },
            timeout=30
        )
        
        # Check webhook response
        if webhook_response.status_code == 200:
            print("✅ Webhook notification sent successfully")
            print(f"📄 Webhook response: {webhook_response.text}")
        else:
            print(f"⚠️ Webhook returned status code: {webhook_response.status_code}")
            print(f"📄 Webhook response: {webhook_response.text}")
        
        return True
        
    except requests.exceptions.Timeout:
        print("⚠️ Webhook request timed out (30 seconds)")
        return False
    except requests.exceptions.RequestException as e:
        print(f"⚠️ Webhook request failed: {str(e)}")
        return False
    except Exception as e:
        print(f"⚠️ Unexpected error sending webhook: {str(e)}")
        return False

def validate_form_data(data):
    """Validate the incoming form data"""
    required_sections = ['generalInformation', 'customerInformation']
    
    for section in required_sections:
        if section not in data:
            return False, f"Missing required section: {section}"
    
    # Validate customer information has required type
    if 'customerType' not in data['customerInformation']:
        return False, "Missing customerType in customerInformation"
    
    customer_type = data['customerInformation']['customerType']
    if customer_type not in ['Individual', 'Company']:
        return False, "customerType must be 'Individual' or 'Company'"
    
    return True, "Valid"

def validate_json_format(data):
    """Validate if JSON has the expected SERVPRO form structure with mandatory fields"""
    if not isinstance(data, dict):
        return False, "Invalid JSON format. Expected a JSON object with SERVPRO form structure. Please use the correct structure like form_data_individual_example.json or form_data_company_example.json."
    
    # Check for expected main sections
    expected_sections = [
        'generalInformation',
        'customerInformation',
        'division'
    ]
    
    # At minimum, we need these three sections
    missing_sections = [section for section in expected_sections if section not in data]
    if missing_sections:
        return False, f"Invalid SERVPRO form format. Missing required sections: {', '.join(missing_sections)}. Please use the correct JSON structure like form_data_individual_example.json."
    
    # Validate generalInformation structure
    general_info = data.get('generalInformation', {})
    if not isinstance(general_info, dict):
        return False, "Invalid format: 'generalInformation' must be an object. Please check form_data_individual_example.json for correct structure."
    
    # Check for mandatory fields in General Information (marked with red asterisks in form)
    general_required_fields = ['officeName', 'lossCategory']
    missing_general_fields = []
    for field in general_required_fields:
        if field not in general_info or not general_info.get(field) or str(general_info.get(field)).strip() == '':
            missing_general_fields.append(field)
    
    if missing_general_fields:
        field_names = {
            'officeName': 'Office Name',
            'lossCategory': 'Loss Category'
        }
        readable_fields = [field_names.get(field, field) for field in missing_general_fields]
        return False, f"Invalid format: Missing required values for mandatory fields in 'generalInformation': {', '.join(readable_fields)}. These fields cannot be empty."
    
    # Validate customerInformation structure
    customer_info = data.get('customerInformation', {})
    if not isinstance(customer_info, dict):
        return False, "Invalid format: 'customerInformation' must be an object. Please check form_data_individual_example.json for correct structure."
    
    # Check for customerType field
    if 'customerType' not in customer_info:
        return False, "Invalid format: Missing 'customerType' field in 'customerInformation'. Must be 'Individual' or 'Company'. Please use form_data_individual_example.json as template."
    
    customer_type = customer_info.get('customerType')
    if customer_type not in ['Individual', 'Company']:
        return False, f"Invalid format: 'customerType' must be 'Individual' or 'Company', got '{customer_type}'. Please use form_data_individual_example.json as template."
    
    # Validate mandatory customer fields based on customer type
    if customer_type == 'Individual':
        # Individual Customer mandatory fields (marked with red asterisks)
        individual_required_fields = [
            'firstName', 'lastName', 'address', 'zipCode', 'city', 
            'country', 'stateProvince'
        ]
        missing_individual_fields = []
        for field in individual_required_fields:
            if field not in customer_info or not customer_info.get(field) or str(customer_info.get(field)).strip() == '':
                missing_individual_fields.append(field)
        
        # Check main phone number
        if 'mainPhoneNumber' not in customer_info or not customer_info.get('mainPhoneNumber'):
            missing_individual_fields.append('mainPhoneNumber')
        elif isinstance(customer_info.get('mainPhoneNumber'), dict):
            phone_data = customer_info.get('mainPhoneNumber')
            if not phone_data.get('number') or str(phone_data.get('number')).strip() == '':
                missing_individual_fields.append('mainPhoneNumber.number')
        
        if missing_individual_fields:
            field_names = {
                'firstName': 'First Name',
                'lastName': 'Last Name', 
                'address': 'Address',
                'zipCode': 'ZIP/Postal Code',
                'city': 'City',
                'country': 'Country',
                'stateProvince': 'State/Province',
                'mainPhoneNumber': 'Main Phone Number',
                'mainPhoneNumber.number': 'Main Phone Number'
            }
            readable_fields = [field_names.get(field, field) for field in missing_individual_fields]
            return False, f"Invalid format: Missing required values for mandatory Individual Customer fields: {', '.join(readable_fields)}. These fields cannot be empty."
    
    elif customer_type == 'Company':
        # Company Customer mandatory fields (marked with red asterisks)
        company_required_fields = [
            'companyName', 'companyAddress', 'companyZipCode', 'companyCity',
            'companyCountry', 'companyStateProvince'
        ]
        missing_company_fields = []
        for field in company_required_fields:
            if field not in customer_info or not customer_info.get(field) or str(customer_info.get(field)).strip() == '':
                missing_company_fields.append(field)
        
        # Check company main phone number
        if 'companyMainPhoneNumber' not in customer_info or not customer_info.get('companyMainPhoneNumber'):
            missing_company_fields.append('companyMainPhoneNumber')
        elif isinstance(customer_info.get('companyMainPhoneNumber'), dict):
            phone_data = customer_info.get('companyMainPhoneNumber')
            if not phone_data.get('number') or str(phone_data.get('number')).strip() == '':
                missing_company_fields.append('companyMainPhoneNumber.number')
        
        if missing_company_fields:
            field_names = {
                'companyName': 'Company Name',
                'companyAddress': 'Company Address',
                'companyZipCode': 'ZIP/Postal Code',
                'companyCity': 'City',
                'companyCountry': 'Country',
                'companyStateProvince': 'State/Province',
                'companyMainPhoneNumber': 'Main Phone Number',
                'companyMainPhoneNumber.number': 'Main Phone Number'
            }
            readable_fields = [field_names.get(field, field) for field in missing_company_fields]
            return False, f"Invalid format: Missing required values for mandatory Company Customer fields: {', '.join(readable_fields)}. These fields cannot be empty."
    
    # Validate division section - at least one service must be selected
    if 'division' not in data:
        return False, "Missing required section: 'division'. Please include the division section with servicesSelected array containing at least one service. Example: {'division': {'servicesSelected': ['Water Mitigation', 'Structure']}}"
    
    division_info = data.get('division', {})
    if not isinstance(division_info, dict):
        return False, "Invalid format: 'division' must be an object. Please check form_data_individual_example.json for correct structure."
    
    if not division_info:
        return False, "Empty division section. Please include servicesSelected array with at least one service. Example: {'division': {'servicesSelected': ['Water Mitigation', 'Structure']}}"
    
    # Check for servicesSelected array format
    if 'servicesSelected' not in division_info:
        return False, "Missing required field: 'servicesSelected' in division section. Please include an array of selected services. Example: {'division': {'servicesSelected': ['Water Mitigation', 'Structure', 'Mold']}}"
    
    services_selected = division_info.get('servicesSelected', [])
    if not isinstance(services_selected, list):
        return False, "Invalid format: 'servicesSelected' must be an array of service names. Example: {'division': {'servicesSelected': ['Water Mitigation', 'Structure']}}"
    
    if not services_selected or len(services_selected) == 0:
        available_services = [
            'Temporary Repairs', 'Water Mitigation', 'Reconstruction', 'Structure', 
            'Contents', 'Roofing', 'Negotiated Work Reconstruction', 'General Cleaning', 'Mold'
        ]
        return False, f"At least one Division service must be selected. Please add services to the servicesSelected array. Available services: {', '.join(available_services)}. Example: {{'division': {{'servicesSelected': ['Water Mitigation', 'Structure']}}}}"
    
    return True, "Valid format"

@api.route('/health')
class HealthCheck(Resource):
    @api.doc('health_check')
    @api.marshal_with(health_response_model)
    def get(self):
        """Health check endpoint"""
        return {
            "status": "healthy",
            "message": "SERVPRO API is running"
        }

# Simple placeholder model for clean Swagger UI (completely empty input)
simple_json_model = api.model('JsonPayload', {})

@api.route('/fill-form')
class FillForm(Resource):
    @api.doc('fill_form', 
             params={
                 'visible': {'description': 'Show browser window (default: headless background mode)', 'type': 'boolean', 'default': False},
                 'submit_form': {'description': 'Click the Save & Go to Slideboard button to submit the form (default: True). Set to False for testing without submission.', 'type': 'boolean', 'default': True},
                 'os_type': {'description': 'Operating system type for ChromeDriver setup (default: linux). Options: linux, mac, windows', 'type': 'string', 'default': 'linux', 'enum': ['linux', 'mac', 'windows']}
             })
    @api.expect(simple_json_model, validate=False)
    def post(self):
        """Fill the SERVPRO job creation form with JSON data
        
        This endpoint accepts raw JSON data in the request body containing complete SERVPRO form information INCLUDING login credentials.
        
        **Process:**
        - Opens a browser instance
        - Logs into SERVPRO using the provided credentials
        - Navigates to the job creation form
        - Fills all form sections with the provided JSON data
        - Clicks 'Save & Go to Slideboard' button
        - Extracts job number and job ID from the slideboard URL
        - Sends webhook notification to Make.com with job details and original input
        - Waits 5 seconds before closing browser
        - Returns success/failure status with job details, original input, and webhook status
        
        **Request Requirements:**
        - Content-Type: application/json
        - Request body: Raw JSON object with complete SERVPRO form structure INCLUDING login credentials
        
        **Mandatory Fields:**
        **Login Credentials (REQUIRED):**
        - login.username (required) - SERVPRO login username
        - login.password (required) - SERVPRO login password  
        - login.company_id (required) - SERVPRO company ID
        - login.login_url (required) - SERVPRO login URL
        
        **Form Data (REQUIRED):**
        - generalInformation.officeName (required)
        - generalInformation.lossCategory (required)
        - customerInformation.customerType (required: "Individual" or "Company")
        - For Individual: firstName, lastName, address, zipCode, city, country, stateProvince, mainPhoneNumber
        - For Company: companyName, companyAddress, companyZipCode, companyCity, companyCountry, companyStateProvince, companyMainPhoneNumber
        - division.servicesSelected: Array of selected services (at least one required) - Available: "Temporary Repairs", "Water Mitigation", "Reconstruction", "Structure", "Contents", "Roofing", "Negotiated Work Reconstruction", "General Cleaning", "Mold"
        
        **Important Notes:**
        - All requests must use Content-Type: application/json
        - Send raw JSON data in request body (not file upload)
        - Division section is mandatory with at least one service selected
        - API returns job_number and job_id after successful form submission
        - Response includes original_input containing the complete JSON data that was submitted
        - Webhook notification is automatically sent to Make.com when job creation is completed
        - Both API response and webhook include the original input data for tracking/logging
        - Response includes webhook_sent status to confirm notification delivery
        
        **JSON Structure Sections:**
        - generalInformation: Job details, dates, categories
        - customerInformation: Customer details (Individual or Company)
        - jobAddressInformation: Job site address information
        - internalParticipants: SERVPRO team members
        - externalParticipants: External contacts and companies
        - policyInformation: Insurance policy details
        - division: Services to be provided
        - paymentServices: Payment and billing information
        - lossDescriptionSection: Loss description and affected rooms
        
        **Browser Mode:**
        By default, the browser runs in headless mode (background, no visible window) - perfect for production servers.
        Add the `visible=true` parameter to show the browser window for debugging or demonstrations:
        
        **Form Submission Control:**
        The API supports a `submit_form` parameter to control whether the form should be actually submitted:
        - `submit_form=true` (default): Fill the form and click "Save & Go to Slideboard" button to submit
        - `submit_form=false`: Fill the form but do NOT click the submit button (testing mode)
        
        Testing mode is useful for:
        - Validating form filling logic without creating actual jobs
        - Debugging form field mappings
        - Testing form data validation
        - Avoiding duplicate job creation during development
        
        **Example Usage:**
        ```bash
        # Using JSON file (default: headless mode, form submitted)
        curl -X POST http://localhost:1234/fill-form \\
          -H "Content-Type: application/json" \\
          -d @form_data_individual_example.json
        
        # Using JSON file with visible browser window (for debugging)
        curl -X POST "http://localhost:1234/fill-form?visible=true" \\
          -H "Content-Type: application/json" \\
          -d @form_data_individual_example.json
        
        # TESTING MODE: Fill form but don't submit (good for testing)
        curl -X POST "http://localhost:1234/fill-form?submit_form=false" \\
          -H "Content-Type: application/json" \\
          -d @form_data_individual_example.json
        
        # TESTING MODE with visible browser (best for debugging)
        curl -X POST "http://localhost:1234/fill-form?visible=true&submit_form=false" \\
          -H "Content-Type: application/json" \\
          -d @form_data_individual_example.json
        
        # Using raw JSON data (default: headless mode, form submitted)
        curl -X POST http://localhost:1234/fill-form \\
          -H "Content-Type: application/json" \\
          -d '{"generalInformation":{"officeName":"SPSC, LLC","lossCategory":"Residential"},"customerInformation":{"customerType":"Individual","firstName":"John","lastName":"Smith","address":"123 Main St","zipCode":"30309","city":"Atlanta","countyRegion":"Fulton County","country":"USA","stateProvince":"Georgia","mainPhoneNumber":{"number":"1-404-555-1234"}},"division":{"servicesSelected":["Water Mitigation","Structure"]}}'
        
        # Using raw JSON data in testing mode (form filled but not submitted)
        curl -X POST "http://localhost:1234/fill-form?submit_form=false" \\
          -H "Content-Type: application/json" \\
          -d '{"generalInformation":{"officeName":"SPSC, LLC","lossCategory":"Residential"},"customerInformation":{"customerType":"Individual","firstName":"John","lastName":"Smith","address":"123 Main St","zipCode":"30309","city":"Atlanta","countyRegion":"Fulton County","country":"USA","stateProvince":"Georgia","mainPhoneNumber":{"number":"1-404-555-1234"}},"division":{"servicesSelected":["Water Mitigation","Structure"]}}'
        ```
        
        **Customer Types:**
        
        Individual Customer - Set customerType to "Individual":
        - Required: firstName, lastName, address, zipCode, city, country, stateProvince, mainPhoneNumber
        - Use form_data_individual_example.json as template
        
        Company Customer - Set customerType to "Company":
        - Required: companyName, companyAddress, companyZipCode, companyCity, companyCountry, companyStateProvince, companyMainPhoneNumber
        - Use form_data_company_example.json as template
        
        **Division Services (Required):**
        At least one service must be selected in the division section using servicesSelected array. Example:
        ```json
        "division": {
            "servicesSelected": [
                "Water Mitigation",
                "Structure", 
                "Mold",
                "Reconstruction"
            ]
        }
        ```
        Available services: "Temporary Repairs", "Water Mitigation", "Reconstruction", "Structure", "Contents", "Roofing", "Negotiated Work Reconstruction", "General Cleaning", "Mold"
        
        **Request Format:**
        - Method: POST
        - Content-Type: application/json
        - Body: Raw JSON data (not file upload)
        - Required sections: generalInformation, customerInformation, division
        
        The process is completely automated and requires no user interaction.
        """
        try:
            # Check if JSON data was provided
            if not request.is_json:
                error_response = {
                    "success": False,
                    "error": "Request must be JSON. Please send JSON data with Content-Type: application/json header."
                }
                print(f"❌ Content-Type error, returning: {error_response}")
                return error_response, 400
            
            # Get JSON data from request body with enhanced error handling
            try:
                form_data = request.get_json()
            except Exception as json_error:
                # Get raw data for debugging
                try:
                    raw_data = request.get_data(as_text=True)
                    data_preview = raw_data[:600] + "..." if len(raw_data) > 600 else raw_data
                    print(f"🔍 Raw request data preview: {data_preview}")
                    
                    # Try to identify the specific issue
                    error_details = str(json_error)
                    if "char" in error_details:
                        char_pos = error_details.split("char ")[1].split(")")[0]
                        print(f"❌ JSON error at character position {char_pos}")
                        if len(raw_data) > int(char_pos):
                            problem_area = raw_data[max(0, int(char_pos)-50):int(char_pos)+50]
                            print(f"🔍 Problem area: ...{problem_area}...")
                except:
                    pass
                
                error_response = {
                    "success": False,
                    "error": f"Invalid JSON format: {str(json_error)}. Please check your JSON syntax.",
                    "error_type": "json_parse_error",
                    "details": "Common issues: trailing commas, unescaped quotes, missing brackets, or invalid characters"
                }
                print(f"❌ JSON parsing error, returning: {error_response}")
                return error_response, 400
            
            if not form_data:
                error_response = {
                    "success": False,
                    "error": "No JSON data provided. Please send valid SERVPRO form data structure in the request body."
                }
                print(f"❌ No JSON data error, returning: {error_response}")
                return error_response, 400
            
            # Validate JSON format first
            print(f"🔍 Validating JSON format...")
            is_format_valid, format_message = validate_json_format(form_data)
            print(f"📋 Validation result: {is_format_valid}, Message: {format_message}")
            if not is_format_valid:
                print(f"❌ Validation failed: {format_message}")
                error_response = {
                    "success": False,
                    "error": format_message
                }
                print(f"🔧 Returning validation error response: {error_response}")
                return error_response, 400
            
            # Validate form data
            is_valid, validation_message = validate_form_data(form_data)
            if not is_valid:
                error_response = {
                    "success": False,
                    "error": f"Invalid form data: {validation_message}"
                }
                print(f"🔧 Returning form validation error response: {error_response}")
                return error_response, 400
            
            print(f"📋 Received form data for customer type: {form_data['customerInformation']['customerType']}")
            
            # Get visible parameter from query string (headless is now default)
            visible = request.args.get('visible', 'false').lower() in ['true', '1', 'yes']
            headless = not visible  # Headless by default, unless visible=true
            print(f"🖥️ Browser mode: {'visible window' if visible else 'headless (background)'}")
            
            # Get submit_form parameter from query string (default: True)
            submit_form = request.args.get('submit_form', 'true').lower() in ['true', '1', 'yes']
            print(f"📋 Form submission mode: {'Will submit form' if submit_form else 'Testing mode - will NOT submit form'}")
            
            # Get os_type parameter from query string (default: linux)
            os_type = request.args.get('os_type', 'linux').lower()
            if os_type not in ['linux', 'mac', 'windows']:
                os_type = 'linux'  # Default to linux if invalid value
            print(f"🖥️ Operating system type: {os_type}")
            
            # Initialize automation
            automation = ServproAutomation(headless=headless, submit_form=submit_form, os_type=os_type)
            
            try:
                # Setup browser
                if not automation.setup_browser():
                    error_response = {
                        "success": False,
                        "error": "Failed to setup browser"
                    }
                    print(f"🔧 Returning browser setup error: {error_response}")
                    return error_response, 500
                
                # Login to SERVPRO - pass the form_data to check for credentials
                if not automation.login_to_servpro(form_data):
                    error_response = {
                        "success": False,
                        "error": "Failed to login to SERVPRO"
                    }
                    print(f"🔧 Returning login error: {error_response}")
                    return error_response, 500
                
                # Navigate to job creation page
                if not automation.navigate_to_job_creation():
                    error_response = {
                        "success": False,
                        "error": "Failed to navigate to job creation page"
                    }
                    print(f"🔧 Returning navigation error: {error_response}")
                    return error_response, 500
                
                # Fill the form
                if not automation.fill_form_with_data(form_data):
                    error_response = {
                        "success": False,
                        "error": "Failed to fill the form"
                    }
                    print(f"🔧 Returning form filling error: {error_response}")
                    return error_response, 500
                
                # Save and go to slideboard to get job details
                job_number, job_id = automation.save_and_go_to_slideboard()
                
                # Success response - different based on submit_form flag
                if submit_form:
                    response_data = {
                        "success": True,
                        "message": "Form filled and job created successfully",
                        "customer_type": form_data['customerInformation']['customerType'],
                        "job_name": form_data.get('generalInformation', {}).get('jobName', 'N/A'),
                        "original_input": form_data
                    }
                    
                    # Add job details if available
                    if job_number:
                        response_data["job_number"] = job_number
                    if job_id:
                        response_data["job_id"] = job_id
                    
                    # Send webhook notification when job is successfully created
                    print("🚀 Job creation completed successfully - sending webhook notification...")
                    webhook_sent = send_webhook_notification(response_data)
                    
                    # Add webhook status to response (optional)
                    response_data["webhook_sent"] = webhook_sent
                else:
                    # Testing mode response
                    response_data = {
                        "success": True,
                        "message": "Form filled successfully - TESTING MODE (not submitted)",
                        "testing_mode": True,
                        "submitted": False,
                        "customer_type": form_data['customerInformation']['customerType'],
                        "job_name": form_data.get('generalInformation', {}).get('jobName', 'N/A'),
                        "job_number": job_number,  # Will be "TEST_MODE"
                        "job_id": job_id,          # Will be "TEST_MODE"
                        "original_input": form_data,
                        "webhook_sent": False  # No webhook sent in testing mode
                    }
                    print("🧪 Testing mode completed - form filled but not submitted")
                
                return response_data
            
            finally:
                # Always cleanup browser resources
                automation.cleanup()
        
        except Exception as e:
            error_details = str(e)
            traceback.print_exc()
            error_response = {
                "success": False,
                "error": f"Unexpected error: {error_details}"
            }
            print(f"🔧 Returning unexpected error response: {error_response}")
            return error_response, 500



if __name__ == '__main__':
    print("🚀 Starting SERVPRO API...")
    print("📋 Available endpoints:")
    print("   GET  / - Welcome message")
    print("   GET  /health - Health check")
    print("   POST /fill-form - Fill SERVPRO form with raw JSON data")
    print("   GET  /docs/ - Interactive API documentation")
    print("\n🌐 API will be available at:")
    print("   Main API: http://localhost:1234")
    print("   Documentation: http://localhost:1234/docs/")
    print("\n📝 Quick test with raw JSON data (headless by default):")
    print("   curl -X POST http://localhost:1234/fill-form \\")
    print("     -H 'Content-Type: application/json' \\")
    print("     -d @form_data_individual_example.json")
    print("\n🖥️ Test with visible browser (for debugging):")
    print("   curl -X POST 'http://localhost:1234/fill-form?visible=true' \\")
    print("     -H 'Content-Type: application/json' \\")
    print("     -d @form_data_individual_example.json")
    print("\n🧪 Testing mode (fill form but don't submit):")
    print("   curl -X POST 'http://localhost:1234/fill-form?submit_form=false' \\")
    print("     -H 'Content-Type: application/json' \\")
    print("     -d @form_data_individual_example.json")
    print("\n🔍 Testing mode with visible browser (best for debugging):")
    print("   curl -X POST 'http://localhost:1234/fill-form?visible=true&submit_form=false' \\")
    print("     -H 'Content-Type: application/json' \\")
    print("     -d @form_data_individual_example.json")
    print("\n🍎 macOS example (testing with visible browser):")
    print("   curl -X POST 'http://localhost:1234/fill-form?visible=true&submit_form=false&os_type=mac' \\")
    print("     -H 'Content-Type: application/json' \\")
    print("     -d @form_data_individual_example.json")
    print("\n🪟 Windows example (testing with visible browser):")
    print("   curl -X POST 'http://localhost:1234/fill-form?visible=true&submit_form=false&os_type=windows' \\")
    print("     -H 'Content-Type: application/json' \\")
    print("     -d @form_data_individual_example.json")
    print("\n💡 Alternative using inline raw JSON:")
    print("   curl -X POST http://localhost:1234/fill-form \\")
    print("     -H 'Content-Type: application/json' \\")
    print("     -d '{\"generalInformation\":{\"officeName\":\"SPSC, LLC\",\"lossCategory\":\"Residential\"},\"customerInformation\":{\"customerType\":\"Individual\",\"firstName\":\"John\",\"lastName\":\"Smith\",\"address\":\"123 Main St\",\"zipCode\":\"30309\",\"city\":\"Atlanta\",\"countyRegion\":\"Fulton County\",\"country\":\"USA\",\"stateProvince\":\"Georgia\",\"mainPhoneNumber\":{\"number\":\"1-404-555-1234\"}},\"division\":{\"servicesSelected\":[\"Water Mitigation\",\"Structure\"]}}'")
    print("\n📖 JSON templates: form_data_individual_example.json, form_data_company_example.json")
    print("⚠️  Note: Send raw JSON data in request body with Content-Type: application/json")
    print("🔍 Validation: API validates mandatory fields including Division services and provides detailed error messages")
    print("🎯 Swagger UI: Open http://localhost:1234/docs/ to test with interactive interface")
    print("🖥️ Browser Mode: Runs headless by default (ideal for production). Add ?visible=true to show browser for debugging")
    print("📋 Form Submission: Submits form by default. Add ?submit_form=false for testing mode (fills form but doesn't submit)")
    print("🖥️ OS Type: Uses Linux configuration by default. Add ?os_type=mac or ?os_type=windows for specific OS setups")
    print("🔗 Webhook: Automatically sends job completion notifications to Make.com webhook (only when form is actually submitted)")
    print("\n💡 Division Section Format Examples:")
    print("   ✅ Correct: {'division': {'servicesSelected': ['Water Mitigation', 'Structure']}}")
    print("   ❌ Wrong:   {'division': {'waterMitigation': true, 'contents': true}}")
    print("   ❌ Empty:   {'division': {}}")
    print("   ❌ Missing: (no division section)")
    
    app.run(host='0.0.0.0', port=1234, debug=True) 