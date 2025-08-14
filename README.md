# SERVPRO Automation Script

A comprehensive automation solution for SERVPRO job creation forms using Selenium WebDriver and Flask REST API.

## 🚀 Overview

This project provides automated form filling capabilities for SERVPRO's job creation system. It includes both a standalone automation script and a REST API service that can handle individual and company customer types with comprehensive form field mapping.

## ✨ Features

- **Automated Form Filling**: Automatically fills all SERVPRO job creation form sections
- **REST API Interface**: HTTP endpoints for integration with other systems
- **Multi-Platform Support**: Works on Linux, macOS, and Windows
- **Customer Type Support**: Handles both Individual and Company customers
- **Comprehensive Field Mapping**: Covers all form sections including:
  - General Information
  - Customer Information
  - Job Address Information
  - Internal/External Participants
  - Policy Information
  - Division Services
  - Payment Services
  - Loss Description
- **Webhook Integration**: Automatic notifications to Make.com when jobs are completed
- **Testing Mode**: Option to fill forms without submitting for testing purposes
- **Browser Modes**: Headless (production) and visible (debugging) options

## 🏗️ Architecture

### Core Components

1. **`servpro_api.py`** - Main Flask REST API server
2. **`servpro_login.py`** - Core automation logic and form filling functions
3. **`requirement.txt`** - Python dependencies

### API Endpoints

- `GET /` - Welcome message and API information
- `GET /health` - Health check endpoint
- `POST /fill-form` - Main form filling endpoint
- `GET /docs/` - Interactive Swagger API documentation

## 📋 Prerequisites

- Python 3.7+
- Google Chrome browser
- ChromeDriver (automatically managed)
- Internet connection for SERVPRO access

## 🛠️ Installation

### 1. Clone the Repository

```bash
git clone <repository-url>
cd AutomationScript
```

### 2. Create Virtual Environment

```bash
python -m venv env
```

### 3. Activate Virtual Environment

**Windows:**
```bash
env\Scripts\activate
```

**macOS/Linux:**
```bash
source env/bin/activate
```

### 4. Install Dependencies

```bash
pip install -r requirement.txt
```

## 🚀 Usage

### Starting the API Server

```bash
python servpro_api.py
```

The server will start on `http://localhost:1234` with the following features:
- Main API: `http://localhost:1234`
- Interactive Documentation: `http://localhost:1234/docs/`
- Health Check: `http://localhost:1234/health`

### API Usage Examples

#### Basic Form Submission (Headless Mode)

```bash
curl -X POST http://localhost:1234/fill-form \
  -H "Content-Type: application/json" \
  -d @form_data_individual_example.json
```

#### Visible Browser Mode (Debugging)

```bash
curl -X POST "http://localhost:1234/fill-form?visible=true" \
  -H "Content-Type: application/json" \
  -d @form_data_individual_example.json
```

#### Testing Mode (Fill Form Without Submitting)

```bash
curl -X POST "http://localhost:1234/fill-form?submit_form=false" \
  -H "Content-Type: application/json" \
  -d @form_data_individual_example.json
```

#### Platform-Specific Configuration

**macOS:**
```bash
curl -X POST "http://localhost:1234/fill-form?os_type=mac&visible=true" \
  -H "Content-Type: application/json" \
  -d @form_data_individual_example.json
```

**Windows:**
```bash
curl -X POST "http://localhost:1234/fill-form?os_type=windows&visible=true" \
  -H "Content-Type: application/json" \
  -d @form_data_individual_example.json
```

### JSON Data Structure

The API expects JSON data with the following structure:

```json
{
  "login": {
    "username": "your_username",
    "password": "your_password",
    "company_id": "your_company_id",
    "login_url": "https://servpro.ngsapps.net/Enterprise/Module/User/Login.aspx"
  },
  "generalInformation": {
    "officeName": "SPSC, LLC",
    "lossCategory": "Residential",
    "jobName": "Water Damage - Main Floor",
    "dateOfLoss": "01/15/2024"
  },
  "customerInformation": {
    "customerType": "Individual",
    "firstName": "John",
    "lastName": "Smith",
    "address": "123 Main St",
    "zipCode": "30309",
    "city": "Atlanta",
    "stateProvince": "Georgia",
    "country": "USA",
    "mainPhoneNumber": {
      "number": "1-404-555-1234"
    }
  },
  "division": {
    "servicesSelected": [
      "Water Mitigation",
      "Structure"
    ]
  }
}
```

## 🔧 Configuration Options

### Query Parameters

- **`visible`** (boolean): Show browser window for debugging
  - `true`: Visible browser window
  - `false`: Headless mode (default)
- **`submit_form`** (boolean): Control form submission
  - `true`: Fill and submit form (default)
  - `false`: Fill form only (testing mode)
- **`os_type`** (string): Operating system configuration
  - `linux`: Linux configuration (default)
  - `mac`: macOS configuration
  - `windows`: Windows configuration

### Environment Variables

The system automatically detects the operating system and applies appropriate Chrome configurations for SERVPRO compatibility.

## 📊 Supported Services

The Division section supports the following services:

- Temporary Repairs
- Water Mitigation
- Reconstruction
- Structure
- Contents
- Roofing
- Negotiated Work Reconstruction
- General Cleaning
- Mold

**Note**: At least one service must be selected in the `division.servicesSelected` array.

## 🔐 Security Features

- **SSL/TLS Compatibility**: Comprehensive options for SERVPRO's security requirements
- **Anti-Detection Measures**: Stealth mode for headless operation
- **Process Cleanup**: Automatic cleanup of Chrome processes
- **User Data Isolation**: Unique user data directories for each session

## 🌐 Webhook Integration

When a job is successfully created, the system automatically sends a webhook notification to Make.com with:

- Job completion status
- Job number and ID
- Original input data
- Timestamp
- Webhook delivery confirmation

## 🧪 Testing and Debugging

### Testing Mode

Use `submit_form=false` to test form filling without creating actual jobs:

```bash
curl -X POST "http://localhost:1234/fill-form?submit_form=false&visible=true" \
  -H "Content-Type: application/json" \
  -d @form_data_individual_example.json
```

### Debugging Features

- **Visible Browser**: Add `?visible=true` to see the automation in action
- **Detailed Logging**: Comprehensive console output for troubleshooting
- **Error Handling**: Detailed error messages and validation feedback
- **Form Validation**: Automatic validation of required fields and data structure

## 📝 Error Handling

The API provides detailed error messages for:

- Invalid JSON format
- Missing required fields
- Invalid customer types
- Missing division services
- Browser setup failures
- Login failures
- Form filling errors

## 🔄 Browser Management

### Automatic ChromeDriver Management

- Downloads appropriate ChromeDriver version
- Handles Chrome version compatibility
- Automatic cleanup of browser processes
- Platform-specific optimizations

### Browser Options

- **Headless Mode**: Production-ready background operation
- **Visible Mode**: Debugging and demonstration
- **4K Resolution**: Optimized for modern displays
- **SSL Compatibility**: SERVPRO-specific security configurations

## 📚 API Documentation

Access interactive API documentation at `http://localhost:1234/docs/` when the server is running. The Swagger UI provides:

- Endpoint descriptions
- Request/response schemas
- Interactive testing interface
- Example requests

## 🚨 Troubleshooting

### Common Issues

1. **ChromeDriver Compatibility**: Ensure Chrome browser is up to date
2. **SSL Errors**: The system includes comprehensive SSL bypass options
3. **Form Field Changes**: SERVPRO may update field IDs - check logs for field mapping issues
4. **Network Issues**: Ensure stable internet connection for SERVPRO access

### Debug Commands

```bash
# Check API health
curl http://localhost:1234/health

# Test with minimal data
curl -X POST http://localhost:1234/fill-form \
  -H "Content-Type: application/json" \
  -d '{"generalInformation":{"officeName":"Test","lossCategory":"Residential"},"customerInformation":{"customerType":"Individual","firstName":"Test","lastName":"User","address":"123 Test St","zipCode":"12345","city":"Test City","stateProvince":"Test State","country":"USA","mainPhoneNumber":{"number":"1-555-123-4567"}},"division":{"servicesSelected":["Water Mitigation"]}}'
```

## 📄 License

This project is provided as-is for SERVPRO automation purposes.

## 🤝 Support

For issues and questions:

1. Check the console logs for detailed error messages
2. Use the testing mode to isolate problems
3. Verify JSON data structure matches the expected format
4. Ensure all required fields are provided

## 🔄 Updates and Maintenance

The system automatically handles:
- ChromeDriver updates
- Browser process cleanup
- Session isolation
- Error recovery

Regular maintenance includes:
- Updating Chrome browser
- Monitoring SERVPRO form changes
- Reviewing webhook delivery status
- Checking API health endpoints

---

**Note**: This automation tool is designed for legitimate SERVPRO business operations. Ensure compliance with SERVPRO's terms of service and applicable regulations.