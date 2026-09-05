---
name: simple-flask-webui-for-data-query
description: Create a simple Flask web UI to query and display data from various sources (Google Sheets, APIs, databases)
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [flask, webui, data-query, google-sheets, api]
    related_skills: [public-google-sheets-access, hermes-bag-price-check]
---

# Simple Flask Web UI for Data Query

Create a lightweight Flask web application to query and display data from various sources. This pattern is useful when users want a web interface instead of command-line access.

## When to Use This Skill

Use this skill when:
- User requests a web UI for data querying
- You need to provide a user-friendly interface for non-technical users
- Data comes from Google Sheets, APIs, or databases
- You want to avoid complex frontend frameworks

Do NOT use this skill when:
- You need a production-grade application
- High performance/scalability is required
- Complex user interactions are needed

## Architecture Pattern

```
Flask App Structure:
├── app.py              # Main Flask application
├── templates/
│   └── index.html     # Main HTML template
├── static/            # CSS, JS, images
└── requirements.txt   # Python dependencies
```

## Core Components

### 1. Flask Application (`app.py`)

```python
from flask import Flask, render_template, request, jsonify
import requests
import csv
import io

app = Flask(__name__, 
           static_folder='static',
           template_folder='templates')

# Data source (e.g., Google Sheets)
DATA_SOURCE_URL = "https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv"

def fetch_data():
    """Fetch data from source"""
    response = requests.get(DATA_SOURCE_URL, allow_redirects=True, timeout=10)
    content = response.content.decode('utf-8')
    
    # Parse CSV
    reader = csv.reader(io.StringIO(content))
    headers = next(reader)
    
    data = []
    for row_num, row in enumerate(reader, 2):
        if not row or not row[0]:
            continue
            
        item = {headers[i]: row[i] if i < len(row) else '' 
                for i in range(len(headers))}
        item['row_number'] = str(row_num)
        data.append(item)
    
    return data

@app.route('/')
def index():
    """Main page"""
    return render_template('index.html')

@app.route('/api/search', methods=['GET'])
def api_search():
    """Search API endpoint"""
    query = request.args.get('q', '').strip()
    data = fetch_data()
    
    # Filter data based on query
    results = []
    for item in data:
        # Search in all fields
        if any(query.lower() in str(value).lower() 
               for value in item.values()):
            results.append(item)
    
    return jsonify({
        'success': True,
        'count': len(results),
        'results': results
    })

@app.route('/api/all')
def api_all():
    """Get all data"""
    data = fetch_data()
    return jsonify({
        'success': True,
        'count': len(data),
        'data': data
    })

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080, debug=True)
```

### 2. HTML Template (`templates/index.html`)

```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Data Query Interface</title>
    <style>
        /* Modern CSS with gradient and card design */
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            margin: 0;
            padding: 20px;
        }
        
        .container {
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            border-radius: 10px;
            box-shadow: 0 20px 40px rgba(0,0,0,0.1);
            overflow: hidden;
        }
        
        .search-section {
            padding: 30px;
            background: #f8f9fa;
            border-bottom: 1px solid #eaeaea;
        }
        
        .results-section {
            padding: 30px;
        }
        
        .search-box {
            display: flex;
            gap: 10px;
            margin-bottom: 20px;
        }
        
        .search-input {
            flex: 1;
            padding: 12px 15px;
            border: 2px solid #ddd;
            border-radius: 6px;
            font-size: 16px;
        }
        
        .search-button {
            padding: 12px 30px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border: none;
            border-radius: 6px;
            font-size: 16px;
            font-weight: 600;
            cursor: pointer;
        }
        
        .results-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
            gap: 20px;
        }
        
        .data-card {
            background: white;
            border-radius: 8px;
            padding: 20px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.08);
            border: 1px solid #eaeaea;
            transition: transform 0.3s;
        }
        
        .data-card:hover {
            transform: translateY(-5px);
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="search-section">
            <h1>Data Query Interface</h1>
            <div class="search-box">
                <input type="text" id="searchInput" class="search-input" 
                       placeholder="Search for data...">
                <button id="searchButton" class="search-button">Search</button>
            </div>
            <div id="searchInfo"></div>
        </div>
        
        <div class="results-section">
            <h2>Results</h2>
            <div id="resultsContainer" class="results-grid">
                <!-- Results will be inserted here -->
            </div>
        </div>
    </div>
    
    <script>
        // JavaScript for dynamic search
        document.getElementById('searchButton').addEventListener('click', searchData);
        document.getElementById('searchInput').addEventListener('keypress', function(e) {
            if (e.key === 'Enter') searchData();
        });
        
        async function searchData() {
            const query = document.getElementById('searchInput').value;
            const resultsContainer = document.getElementById('resultsContainer');
            const searchInfo = document.getElementById('searchInfo');
            
            resultsContainer.innerHTML = '<p>Loading...</p>';
            
            try {
                const response = await fetch(`/api/search?q=${encodeURIComponent(query)}`);
                const data = await response.json();
                
                if (data.success) {
                    searchInfo.innerHTML = `Found ${data.count} results`;
                    displayResults(data.results);
                }
            } catch (error) {
                resultsContainer.innerHTML = `<p class="error">Error: ${error.message}</p>`;
            }
        }
        
        function displayResults(results) {
            const container = document.getElementById('resultsContainer');
            
            if (results.length === 0) {
                container.innerHTML = '<p>No results found</p>';
                return;
            }
            
            let html = '';
            results.forEach(item => {
                html += `<div class="data-card">`;
                for (const [key, value] of Object.entries(item)) {
                    if (value) {
                        html += `<p><strong>${key}:</strong> ${value}</p>`;
                    }
                }
                html += `</div>`;
            });
            
            container.innerHTML = html;
        }
        
        // Load all data on page load
        window.addEventListener('load', () => {
            fetch('/api/all')
                .then(response => response.json())
                .then(data => {
                    if (data.success) {
                        document.getElementById('searchInfo').innerHTML = 
                            `Total records: ${data.count}`;
                    }
                });
        });
    </script>
</body>
</html>
```

## Quick Start

### 1. Create Project Structure
```bash
mkdir -p my-webui/{templates,static}
cd my-webui
```

### 2. Create Files
```bash
# Create main app
cat > app.py << 'EOF'
# Paste the Flask app code above
EOF

# Create template
cat > templates/index.html << 'EOF'
# Paste the HTML template code above
EOF
```

### 3. Install Dependencies
```bash
pip install flask requests
```

### 4. Run the Application
```bash
python app.py
```

### 5. Access the Web UI
Open browser to: `http://localhost:8080`

## Customization Guide

### Change Data Source
Modify the `fetch_data()` function in `app.py`:
- Google Sheets: Use CSV export URL
- REST API: Use `requests.get()` with API endpoint
- Database: Use SQLAlchemy or database connector
- Local file: Read CSV/JSON file

### Add Search Filters
```python
@app.route('/api/search')
def api_search():
    # Get multiple filter parameters
    model = request.args.get('model', '')
    category = request.args.get('category', '')
    min_price = request.args.get('min_price', type=float)
    max_price = request.args.get('max_price', type=float)
    
    # Apply filters to data
    results = []
    for item in data:
        matches = True
        
        if model and model.lower() not in item.get('model', '').lower():
            matches = False
        if category and category.lower() not in item.get('category', '').lower():
            matches = False
        if min_price and float(item.get('price', 0)) < min_price:
            matches = False
        if max_price and float(item.get('price', 0)) > max_price:
            matches = False
            
        if matches:
            results.append(item)
    
    return jsonify({'results': results})
```

### Add More API Endpoints
```python
@app.route('/api/models')
def api_models():
    """Get unique model names"""
    data = fetch_data()
    models = set(item.get('model') for item in data if item.get('model'))
    return jsonify({'models': sorted(list(models))})

@app.route('/api/stats')
def api_stats():
    """Get statistics"""
    data = fetch_data()
    total = len(data)
    avg_price = sum(float(item.get('price', 0)) for item in data) / total if total > 0 else 0
    return jsonify({
        'total_items': total,
        'average_price': round(avg_price, 2)
    })
```

## Deployment Options

### 1. Local Development
```bash
python app.py
```

### 2. Production with Gunicorn
```bash
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:8080 app:app
```

### 3. Docker Deployment
```dockerfile
FROM python:3.9-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:8080", "app:app"]
```

## Common Issues and Solutions

### 1. Proxy Issues
```python
import os
# Disable proxy for local requests
os.environ['NO_PROXY'] = 'localhost,127.0.0.1'
```

### 2. CORS Issues (if calling from different domain)
```python
from flask_cors import CORS
CORS(app)
```

### 3. Large Dataset Performance
- Implement pagination in API
- Add caching with Flask-Caching
- Use database indexing for faster queries

### 4. Authentication (if needed)
```python
from flask_httpauth import HTTPBasicAuth
auth = HTTPBasicAuth()

@auth.verify_password
def verify_password(username, password):
    return username == 'admin' and password == 'secret'

@app.route('/api/protected')
@auth.login_required
def protected_data():
    return jsonify({'data': 'protected'})
```

## Example: Google Sheets Integration

```python
def fetch_google_sheets_data(sheet_id):
    """Fetch data from Google Sheets"""
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv"
    
    # Handle proxy issues
    proxies = {'http': None, 'https': None} if os.environ.get('NO_PROXY') else None
    
    response = requests.get(url, proxies=proxies, timeout=10)
    response.raise_for_status()
    
    # Parse CSV with extra column handling
    content = response.content.decode('utf-8')
    reader = csv.reader(io.StringIO(content))
    headers = next(reader)
    
    data = []
    for row_num, row in enumerate(reader, 2):
        if not row or not row[0]:
            continue
            
        # Basic columns
        item = {headers[i]: row[i] if i < len(row) else '' 
                for i in range(min(4, len(headers)))}
        
        # Extra info (columns 5+)
        extra_info = []
        for i in range(4, len(row)):
            if row[i] and row[i].strip():
                extra_info.append(row[i].strip())
        
        if extra_info:
            item['extra_info'] = ', '.join(extra_info)
        
        item['row_number'] = str(row_num)
        data.append(item)
    
    return data
```

## Best Practices

1. **Error Handling**: Always wrap API calls in try-except blocks
2. **Input Validation**: Validate and sanitize user inputs
3. **Rate Limiting**: Implement rate limiting for public APIs
4. **Logging**: Add logging for debugging and monitoring
5. **Configuration**: Use environment variables for configuration

## Related Skills

- [public-google-sheets-access](skill_view?name=public-google-sheets-access) - Access Google Sheets without OAuth
- [hermes-bag-price-check](skill_view?name=hermes-bag-price-check) - Example of data query implementation
- [google-workspace](skill_view?name=google-workspace) - Full Google Workspace integration

This skill provides a quick way to create web interfaces for data querying, perfect for internal tools, dashboards, and user-friendly data access.