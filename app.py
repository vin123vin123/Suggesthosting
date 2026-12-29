import os
import re
import requests
from flask import Flask, request, render_template_string, Response
from pymongo import MongoClient

# Read secrets safely from Render Environment Variables
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", " ").strip()
MONGO_URI = os.environ.get("MONGO_URI", " ").strip()
CUSTOM_DOMAIN = os.environ.get("CUSTOM_DOMAIN", " ").strip().lower()  # e.g., yourname.freeddns.org

app = Flask(__name__)

# Connect to MongoDB Atlas
client = MongoClient(MONGO_URI)
db = client["ai_web_host"]
sites_collection = db["websites"]

BUILDER_PAGE = """
<!DOCTYPE html>
<html>
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI Multi-User Website Host</title>
    <style>
        body { font-family: sans-serif; max-width: 650px; margin: 30px auto; padding: 0 16px; background: #f9fafb; color: #111827; }
        .card { background: white; padding: 22px; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); margin-bottom: 20px; }
        label { font-weight: bold; display: block; margin-top: 14px; }
        input, textarea, button { width: 100%; margin-top: 8px; padding: 12px; box-sizing: border-box; border-radius: 6px; border: 1px solid #d1d5db; font-size: 16px; }
        button { background: #2563eb; color: white; border: none; cursor: pointer; font-weight: bold; margin-top: 18px; }
        button:hover { background: #1d4ed8; }
        .site-item { display: flex; justify-content: space-between; align-items: center; padding: 10px 0; border-bottom: 1px solid #e5e7eb; }
        .site-item:last-child { border-bottom: none; }
        .links a { margin-left: 12px; text-decoration: none; color: #2563eb; font-weight: bold; font-size: 14px; }
        .badge { background: #dcfce7; color: #166534; padding: 4px 8px; border-radius: 4px; font-size: 12px; }
    </style>
</head>
<body>
    <div class="card">
        <h2>AI Website Builder & Cloud Host</h2>
        {% if custom_domain %}
        <p><span class="badge">Wildcard Subdomains Active: *.{{ custom_domain }}</span></p>
        {% endif %}
        <form method="POST" action="/ai-build">
            <label>Choose Subdomain Name:</label>
            <input type="text" name="subdomain" placeholder="e.g. alex" pattern="[a-zA-Z0-9-]+" required>
            
            <label>Describe Your Website:</label>
            <textarea name="prompt" rows="4" placeholder="Create a modern portfolio for a photographer with dark mode" required></textarea>
            
            <button type="submit">Generate & Publish Website</button>
        </form>
    </div>

    {% if sites %}
    <div class="card">
        <h3>Hosted Websites (MongoDB Cloud)</h3>
        {% for name in sites %}
        <div class="site-item">
            <strong>{{ name }}</strong>
            <div class="links">
                {% if custom_domain %}
                <a href="https://{{ name }}.{{ custom_domain }}" target="_blank">Subdomain</a>
                {% endif %}
                <a href="/site/{{ name }}" target="_blank">Open Site</a>
                <a href="/code/{{ name }}">View / Edit Code</a>
            </div>
        </div>
        {% endfor %}
    </div>
    {% endif %}
</body>
</html>
"""

CODE_VIEWER_PAGE = """
<!DOCTYPE html>
<html>
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Code Inspector - {{ subdomain }}</title>
    <style>
        body { font-family: sans-serif; max-width: 800px; margin: 20px auto; padding: 0 16px; background: #f9fafb; }
        textarea { width: 100%; height: 420px; font-family: monospace; font-size: 13px; padding: 12px; box-sizing: border-box; border-radius: 6px; border: 1px solid #cbd5e1; }
        .actions { margin-top: 12px; display: flex; flex-wrap: wrap; gap: 10px; }
        button, .btn { padding: 10px 16px; border-radius: 6px; font-weight: bold; text-decoration: none; border: none; cursor: pointer; font-size: 14px; }
        .save-btn { background: #16a34a; color: white; }
        .view-btn { background: #2563eb; color: white; }
        .back-btn { background: #e5e7eb; color: #111827; }
    </style>
</head>
<body>
    <h2>HTML Source for: {{ subdomain }}</h2>
    <p>Stored permanently in MongoDB Atlas ({{ char_count }} characters)</p>
    <form method="POST" action="/code/{{ subdomain }}">
        <textarea name="html_code">{{ html_code }}</textarea>
        <div class="actions">
            <button type="submit" class="save-btn">Save Changes to Cloud</button>
            <a href="/site/{{ subdomain }}" target="_blank" class="btn view-btn">Preview Site</a>
            <a href="/" class="btn back-btn">← Back Home</a>
        </div>
    </form>
</body>
</html>
"""

def get_working_model():
    list_url = "https://googleapis.com"
    res = requests.get(list_url, headers={"x-goog-api-key": GEMINI_API_KEY}, timeout=15)
    if res.ok:
        for m in res.json().get("models", []):
            if "generateContent" in m.get("supportedGenerationMethods", []):
                name = m["name"].replace("models/", "")
                if "flash" in name or "helium" in name:
                    return name
    return "gemini-3.8-flash"

def generate_website_code(user_prompt):
    base = "https://googleapis.com"
    model_name = "gemini-3.8-flash"
    url = f"{base}/v1beta/models/{model_name}:generateContent"
    
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_API_KEY
    }
    
    payload = {
        "systemInstruction": {
            "parts": [{
                "text": (
                    "You are an expert web developer. Return ONLY a complete, valid "
                    "single-file HTML document with embedded CSS and JavaScript. "
                    "Never hide content with opacity: 0 or display: none on initial load. "
                    "Do not rely on external CSS/JS libraries that might fail to load. "
                    "Do not include markdown formatting, backticks, or explanations."
                )
            }]
        },
        "contents": [{
            "parts": [{"text": user_prompt}]
        }],
        "generationConfig": {
            "maxOutputTokens": 8192
        }
    }
    
    response = requests.post(url, json=payload, headers=headers, timeout=60)
    
    if response.status_code == 404:
        fallback_model = get_working_model()
        url = f"{base}/v1beta/models/{fallback_model}:generateContent"
        response = requests.post(url, json=payload, headers=headers, timeout=60)
        
    if not response.ok:
        raise Exception(f"HTTP {response.status_code}: {response.text}")
    
    data = response.json()
    candidate = data["candidates"][0]
    
    if "content" not in candidate or "parts" not in candidate["content"]:
        reason = candidate.get("finishReason", "UNKNOWN")
        raise Exception(f"AI returned empty content (Finish reason: {reason})")
        
    raw_text = candidate["content"]["parts"][0]["text"]
    
    match = re.search(r'(<!DOCTYPE html>.*</html>|<html.*</html>)', raw_text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
        
    clean_html = raw_text.replace("```html", "").replace("```", "").strip()
    if "</html>" not in clean_html.lower():
        clean_html += "\n</body></html>"
        
    return clean_html

@app.route("/")
def index():
    host = request.host.split(":")[0].lower()
    parts = host.split(".")
    
    # Route wildcard subdomains (e.g., alex.yourname.freeddns.org)
    if CUSTOM_DOMAIN and host.endswith("." + CUSTOM_DOMAIN) and parts[0] != "www":
        subdomain = parts[0]
        doc = sites_collection.find_one({"_id": subdomain})
        if not doc:
            return f"<h3>No website found for '{subdomain}'</h3><a href='https://{CUSTOM_DOMAIN}'>Create one here</a>", 404
        return Response(doc["html"], mimetype="text/html")

    # Fetch list of all saved subdomain names from MongoDB
    all_sites = [doc["_id"] for doc in sites_collection.find({}, {"_id": 1})]
    return render_template_string(BUILDER_PAGE, sites=all_sites, custom_domain=CUSTOM_DOMAIN)

@app.route("/site/<subdomain>")
def serve_path_site(subdomain):
    doc = sites_collection.find_one({"_id": subdomain.lower()})
    if not doc:
        return f"<h3>No website found for '{subdomain}'</h3><a href='/'>Create one here</a>", 404
    return Response(doc["html"], mimetype="text/html")

@app.route("/code/<subdomain>", methods=["GET", "POST"])
def view_or_edit_code(subdomain):
    sub = subdomain.lower()
    doc = sites_collection.find_one({"_id": sub})
    if not doc:
        return f"<h3>No website found for '{sub}'</h3><a href='/'>← Back Home</a>", 404

    if request.method == "POST":
        updated_html = request.form["html_code"]
        sites_collection.update_one({"_id": sub}, {"$set": {"html": updated_html}})
        doc["html"] = updated_html

    return render_template_string(
        CODE_VIEWER_PAGE,
        subdomain=sub,
        html_code=doc["html"],
        char_count=len(doc["html"])
    )

@app.route("/ai-build", methods=["POST"])
def ai_build():
    subdomain = re.sub(r'[^a-z0-9-]', '', request.form["subdomain"].strip().lower())
    prompt = request.form["prompt"]

    if not subdomain:
        return "<h3>Invalid subdomain name</h3><a href='/'>← Back</a>", 400

    try:
        generated_html = generate_website_code(prompt)
        
        # Upsert (insert or overwrite) in MongoDB Atlas
        sites_collection.update_one(
            {"_id": subdomain},
            {"$set": {"html": generated_html}},
            upsert=True
        )
        
        path_url = f"/site/{subdomain}"
        code_url = f"/code/{subdomain}"
        sub_link_html = ""
        if CUSTOM_DOMAIN:
            sub_url = f"https://{subdomain}.{CUSTOM_DOMAIN}"
            sub_link_html = f'Subdomain link: {sub_url}'
        
            return f"""

Website Published to Cloud!
>{sub_link_html}
Direct link: Preview Website
Inspect / Edit HTML: View / Edit Code
← Back to Dashboard

"""
    except Exception as e:
    	
    	return f"Error generating website:{str(e)}← Try again", 500
if __name__ == "__main__":
	port = int(os.environ.get("PORT", 5000))
	app.run(host="0.0.0.0", port=port)
