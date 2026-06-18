# 🌿 AyuSutra — Ayurvedic Health Portal & Holistic Diagnostic Platform

AyuSutra is a production-grade web application that blends the ancient wisdom of Ayurveda with modern web technology. Built as a FastAPI back-end serving dynamic responsive front-ends, it integrates Firestore and Firebase Storage for real-time content management, user-lead capture, and comprehensive practitioner analytics.

---

## 🛠️ Technology Stack

*   **Framework:** [FastAPI](https://fastapi.tiangolo.com/) (Python 3.10+)
*   **Database:** Cloud Firestore (NoSQL, Serverless)
*   **Media Storage:** Firebase Cloud Storage (profile pictures & media uploads)
*   **Deployment:** Vercel (Serverless Python runtime)
*   **Frontend:** Vanilla HTML5, CSS3, & Modern Javascript (Dynamic Charts with Chart.js, PDF generation via jsPDF, Excel sheets via XLSX)
*   **Authentication & Security:** JWT (JSON Web Tokens), IP hashing for rate limiting, and automated security response headers.

---

## 🌟 Key Features

### 1. Interactive Ayurvedic Assessments
*   Accessed via the `/assessments` route (handled in [templates/assess.html](file:///c:/Users/sripa/OneDrive/Desktop/final_version/templates/assess.html) and [static/js/assess.js](file:///c:/Users/sripa/OneDrive/Desktop/final_version/static/js/assess.js)).
*   Users take a comprehensive Ayurvedic constitutional analysis (e.g., Body Wisdom assessment).
*   Tracks user answers in real-time, compiles scores, identifies risk categories, and safely persists leads to Firestore.

### 2. Digital Consultation System
*   Accessible at the `/consult` route (defined in [templates/consult.html](file:///c:/Users/sripa/OneDrive/Desktop/final_version/templates/consult.html)).
*   Standardized medical consultation requests for chronic ailments like **Diabetes, Thyroid, Skin Disease, Eye Disease, Hair Disease, Body Disease, and Arthritis**.
*   Built-in form sanitization and schema verification using Pydantic models.

### 3. Integrated Admin Dashboard
*   Located at the `/admin` portal (rendered via [templates/admin.html](file:///c:/Users/sripa/OneDrive/Desktop/final_version/templates/admin.html) and controlled by [static/js/admin.js](file:///c:/Users/sripa/OneDrive/Desktop/final_version/static/js/admin.js)).
*   **Analytics Panel:** Visualizes visitor page-views, unique user volumes, and daily trends using Chart.js.
*   **Lead Conversion Management:** Filters leads by risk levels (High, Moderate, Low) or assessment categories. Includes quick action buttons (`✉ Email` or `📞 Call`) to instantly contact high-risk leads.
*   **Data Export Engine:** Generates and downloads leads reports in CSV, Microsoft Excel (.xlsx), or PDF format on the fly.
*   **Content Management System (CMS):** Add, update, and remove doctor profiles (up to 10 slots with image upload fallback) and upcoming health programs.

---

## 🏗️ System Architecture

```mermaid
graph TD
    Client[Client Browser / Desktop] -->|HTTPS Requests| Vercel[Vercel Serverless Gateway]
    Vercel -->|FastAPI Routing| FastAPI[FastAPI Web Server / main.py]
    FastAPI -->|JWT & Security Check| AdminAuth[Verify JWT / Rate Limit]
    FastAPI -->|Service Account Cert| Firestore[Firebase Cloud Firestore]
    FastAPI -->|Media Binary Stream| Storage[Firebase Storage Bucket]
    
    subgraph Frontend Logic
        style Client fill:#f9f,stroke:#333,stroke-width:2px
        Client -->|Interactive Charting| ChartJS[Chart.js Engine]
        Client -->|Diagnostic Engine| AssessJS[assess.js & features.js]
    end
    
    subgraph Data Layer
        style Firestore fill:#ff9,stroke:#333,stroke-width:2px
        style Storage fill:#ff9,stroke:#333,stroke-width:2px
        Firestore -->|Unified Schema| Leads[(assessment_leads Collection)]
        Firestore -->|Unified Schema| Consult[(consultations Collection)]
        Storage -->|Profile Uploads| Doctors[doctors/ Directory]
    end
```

---

## 🔒 Security & Performance Features

*   **Brute-Force Rate Limiting:** The admin login `/api/admin/verify` employs IP-hash-based tracking. 5 consecutive failed attempts trigger an automated **15-minute lock-out** stored directly in the `login_attempts` Firestore document.
*   **IP Anonymization:** For GDPR compliance and user privacy, visitor IP addresses logged under visitor tracking are anonymized by masking the last octet (e.g., `192.168.1.100` becomes `192.168.1.xxx`) before saving.
*   **OWASP Security Headers:** The server automatically injects strict security headers including `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `X-XSS-Protection: 1; mode=block`, and HSTS (Strict-Transport-Security) in production mode.
*   **JWT Sessions:** Authorization relies on secure HS256-signed JSON Web Tokens with a 24-hour expiration duration.

---

## 📂 Project Directory Structure

```
final_version/
│
├── static/                         # Static assets directory
│   ├── css/                        # Compiled page-specific styles
│   │   ├── admin.css               # Styling for practitioner dashboard
│   │   ├── assess.css              # Styling for diagnostic test cards
│   │   ├── style.css               # Global theme styles
│   │   └── ...
│   ├── js/                         # Frontend application scripts
│   │   ├── admin.js                # Core JS logic for dashboards & exports
│   │   ├── assess.js               # Multi-step assessment logic
│   │   └── ...
│   └── img/                        # Shared images & local upload fallback
│
├── templates/                      # Jinja2 HTML Templates
│   ├── admin.html                  # Secure Practitioner Dashboard
│   ├── assess.html                 # Constitutional assessment form
│   ├── consult.html                # Ayurvedic treatment booking form
│   ├── index.html                  # Landing page and home page
│   ├── error.html                  # Thematic Ayurvedic error layouts
│   └── ...
│
├── main.py                         # Principal application API code & endpoints
├── migrate_collections.py           # Database migration & consolidation utility
├── requirements.txt                # System Python packages list
├── vercel.json                     # Vercel Serverless configuration schema
├── firestore.rules                 # Security rules configuration for Firestore
└── storage.rules                   # Rules for Firebase storage upload limits
```

---

## ⚙️ Environment Variables

Prepare a `.env` file in the root directory (based on [.env.example](file:///c:/Users/sripa/OneDrive/Desktop/final_version/.env.example)):

| Variable | Description | Example / Default |
| :--- | :--- | :--- |
| `ENVIRONMENT` | Target environment. Activates HSTS in production. | `development` or `production` |
| `ALLOWED_ORIGINS` | Comma-separated list of allowed CORS domains. | `https://ayusutra.in,http://localhost:8000` |
| `ADMIN_PIN` | The PIN used to access the `/admin` workspace. | `ayusutra2025` |
| `JWT_SECRET` | Secret key used to sign practitioner session tokens. | *Run `python -c "import secrets; print(secrets.token_urlsafe(32))"` to generate one.* |
| `FIREBASE_STORAGE_BUCKET` | The cloud storage bucket address. | `ayusutra-ba726.appspot.com` |
| `FIREBASE_SERVICE_ACCOUNT_JSON` | The flattened service-account JSON key (required for production). | `{"type": "service_account", ...}` |

---

## 🚀 Installation & Local Development

### 1. Prerequisites
Ensure you have **Python 3.10+** installed on your machine.

### 2. Setup Code & Dependencies
```bash
# Navigate to the workspace
cd final_version

# Create virtual environment
python -m venv venv
venv\Scripts\activate      # On Windows
source venv/bin/activate   # On macOS/Linux

# Install dependencies
pip install -r requirements.txt
```

### 3. Setup Firebase Service Account
Download your service account credentials file from the Firebase Console:
1. Navigate to **Project Settings > Service Accounts**.
2. Click **Generate New Private Key**.
3. Save the JSON file in the project directory as:
   `abhaya-ba726-firebase-adminsdk-fbsvc-0e2be586b8.json` (or configure `FIREBASE_SERVICE_ACCOUNT_JSON` in your `.env` file).

### 4. Run the Dev Server
```bash
python main.py
```
Or run directly via uvicorn:
```bash
uvicorn main:app --reload
```
The server will boot up at **[http://localhost:8000](http://localhost:8000)**.

---

## 💾 Database Collections & Consolidation

AyuSutra utilizes a unified flat-collection model rather than creating dynamic patient-specific collections. This enforces tight database security, makes Firestore rules straightforward, and reduces Firestore read/write billing costs.

### Collections Used:
*   `consultations`: Stores all patient consultation forms and history.
*   `assessment_leads`: Stores assessment submissions, scores, and patient contacts.
*   `page_visits`: Stores anonymized traffic stats.
*   `doctors` / `programs`: Dynamic data tables managed via the Admin CMS panel.

### Migrating Legacy Dynamic Collections
If you are upgrading from an older version that stored assessments/consultations in dynamic user-named collections, run the migration script [migrate_collections.py](file:///c:/Users/sripa/OneDrive/Desktop/final_version/migrate_collections.py):

```bash
# Execute the consolidation script
python migrate_collections.py
```
> [!WARNING]
> This command will query all non-system root collections, parse their structures, import them into the unified `consultations` and `assessment_leads` collections, and permanently delete the old dynamic collections to clean up your Firestore workspace. Ensure you type `YES` only after backing up critical production documents.

---

## 📦 Vercel Deployment

Deploying is pre-configured via the [vercel.json](file:///c:/Users/sripa/OneDrive/Desktop/final_version/vercel.json) configuration.

1. Install Vercel CLI:
   ```bash
   npm install -g vercel
   ```
2. Run Vercel deploy:
   ```bash
   vercel
   ```
3. Set your environment variables in the Vercel Dashboard (especially `FIREBASE_SERVICE_ACCOUNT_JSON` as a flattened string and `JWT_SECRET`).
4. To link rules to production, deploy security rules using Firebase CLI:
   ```bash
   firebase deploy --only firestore:rules,storage:rules
   ```

---

## 🌿 Thematic Philosophy

AyuSutra balances modern API routing with an aesthetic respect for nature. Standard application errors are intercepted and wrapped in beautiful card designs containing wisdom quotes from classical text sources:
*   **401 Unauthorized:** *Charaka Samhita* ("The wise protect their knowledge as they protect their health...")
*   **404 Not Found:** *Sushruta Samhita* ("When one path closes, nature always opens another...")
*   **500 System Error:** *Charaka Samhita* ("Balance is the foundation of health — for the body, the mind, and all systems of life...")
