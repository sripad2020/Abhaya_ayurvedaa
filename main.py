import os
import re
import uuid
import shutil
import logging
import json
import hashlib
from datetime import datetime, timezone, timedelta
from typing import Optional, Literal
import jwt
import secrets
import asyncio
import firebase_admin
from firebase_admin import credentials, firestore, storage
from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, field_validator


BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
_CERT_PATH = os.path.join(BASE_DIR, 'abhaya-ba726-firebase-adminsdk-fbsvc-0e2be586b8.json')

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
)
logger = logging.getLogger('ayusutra')

# Initialize Firebase Admin SDK (DevSecOps best practice: load credentials from environment in production)
firebase_json = os.getenv('FIREBASE_SERVICE_ACCOUNT_JSON')
storage_bucket = os.getenv('FIREBASE_STORAGE_BUCKET')

cred_path = None
if os.path.exists(_CERT_PATH):
    cred_path = _CERT_PATH

if firebase_json:
    try:
        if not firebase_admin._apps:
            cred_dict = json.loads(firebase_json)
            cred = credentials.Certificate(cred_dict)
            if not storage_bucket:
                storage_bucket = f"{cred_dict.get('project_id', 'abhaya-4be2c')}.appspot.com"
            firebase_admin.initialize_app(cred, {'storageBucket': storage_bucket})
            logger.info('🔥 Firebase initialized from env. Storage bucket: %s', storage_bucket)
    except Exception as e:
        logger.critical('❌ Firebase init FAILED from env: %s', e, exc_info=True)
        raise
elif cred_path:
    try:
        if not firebase_admin._apps:
            cred = credentials.Certificate(cred_path)
            if not storage_bucket:
                with open(cred_path) as f:
                    cred_dict = json.load(f)
                    storage_bucket = f"{cred_dict.get('project_id', 'abhaya-4be2c')}.appspot.com"
            firebase_admin.initialize_app(cred, {'storageBucket': storage_bucket})
            logger.info('🔥 Firebase initialized from local certificate file: %s. Storage bucket: %s', os.path.basename(cred_path), storage_bucket)
    except Exception as e:
        logger.critical('❌ Firebase init FAILED from local file: %s', e, exc_info=True)
        raise
else:
    logger.warning('Firebase service-account key not found at %s or env FIREBASE_SERVICE_ACCOUNT_JSON.', _CERT_PATH)

db = firestore.client()
ENVIRONMENT = os.getenv('ENVIRONMENT', 'development')
ALLOWED_ORIGINS = os.getenv(
    'ALLOWED_ORIGINS',
    'http://localhost,http://localhost:8000,http://127.0.0.1:8000,'
    'https://ayusutra.in,https://www.ayusutra.in'
).split(',')
ADMIN_PIN = os.getenv('ADMIN_PIN', 'ayusutra2025')

JWT_SECRET = os.getenv('JWT_SECRET')
if not JWT_SECRET:
    JWT_SECRET = secrets.token_urlsafe(32)
    logger.warning('⚠️ JWT_SECRET environment variable is missing. Generated a random runtime secret. '
                   'This will invalidate active admin sessions on serverless cold starts!')

# Collections that are NOT patient-name collections
SYSTEM_COLLECTIONS = {
    'page_visits', 'consultations',
    'media_articles', 'media_blogs', 'media_videos', 'media_testimonials',
    'doctors', 'programs', 'assessment_leads',
}

def verify_admin_token(authorization: str = Header(None)):
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(status_code=401, detail='Unauthorized')
    token = authorization.split(' ')[1]
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=['HS256'])
        if payload.get('role') != 'admin':
            raise HTTPException(status_code=403, detail='Forbidden')
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail='Token expired')
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail='Invalid token')

app = FastAPI(
    title='AyuSutra',
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

# ── CORS ──────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=['GET', 'POST', 'DELETE', 'PATCH'],
    allow_headers=['*'],
)

# ── SECURITY HEADERS ──────────────────────────────────────────
@app.middleware('http')
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options']        = 'SAMEORIGIN'
    response.headers['X-XSS-Protection']       = '1; mode=block'
    response.headers['Referrer-Policy']         = 'strict-origin-when-cross-origin'
    if ENVIRONMENT == 'production':
        response.headers['Strict-Transport-Security'] = 'max-age=63072000; includeSubDomains'
    return response


TRACKED_PAGES = {'/', '/home', '/consult', '/assessments', '/about-us', '/media'}

def _save_visit(path, ip, ua):
    try:
        db.collection('page_visits').add({
            'page':       path,
            'ip':         ip,
            'user_agent': ua,
            'timestamp':  datetime.now(timezone.utc).isoformat(),
        })
    except Exception as e:
        logger.warning('Visitor tracking failed: %s', e)

@app.middleware('http')
async def track_visitors(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path in TRACKED_PAGES and request.method == 'GET':
        try:
            ip_raw  = request.headers.get('x-forwarded-for', request.client.host or 'unknown')
            ip      = ip_raw.split(',')[0].strip()
            # Anonymize last octet
            parts   = ip.split('.')
            if len(parts) == 4:
                ip = '.'.join(parts[:3]) + '.xxx'
            ua = request.headers.get('user-agent', '')[:200]
            asyncio.create_task(asyncio.to_thread(_save_visit, path, ip, ua))
        except Exception as e:
            logger.warning('Visitor tracking scheduling failed: %s', e)
    return response

# ── STATIC FILES & TEMPLATES ──────────────────────────────────
app.mount('/static', StaticFiles(directory=os.path.join(BASE_DIR, 'static')), name='static')
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, 'templates'))

# ── PYDANTIC MODELS ───────────────────────────────────────────
VALID_DISEASES = {
    'Diabetes', 'Thyroid', 'Skin Disease',
    'Eye Disease', 'Hair Disease', 'Body Disease',
    'Arthritis',
}
EMAIL_RE = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')


class ConsultationRequest(BaseModel):
    name:    str = Field(..., min_length=2, max_length=80)
    age:     int = Field(..., ge=1, le=120)
    sex:     str = Field(..., min_length=1, max_length=20)
    disease: str = Field(..., min_length=1, max_length=100)
    email:   str = Field(..., min_length=3, max_length=120)
    message: Optional[str] = Field(default='', max_length=1000)

    @field_validator('name', mode='before')
    @classmethod
    def sanitize_name(cls, v):
        v = str(v).strip()[:80]
        if not v or v.isdigit():
            raise ValueError('Name must contain at least one letter.')
        return v

    @field_validator('age', mode='before')
    @classmethod
    def coerce_age(cls, v):
        try:
            return int(v)
        except (TypeError, ValueError):
            raise ValueError('Age must be a whole number between 1 and 120.')

    @field_validator('sex', mode='before')
    @classmethod
    def sanitize_sex(cls, v):
        v = str(v).strip()
        if v not in {'Male', 'Female', 'Other'}:
            raise ValueError('Sex must be Male, Female, or Other.')
        return v

    @field_validator('disease', mode='before')
    @classmethod
    def sanitize_disease(cls, v):
        v = str(v).strip()
        if v not in VALID_DISEASES:
            raise ValueError(f'Disease must be one of: {", ".join(sorted(VALID_DISEASES))}.')
        return v

    @field_validator('email', mode='before')
    @classmethod
    def sanitize_email(cls, v):
        v = str(v).strip()[:120]
        if not EMAIL_RE.match(v):
            raise ValueError('Please enter a valid email address.')
        return v

    @field_validator('message', mode='before')
    @classmethod
    def sanitize_message(cls, v):
        if v is None:
            return ''
        return str(v).strip()[:1000]


class MediaPost(BaseModel):
    type:         Literal['testimonial', 'video', 'blog']
    title:        str = Field(..., min_length=2, max_length=200)
    content:      str = Field(..., min_length=5, max_length=5000)
    author:       Optional[str] = Field(default='AyuSutra Team', max_length=100)
    # Testimonial-specific
    patient_name: Optional[str] = Field(default='', max_length=100)
    condition:    Optional[str] = Field(default='', max_length=100)
    rating:       Optional[int] = Field(default=5, ge=1, le=5)
    location:     Optional[str] = Field(default='', max_length=100)
    # Video-specific
    video_url:    Optional[str] = Field(default='', max_length=500)
    # Blog-specific
    category:     Optional[str] = Field(default='', max_length=80)
    cover_image:  Optional[str] = Field(default='', max_length=500)
    read_time:    Optional[str] = Field(default='', max_length=30)


class DoctorPost(BaseModel):
    name:           str = Field(..., min_length=2, max_length=100)
    specialization: str = Field(..., min_length=2, max_length=200)
    work_summary:   str = Field(..., min_length=5, max_length=2000)


class AssessmentLead(BaseModel):
    contact:        str = Field(..., min_length=3, max_length=120)  # email or phone
    assessment:     str = Field(..., min_length=2, max_length=100)  # assessment name
    result_summary: Optional[str] = Field(default='', max_length=2000)
    score:          Optional[str] = Field(default='', max_length=50)
    risk_level:     Optional[str] = Field(default='', max_length=30)

    @field_validator('contact', mode='before')
    @classmethod
    def validate_contact(cls, v):
        v = str(v).strip()[:120]
        phone_re = re.compile(r'^[+]?[0-9]{7,15}$')
        if EMAIL_RE.match(v) or phone_re.match(v.replace(' ', '').replace('-', '')):
            return v
        raise ValueError('Please enter a valid email address or phone number.')


class ProgramPost(BaseModel):
    title:             str = Field(..., min_length=2, max_length=200)
    description:       str = Field(..., min_length=5, max_length=5000)
    date:              Optional[str] = Field(default='', max_length=30)
    time:              Optional[str] = Field(default='', max_length=30)
    location:          Optional[str] = Field(default='', max_length=200)
    image_url:         Optional[str] = Field(default='', max_length=500)
    registration_link: Optional[str] = Field(default='', max_length=500)


class AdminPinVerify(BaseModel):
    pin: str


# ── DOCTOR & PROGRAM SLOT CONFIG ──────────────────────────────
DOCTOR_SLOTS  = [f'doctor{i}' for i in range(1, 11)]   # max 10 doctors
PROGRAM_SLOTS = [f'program{i}' for i in range(1, 11)]  # max 10 programs
ALLOWED_IMAGE_TYPES = {'image/jpeg', 'image/png', 'image/webp', 'image/gif'}
DOCTOR_IMG_DIR = os.path.join(BASE_DIR, 'static', 'img', 'doctors')
try:
    os.makedirs(DOCTOR_IMG_DIR, exist_ok=True)
except Exception as e:
    logger.warning("Could not create local doctor image directory (read-only filesystem on serverless?): %s", e)



@app.get('/', response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse('index.html', {'request': request})

@app.get('/home', response_class=HTMLResponse)
async def home_page(request: Request):
    return templates.TemplateResponse('index.html', {'request': request})

@app.get('/about-us', response_class=HTMLResponse)
async def about_us(request: Request):
    return templates.TemplateResponse('index.html', {'request': request})

@app.get('/assessments', response_class=HTMLResponse)
async def assessments_page(request: Request):
    return templates.TemplateResponse('assess.html', {'request': request})

# Legacy aliases — redirect to canonical /assessments
@app.get('/assess', response_class=HTMLResponse)
async def assess_redirect(request: Request):
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url='/assessments', status_code=301)

@app.get('/features', response_class=HTMLResponse)
async def features_redirect(request: Request):
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url='/assessments', status_code=301)

@app.get('/body-wisdom', response_class=HTMLResponse)
async def body_wisdom_redirect(request: Request):
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url='/assessments', status_code=301)

@app.get('/consult', response_class=HTMLResponse)
async def consult_page(request: Request):
    return templates.TemplateResponse('consult.html', {'request': request})

@app.get('/media', response_class=HTMLResponse)
async def media_page(request: Request):
    return templates.TemplateResponse('media.html', {'request': request})

@app.get('/admin', response_class=HTMLResponse)
async def admin_page(request: Request):
    return templates.TemplateResponse('admin.html', {'request': request})

# ── HEALTH CHECK ──────────────────────────────────────────────
@app.get('/health')
async def health_check():
    return {'status': 'ok', 'service': 'AyuSutra'}

def _sanitise_contact_collection(contact: str) -> str:
    """Turn a phone/email into a safe Firestore collection name."""
    # Replace chars that Firestore doesn't allow in collection IDs
    safe = re.sub(r'[/\\#$\[\]]', '_', contact.strip())[:100]
    return safe or 'unknown'

# ── ASSESSMENT LEAD CAPTURE (legacy — initial contact save) ───
@app.post('/api/assessment-lead')
async def save_assessment_lead(request: Request):
    """Save the initial contact capture (before test is taken)."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={'success': False, 'detail': 'Invalid JSON body.'})

    try:
        lead = AssessmentLead(**body)
    except Exception as exc:
        errors = []
        if hasattr(exc, 'errors'):
            for err in exc.errors():
                loc   = err.get('loc', ())
                field = str(loc[-1]) if loc else 'general'
                raw   = err.get('msg', 'Invalid value.')
                errors.append({'field': field, 'message': raw.removeprefix('Value error, ')})
        else:
            errors = [{'field': 'general', 'message': str(exc)}]
        return JSONResponse(status_code=422, content={'success': False, 'errors': errors})

    now_iso = datetime.now(timezone.utc).isoformat()
    doc_data = {
        'contact':        lead.contact,
        'assessment':     lead.assessment,
        'result_summary': lead.result_summary or '',
        'score':          lead.score or '',
        'risk_level':     lead.risk_level or '',
        'submitted_at':   now_iso,
    }

    try:
        # Flat index for admin queries
        db.collection('assessment_leads').add(doc_data)
        logger.info('✅ Assessment lead saved → assessment=%s', lead.assessment)
        return JSONResponse(status_code=200, content={'success': True, 'message': 'Saved successfully.'})
    except Exception as exc:
        logger.error('❌ Assessment lead save failed: %s', exc, exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'detail': 'Could not save. Please try again.'})


# ── ASSESSMENT RESULT SAVE (unified collection for cost and security) ──
@app.post('/api/assessment-result')
async def save_assessment_result(request: Request):
    """Save a completed assessment result.
    Saves assessment results securely in the single flat 'assessment_leads' collection.
    """
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={'success': False, 'detail': 'Invalid JSON body.'})

    try:
        lead = AssessmentLead(**body)
    except Exception as exc:
        errors = []
        if hasattr(exc, 'errors'):
            for err in exc.errors():
                loc   = err.get('loc', ())
                field = str(loc[-1]) if loc else 'general'
                raw   = err.get('msg', 'Invalid value.')
                errors.append({'field': field, 'message': raw.removeprefix('Value error, ')})
        else:
            errors = [{'field': 'general', 'message': str(exc)}]
        return JSONResponse(status_code=422, content={'success': False, 'errors': errors})

    now_iso = datetime.now(timezone.utc).isoformat()
    doc_data = {
        'contact':        lead.contact,
        'assessment':     lead.assessment,
        'result_summary': lead.result_summary or '',
        'score':          lead.score or '',
        'risk_level':     lead.risk_level or '',
        'submitted_at':   now_iso,
    }

    try:
        # Save assessment results securely in the single flat collection
        db.collection('assessment_leads').add(doc_data)
        logger.info('✅ Assessment result saved → contact=%s assessment=%s', lead.contact, lead.assessment)
        return JSONResponse(status_code=200, content={'success': True, 'message': 'Result saved successfully.'})
    except Exception as exc:
        logger.error('❌ Assessment result save failed: %s', exc, exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'detail': 'Could not save. Please try again.'})


# ── ADMIN PIN VERIFY WITH BRUTE FORCE RATE LIMITING ────────────
def _hash_ip(ip: str) -> str:
    return hashlib.sha256(ip.encode('utf-8')).hexdigest()

@app.post('/api/admin/verify')
async def verify_admin(body: AdminPinVerify, request: Request):
    # Retrieve client IP
    ip_raw = request.headers.get('x-forwarded-for', request.client.host or 'unknown')
    ip = ip_raw.split(',')[0].strip()
    ip_hash = _hash_ip(ip)
    
    now = datetime.now(timezone.utc)
    lockout_duration = timedelta(minutes=15)
    max_attempts = 5
    
    # Check current lockout state for this IP hash
    attempt_ref = db.collection('login_attempts').document(ip_hash)
    attempt_doc = attempt_ref.get()
    
    if attempt_doc.exists:
        data = attempt_doc.to_dict()
        failures = data.get('failures', 0)
        last_attempt_str = data.get('last_attempt')
        if last_attempt_str:
            try:
                last_attempt = datetime.fromisoformat(last_attempt_str)
                # If currently locked out
                if failures >= max_attempts and (now - last_attempt) < lockout_duration:
                    remaining = lockout_duration - (now - last_attempt)
                    minutes_left = int(remaining.total_seconds() // 60) + 1
                    logger.warning('🚫 Blocked brute-force attempt from IP hash %s. Lockout active.', ip_hash)
                    return JSONResponse(status_code=429, content={
                        'success': False,
                        'detail': f'Too many failed attempts. Access blocked. Please try again in {minutes_left} minutes.'
                    })
                # If lockout expired, reset failures
                if (now - last_attempt) >= lockout_duration:
                    failures = 0
            except Exception as e:
                logger.error('Error parsing attempt time: %s', e)
    else:
        failures = 0

    if body.pin == ADMIN_PIN:
        # Successful login, reset failed attempts record
        if attempt_doc.exists:
            attempt_ref.delete()
        
        token = jwt.encode({
            'role': 'admin',
            'exp': now + timedelta(hours=24)
        }, JWT_SECRET, algorithm='HS256')
        logger.info('🔑 Admin successfully authenticated. IP hash: %s', ip_hash)
        return JSONResponse(status_code=200, content={'success': True, 'token': token})
    else:
        # Failed login attempt
        failures += 1
        attempt_ref.set({
            'failures': failures,
            'last_attempt': now.isoformat(),
            'ip_hash': ip_hash
        })
        logger.warning('⚠️ Failed admin login attempt #%d. IP hash: %s', failures, ip_hash)
        
        if failures >= max_attempts:
            return JSONResponse(status_code=429, content={
                'success': False,
                'detail': 'Too many failed attempts. Access blocked for 15 minutes.'
            })
            
        remaining_attempts = max_attempts - failures
        return JSONResponse(status_code=401, content={
            'success': False,
            'detail': f'Incorrect PIN. {remaining_attempts} attempts remaining.'
        })


# ── CONSULTATION SUBMIT ───────────────────────────────────────
@app.post('/consult')
async def submit_consultation(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={'success': False, 'detail': 'Invalid JSON body.'})

    try:
        data = ConsultationRequest(**body)
    except Exception as exc:
        errors = []
        if hasattr(exc, 'errors'):
            for err in exc.errors():
                loc   = err.get('loc', ())
                field = str(loc[-1]) if loc else 'general'
                raw   = err.get('msg', 'Invalid value.')
                errors.append({'field': field, 'message': raw.removeprefix('Value error, ')})
        else:
            errors = [{'field': 'general', 'message': str(exc)}]
        logger.warning('Validation failed: %s', errors)
        return JSONResponse(status_code=422, content={'success': False, 'errors': errors})

    doc_data = {
        'name':         str(data.name),
        'age':          int(data.age),
        'sex':          str(data.sex),
        'disease':      str(data.disease),
        'email':        str(data.email),
        'message':      str(data.message) if data.message else '',
        'submitted_at': datetime.now(timezone.utc).isoformat(),
    }

    try:
        # Write to unified consultations collection
        db.collection('consultations').add(doc_data)
        logger.info('✅ Consultation saved for %s regarding %s', data.name, data.disease)
    except Exception as exc:
        logger.error('❌ Firestore write failed: %s', exc, exc_info=True)
        return JSONResponse(status_code=500, content={'success': False, 'detail': 'Could not save. Please try again.'})

    return JSONResponse(status_code=200, content={
        'success': True,
        'message': f'Consultation for {data.name} regarding {data.disease} saved successfully!',
    })

# ── SLOT CONFIGURATION ───────────────────────────────────────
# Each type has its own Firestore collection + max 5 named slots.
# Testimonials use the patient/client name as the document ID.
MEDIA_SLOTS = {
    'article':     ('media_articles',     ['article1','article2','article3','article4','article5']),
    'blog':        ('media_blogs',         ['blog1','blog2','blog3','blog4','blog5']),
    'video':       ('media_videos',        ['video1','video2','video3','video4','video5']),
    'testimonial': ('media_testimonials',  None),   # doc_id = sanitised client name
}

def _sanitise_doc_id(name: str) -> str:
    """Convert a name to a safe Firestore document ID."""
    return re.sub(r'[^a-zA-Z0-9_-]', '_', name.strip())[:50] or 'client'


# ── PUBLIC MEDIA API ──────────────────────────────────────────
@app.get('/api/media')
async def get_media(type: Optional[str] = None):
    """Return up to 5 published posts per type, sorted newest-first."""
    types_to_fetch = [type] if type and type in MEDIA_SLOTS else list(MEDIA_SLOTS.keys())
    results = []
    try:
        for t in types_to_fetch:
            coll_name, _ = MEDIA_SLOTS[t]
            docs = db.collection(coll_name).stream()
            for d in docs:
                item = d.to_dict()
                if not item:          # empty/placeholder doc
                    continue
                item['id']   = d.id
                item['type'] = t
                results.append(item)
        results.sort(key=lambda x: x.get('created_at', ''), reverse=True)
        return JSONResponse(content={'success': True, 'items': results})
    except Exception as e:
        logger.error('Media fetch failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'items': []})

# ── ADMIN: CONSULTATIONS ──────────────────────────────────────
def _normalize_doc(item):
    """Convert any Firestore-native datetime fields to ISO strings for JSON safety."""
    for key in ('submitted_at', 'created_at', 'updated_at', 'timestamp'):
        val = item.get(key)
        if val is not None and not isinstance(val, str):
            try:
                item[key] = val.isoformat()
            except Exception:
                item[key] = str(val)
    return item

@app.get('/api/admin/consultations')
async def admin_consultations(limit: int = 100, disease: Optional[str] = None, _ = Depends(verify_admin_token)):
    """Retrieve consultations from the unified 'consultations' collection."""
    try:
        query_ref = db.collection('consultations')
        if disease:
            query_ref = query_ref.where('disease', '==', disease)
        
        # Order by submitted_at descending. To be 100% robust and avoid compound index errors,
        # we can fetch ordered by submitted_at, and filter by disease in memory,
        # or perform direct sorting. Since standard single-property queries work out of the box,
        # we order by submitted_at descending.
        docs = query_ref.order_by('submitted_at', direction=firestore.Query.DESCENDING).limit(limit * 2).stream()
        results = []
        for d in docs:
            item = _normalize_doc(d.to_dict())
            item['id'] = d.id
            if disease and item.get('disease') != disease:
                continue
            results.append(item)
            if len(results) >= limit:
                break
        return JSONResponse(content={'success': True, 'consultations': results, 'total': len(results)})
    except Exception as e:
        logger.error('Admin consultations fetch failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'consultations': []})

@app.get('/api/admin/visitors')
async def admin_visitors(limit: int = 200, _ = Depends(verify_admin_token)):
    try:
        docs = db.collection('page_visits') \
                 .order_by('timestamp', direction=firestore.Query.DESCENDING) \
                 .limit(limit).stream()
        results = []
        for d in docs:
            item = d.to_dict()
            item['id'] = d.id
            results.append(item)
        return JSONResponse(content={'success': True, 'visitors': results, 'total': len(results)})
    except Exception as e:
        logger.error('Admin visitors fetch failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'visitors': []})

# ── ADMIN: ANALYTICS ─────────────────────────────────────────
@app.get('/api/analytics')
async def get_analytics(days: int = 30, _ = Depends(verify_admin_token)):
    try:
        from datetime import timedelta
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()

        # Page visits in period
        visits_docs = list(
            db.collection('page_visits')
              .where('timestamp', '>=', cutoff)
              .stream()
        )
        visits = [d.to_dict() for d in visits_docs]

        total_visits  = len(visits)
        unique_ips    = len({v.get('ip', '') for v in visits})

        # Today stats
        today_str = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        today_visits = [v for v in visits if v.get('timestamp', '').startswith(today_str)]

        # Page breakdown
        from collections import Counter
        page_counts = Counter(v.get('page', '/') for v in visits)
        pages = [{'page': p, 'visits': c} for p, c in page_counts.most_common()]

        # Daily breakdown (last 14 days)
        from datetime import date, timedelta as td
        daily = []
        for i in range(min(days, 30)):
            day = (date.today() - td(days=i)).isoformat()
            day_visits = [v for v in visits if v.get('timestamp', '').startswith(day)]
            daily.append({'date': day, 'visits': len(day_visits), 'unique_users': len({v.get('ip') for v in day_visits})})
        daily.reverse()

        # Consultations by disease
        consult_docs = list(db.collection('consultations').stream())
        disease_counts = Counter(d.to_dict().get('disease', 'Other') for d in consult_docs)
        consultations_by_disease = [{'disease': k, 'count': v} for k, v in disease_counts.most_common()]

        return JSONResponse(content={
            'success':                  True,
            'total_visits':             total_visits,
            'unique_users':             unique_ips,
            'today_visits':             len(today_visits),
            'today_unique':             len({v.get('ip') for v in today_visits}),
            'pages':                    pages,
            'daily':                    daily,
            'countries':                [],   # No geo-IP service configured
            'top_referrers':            [],
            'total_consultations':      len(consult_docs),
            'consultations_by_disease': consultations_by_disease,
        })
    except Exception as e:
        logger.error('Analytics failed: %s', e, exc_info=True)
        return JSONResponse(status_code=500, content={'success': False})

# ── ADMIN: CREATE MEDIA POST (slot-based) ─────────────────────
@app.post('/api/admin/media')
async def create_media(request: Request, _ = Depends(verify_admin_token)):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={'success': False, 'detail': 'Invalid JSON.'})
    try:
        post = MediaPost(**body)
    except Exception as exc:
        return JSONResponse(status_code=422, content={'success': False, 'detail': str(exc)})

    now_iso  = datetime.now(timezone.utc).isoformat()
    doc_data = {
        'type':         post.type,
        'title':        post.title,
        'content':      post.content,
        'author':       post.author or 'AyuSutra Team',
        'patient_name': post.patient_name or '',
        'condition':    post.condition or '',
        'rating':       post.rating or 5,
        'location':     post.location or '',
        'video_url':    post.video_url or '',
        'category':     post.category or '',
        'cover_image':  post.cover_image or '',
        'read_time':    post.read_time or '',
        'status':       'published',
        'created_at':   now_iso,
    }

    coll_name, slots = MEDIA_SLOTS[post.type]

    try:
        if post.type == 'testimonial':
            # Document ID = sanitised patient/client name
            client = post.patient_name or post.author or 'client'
            doc_id = _sanitise_doc_id(client)
            db.collection(coll_name).document(doc_id).set(doc_data)
        else:
            # ── Slot rotation (max 5) ────────────────────────────
            existing_docs = {d.id: d.to_dict() for d in db.collection(coll_name).stream()}

            # Find first empty slot
            doc_id = next((s for s in slots if s not in existing_docs), None)

            if doc_id is None:
                # All 5 slots full → overwrite the oldest one
                doc_id = min(
                    slots,
                    key=lambda s: existing_docs.get(s, {}).get('created_at', ''),
                )

            db.collection(coll_name).document(doc_id).set(doc_data)
            logger.info('Media slot saved → %s / %s', coll_name, doc_id)

        return JSONResponse(status_code=201, content={'success': True, 'id': doc_id})
    except Exception as e:
        logger.error('Media post create failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'detail': 'Save failed.'})

# ── ADMIN: DELETE MEDIA POST ──────────────────────────────────
@app.delete('/api/admin/media/{post_id}')
async def delete_media(post_id: str, _ = Depends(verify_admin_token)):
    try:
        for t, (coll_name, _) in MEDIA_SLOTS.items():
            db.collection(coll_name).document(post_id).delete()
        return JSONResponse(content={'success': True})
    except Exception as e:
        logger.error('Media delete failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'detail': 'Delete failed.'})

# ── ADMIN: ALL MEDIA (including drafts) ───────────────────────
@app.get('/api/admin/media')
async def admin_get_media(limit: int = 100, _ = Depends(verify_admin_token)):
    try:
        results = []
        for t, (coll_name, _) in MEDIA_SLOTS.items():
            docs = db.collection(coll_name).stream()
            for d in docs:
                item = d.to_dict()
                if not item: continue
                item['id'] = d.id
                item['type'] = t
                results.append(item)
        results.sort(key=lambda x: x.get('created_at', ''), reverse=True)
        return JSONResponse(content={'success': True, 'items': results})
    except Exception as e:
        return JSONResponse(status_code=500, content={'success': False, 'items': []})

# ── PUBLIC: DOCTORS ───────────────────────────────────────────
@app.get('/api/doctors')
async def get_doctors():
    try:
        results = []
        for d in db.collection('doctors').stream():
            item = d.to_dict()
            if not item: continue
            item['id'] = d.id
            results.append(item)
        results.sort(key=lambda x: x.get('created_at', ''), reverse=True)
        return JSONResponse(content={'success': True, 'doctors': results})
    except Exception as e:
        logger.error('Doctors fetch failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'doctors': []})

# ── ADMIN: CREATE DOCTOR (with photo upload to Firebase Storage) ──────────
@app.post('/api/admin/doctors')
async def create_doctor(
    name: str = Form(...),
    specialization: str = Form(...),
    work_summary: str = Form(...),
    photo: UploadFile = File(None),
    _ = Depends(verify_admin_token),
):
    try:
        DoctorPost(name=name, specialization=specialization, work_summary=work_summary)
    except Exception as exc:
        return JSONResponse(status_code=422, content={'success': False, 'detail': str(exc)})

    photo_path = ''
    if photo and photo.filename:
        if photo.content_type not in ALLOWED_IMAGE_TYPES:
            return JSONResponse(status_code=400, content={'success': False, 'detail': 'Only JPEG, PNG, WebP or GIF images allowed.'})
        ext = os.path.splitext(photo.filename)[1] or '.jpg'
        filename = f"{uuid.uuid4().hex}{ext}"
        
        try:
            content = await photo.read()
            # Try to upload to Firebase Storage bucket if configured
            try:
                bucket = storage.bucket()
                if bucket:
                    blob = bucket.blob(f"doctors/{filename}")
                    blob.upload_from_string(content, content_type=photo.content_type)
                    blob.make_public()
                    photo_path = blob.public_url
                    logger.info('📷 Doctor photo uploaded to Firebase Storage: %s', photo_path)
            except Exception as store_err:
                logger.warning('⚠️ Firebase Storage upload failed, falling back to local storage: %s', store_err)
                photo_path = ''

            # Local disk fallback (if storage is not configured or fails)
            if not photo_path:
                save_path = os.path.join(DOCTOR_IMG_DIR, filename)
                with open(save_path, 'wb') as f:
                    f.write(content)
                photo_path = f'/static/img/doctors/{filename}'
                logger.info('💾 Doctor photo written locally: %s', photo_path)
                
        except Exception as file_err:
            logger.error('❌ Failed to process uploaded image: %s', file_err)
            return JSONResponse(status_code=500, content={'success': False, 'detail': f'Failed to process image: {str(file_err)}'})

    now_iso = datetime.now(timezone.utc).isoformat()
    doc_data = {
        'name':           name.strip(),
        'specialization': specialization.strip(),
        'work_summary':   work_summary.strip(),
        'photo_url':      photo_path,
        'created_at':     now_iso,
    }

    try:
        existing = {d.id: d.to_dict() for d in db.collection('doctors').stream()}
        doc_id = next((s for s in DOCTOR_SLOTS if s not in existing), None)
        if doc_id is None:
            doc_id = min(DOCTOR_SLOTS, key=lambda s: existing.get(s, {}).get('created_at', ''))
        db.collection('doctors').document(doc_id).set(doc_data)
        logger.info('Doctor saved → doctors/%s', doc_id)
        return JSONResponse(status_code=201, content={'success': True, 'id': doc_id})
    except Exception as e:
        logger.error('Doctor create failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'detail': 'Save failed.'})


# ── ADMIN: DELETE DOCTOR (including photo cleanup) ──────────────────────
@app.delete('/api/admin/doctors/{doc_id}')
async def delete_doctor(doc_id: str, _ = Depends(verify_admin_token)):
    try:
        doc = db.collection('doctors').document(doc_id).get()
        if doc.exists:
            data = doc.to_dict()
            photo = data.get('photo_url', '')
            if photo:
                if photo.startswith('http'):
                    try:
                        bucket = storage.bucket()
                        if "storage.googleapis.com" in photo or "firebasestorage.googleapis.com" in photo:
                            filename_old = photo.split('/')[-1]
                            blob = bucket.blob(f"doctors/{filename_old}")
                            if blob.exists():
                                blob.delete()
                                logger.info('Deleted doctor photo from storage: %s', filename_old)
                    except Exception as del_store_err:
                        logger.warning('Failed to delete photo from storage during doctor deletion: %s', del_store_err)
                else:
                    fs_path = os.path.join(BASE_DIR, photo.lstrip('/'))
                    if os.path.exists(fs_path):
                        os.remove(fs_path)
                        logger.info('Deleted doctor photo locally: %s', fs_path)
        
        db.collection('doctors').document(doc_id).delete()
        return JSONResponse(content={'success': True})
    except Exception as e:
        logger.error('Doctor delete failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'detail': 'Delete failed.'})


# ── ADMIN: UPDATE DOCTOR (photo, specialization, about) ───────
@app.patch('/api/admin/doctors/{doc_id}')
async def update_doctor(
    doc_id: str,
    specialization: Optional[str] = Form(None),
    work_summary: Optional[str] = Form(None),
    photo: UploadFile = File(None),
    _ = Depends(verify_admin_token),
):
    try:
        doc_ref  = db.collection('doctors').document(doc_id)
        existing = doc_ref.get()
        if not existing.exists:
            return JSONResponse(status_code=404, content={'success': False, 'detail': 'Doctor not found.'})

        updates: dict = {}
        if specialization is not None:
            updates['specialization'] = specialization.strip()
        if work_summary is not None:
            updates['work_summary'] = work_summary.strip()

        if photo and photo.filename:
            if photo.content_type not in ALLOWED_IMAGE_TYPES:
                return JSONResponse(status_code=400, content={'success': False, 'detail': 'Only JPEG, PNG, WebP or GIF images allowed.'})
            
            # Delete old local photo if it exists
            old_photo = existing.to_dict().get('photo_url', '')
            if old_photo and not old_photo.startswith('http'):
                fs_path = os.path.join(BASE_DIR, old_photo.lstrip('/'))
                if os.path.exists(fs_path):
                    try:
                        os.remove(fs_path)
                    except Exception as del_err:
                        logger.warning('Failed to delete old local photo: %s', del_err)
            
            # Also try to delete old Firebase Storage blob if applicable
            if old_photo and old_photo.startswith('http'):
                try:
                    bucket = storage.bucket()
                    if "storage.googleapis.com" in old_photo or "firebasestorage.googleapis.com" in old_photo:
                        filename_old = old_photo.split('/')[-1]
                        blob = bucket.blob(f"doctors/{filename_old}")
                        if blob.exists():
                            blob.delete()
                            logger.info('Deleted old photo from Firebase Storage: %s', filename_old)
                except Exception as del_store_err:
                    logger.warning('Failed to delete old storage photo: %s', del_store_err)

            ext = os.path.splitext(photo.filename)[1] or '.jpg'
            filename = f"{uuid.uuid4().hex}{ext}"
            content = await photo.read()
            
            photo_path = ''
            # Try to upload new photo to Firebase Storage
            try:
                bucket = storage.bucket()
                if bucket:
                    blob = bucket.blob(f"doctors/{filename}")
                    blob.upload_from_string(content, content_type=photo.content_type)
                    blob.make_public()
                    photo_path = blob.public_url
                    logger.info('📷 Doctor photo updated in Firebase Storage: %s', photo_path)
            except Exception as store_err:
                logger.warning('⚠️ Firebase Storage upload failed, falling back to local: %s', store_err)
                photo_path = ''

            if not photo_path:
                save_path = os.path.join(DOCTOR_IMG_DIR, filename)
                with open(save_path, 'wb') as f:
                    f.write(content)
                photo_path = f'/static/img/doctors/{filename}'
                logger.info('💾 Doctor photo updated locally: %s', photo_path)

            updates['photo_url'] = photo_path

        if not updates:
            return JSONResponse(status_code=400, content={'success': False, 'detail': 'No fields to update.'})

        updates['updated_at'] = datetime.now(timezone.utc).isoformat()
        doc_ref.update(updates)
        logger.info('Doctor updated → doctors/%s', doc_id)
        return JSONResponse(content={'success': True})
    except Exception as e:
        logger.error('Doctor update failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'detail': 'Update failed.'})

# ── ADMIN: GET ALL DOCTORS ────────────────────────────────────
@app.get('/api/admin/doctors')
async def admin_get_doctors(_ = Depends(verify_admin_token)):
    try:
        results = []
        for d in db.collection('doctors').stream():
            item = d.to_dict()
            if not item: continue
            item['id'] = d.id
            results.append(item)
        results.sort(key=lambda x: x.get('created_at', ''), reverse=True)
        return JSONResponse(content={'success': True, 'doctors': results})
    except Exception as e:
        return JSONResponse(status_code=500, content={'success': False, 'doctors': []})

# ── PUBLIC: PROGRAMS ──────────────────────────────────────────
@app.get('/api/programs')
async def get_programs():
    try:
        results = []
        for d in db.collection('programs').stream():
            item = d.to_dict()
            if not item: continue
            item['id'] = d.id
            results.append(item)
        results.sort(key=lambda x: x.get('date', x.get('created_at', '')), reverse=True)
        return JSONResponse(content={'success': True, 'programs': results})
    except Exception as e:
        logger.error('Programs fetch failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'programs': []})

# ── ADMIN: CREATE PROGRAM ─────────────────────────────────────
@app.post('/api/admin/programs')
async def create_program(request: Request, _ = Depends(verify_admin_token)):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={'success': False, 'detail': 'Invalid JSON.'})
    try:
        post = ProgramPost(**body)
    except Exception as exc:
        return JSONResponse(status_code=422, content={'success': False, 'detail': str(exc)})

    now_iso = datetime.now(timezone.utc).isoformat()
    doc_data = {
        'title':             post.title.strip(),
        'description':       post.description.strip(),
        'date':              post.date or '',
        'time':              post.time or '',
        'location':          post.location or '',
        'image_url':         post.image_url or '',
        'registration_link': post.registration_link or '',
        'created_at':        now_iso,
    }

    try:
        existing = {d.id: d.to_dict() for d in db.collection('programs').stream()}
        doc_id = next((s for s in PROGRAM_SLOTS if s not in existing), None)
        if doc_id is None:
            doc_id = min(PROGRAM_SLOTS, key=lambda s: existing.get(s, {}).get('created_at', ''))
        db.collection('programs').document(doc_id).set(doc_data)
        logger.info('Program saved → programs/%s', doc_id)
        return JSONResponse(status_code=201, content={'success': True, 'id': doc_id})
    except Exception as e:
        logger.error('Program create failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'detail': 'Save failed.'})

# ── ADMIN: DELETE PROGRAM ─────────────────────────────────────
@app.delete('/api/admin/programs/{prog_id}')
async def delete_program(prog_id: str, _ = Depends(verify_admin_token)):
    try:
        db.collection('programs').document(prog_id).delete()
        return JSONResponse(content={'success': True})
    except Exception as e:
        logger.error('Program delete failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'detail': 'Delete failed.'})

# ── ADMIN: GET ALL PROGRAMS ───────────────────────────────────
@app.get('/api/admin/programs')
async def admin_get_programs(_ = Depends(verify_admin_token)):
    try:
        results = []
        for d in db.collection('programs').stream():
            item = d.to_dict()
            if not item: continue
            item['id'] = d.id
            results.append(item)
        results.sort(key=lambda x: x.get('date', x.get('created_at', '')), reverse=True)
        return JSONResponse(content={'success': True, 'programs': results})
    except Exception as e:
        return JSONResponse(status_code=500, content={'success': False, 'programs': []})

# ── ADMIN: GET ALL ASSESSMENT LEADS ──────────────────────────
@app.get('/api/admin/leads')
async def admin_get_leads(limit: int = 500, _ = Depends(verify_admin_token)):
    """Return leads from the flat assessment_leads collection (fast path)."""
    try:
        results = []
        docs = db.collection('assessment_leads') \
                 .order_by('submitted_at', direction=firestore.Query.DESCENDING) \
                 .limit(limit).stream()
        for d in docs:
            item = dict(d.to_dict())
            item['id'] = d.id
            results.append(item)
        return JSONResponse(content={'success': True, 'leads': results, 'total': len(results)})
    except Exception as e:
        logger.error('Leads fetch failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'leads': []})


# ── ADMIN: GET ALL ASSESSMENT RESULTS ────────────────────────
@app.get('/api/admin/assessment-results')
async def admin_get_assessment_results(limit: int = 500, _ = Depends(verify_admin_token)):
    """Return all assessment results from the flat index, sorted by date."""
    try:
        results = []
        flat_docs = db.collection('assessment_leads') \
                      .order_by('submitted_at', direction=firestore.Query.DESCENDING) \
                      .limit(limit).stream()
        for d in flat_docs:
            item = dict(d.to_dict())
            item['id'] = d.id
            results.append(item)
        results.sort(key=lambda x: str(x.get('submitted_at', '')), reverse=True)
        return JSONResponse(content={'success': True, 'leads': results, 'total': len(results)})
    except Exception as e:
        logger.error('Assessment results fetch failed: %s', e)
        return JSONResponse(status_code=500, content={'success': False, 'leads': []})


# ── ADMIN: LEADS ANALYTICS (aggregated) ──────────────────────
@app.get('/api/admin/leads-analytics')
async def admin_leads_analytics(_ = Depends(verify_admin_token)):
    """Return aggregated analytics for the Lead Conversion Dashboard."""
    try:
        from collections import defaultdict, Counter
        from datetime import date, timedelta as td

        docs = list(db.collection('assessment_leads')
                      .order_by('submitted_at', direction=firestore.Query.DESCENDING)
                      .limit(2000).stream())

        leads = []
        for d in docs:
            item = dict(d.to_dict())
            item['id'] = d.id
            leads.append(item)

        total = len(leads)
        unique_contacts = len(set(l.get('contact', '') for l in leads if l.get('contact')))

        # Count by assessment name
        by_assessment: Counter = Counter(l.get('assessment', 'Unknown') for l in leads)

        # Count by risk level
        by_risk: Counter = Counter(
            (l.get('risk_level') or 'Unknown').capitalize() for l in leads
        )

        # Daily trend — last 30 days
        today = date.today()
        daily_map: dict = defaultdict(int)
        for l in leads:
            ts = l.get('submitted_at', '')
            try:
                day = ts[:10]  # "YYYY-MM-DD"
                d_obj = date.fromisoformat(day)
                if (today - d_obj).days <= 30:
                    daily_map[day] += 1
            except Exception:
                pass
        daily_trend = [
            {'date': (today - td(days=i)).isoformat(), 'count': daily_map.get((today - td(days=i)).isoformat(), 0)}
            for i in range(29, -1, -1)
        ]

        # High-risk contacts (for follow-up)
        high_risk = [
            {'contact': l.get('contact'), 'assessment': l.get('assessment'),
             'score': l.get('score'), 'risk_level': l.get('risk_level'),
             'submitted_at': l.get('submitted_at')}
            for l in leads
            if (l.get('risk_level') or '').lower() in ('high', 'moderate', 'mod')
        ][:50]

        # Recent 10 leads
        recent = leads[:10]

        return JSONResponse(content={
            'success':        True,
            'total':          total,
            'unique_contacts': unique_contacts,
            'by_assessment':  [{'name': k, 'count': v} for k, v in by_assessment.most_common(15)],
            'by_risk':        [{'level': k, 'count': v} for k, v in by_risk.most_common()],
            'daily_trend':    daily_trend,
            'high_risk':      high_risk,
            'recent':         recent,
        })
    except Exception as e:
        logger.error('Leads analytics failed: %s', e, exc_info=True)
        return JSONResponse(status_code=500, content={'success': False})

# ── ERROR PAGE DATA ───────────────────────────────────────────
ERROR_PAGES = {
    401: {
        'title': 'Access Denied',
        'message': 'You need to authenticate before accessing this sacred space. Please provide your credentials and try again.',
        'quote': 'The wise protect their knowledge as they protect their health — with discipline and care.',
        'quote_source': 'Charaka Samhita',
    },
    403: {
        'title': 'Forbidden Path',
        'message': 'You do not have permission to walk this path. This area is reserved for authorised practitioners only.',
        'quote': 'Not all paths are meant for all travellers. Seek the one meant for you.',
        'quote_source': 'Ashtanga Hridayam',
    },
    404: {
        'title': 'Path Not Found',
        'message': 'The page you seek has drifted beyond our reach, like a leaf carried away by the wind. It may have been moved or no longer exists.',
        'quote': 'When one path closes, nature always opens another. Return to the beginning and discover anew.',
        'quote_source': 'Sushruta Samhita',
    },
    500: {
        'title': 'Internal Disharmony',
        'message': 'Our system has encountered an imbalance. Like the doshas, our servers need a moment to restore harmony. Please try again shortly.',
        'quote': 'Balance is the foundation of health — for the body, the mind, and all systems of life.',
        'quote_source': 'Charaka Samhita',
    },
    501: {
        'title': 'Not Yet Implemented',
        'message': 'This remedy is still being prepared in our apothecary. The feature you are looking for is not yet available.',
        'quote': 'Patience is the greatest medicine. What is being prepared will arrive in its own time.',
        'quote_source': 'Vagbhata',
    },
    502: {
        'title': 'Gateway Imbalance',
        'message': 'A disturbance along the pathway has prevented your request from reaching its destination. Please try again in a moment.',
        'quote': 'When the channels of the body are blocked, healing cannot flow. Clear the path and try again.',
        'quote_source': 'Ashtanga Hridayam',
    },
}

def _render_error(request: Request, code: int):
    info = ERROR_PAGES.get(code, ERROR_PAGES[500])
    return templates.TemplateResponse('error.html', {
        'request':      request,
        'code':         code,
        'title':        info['title'],
        'message':      info['message'],
        'quote':        info['quote'],
        'quote_source': info['quote_source'],
    }, status_code=code)

# ── ERROR HANDLERS ────────────────────────────────────────────
@app.exception_handler(401)
async def unauthorized_handler(request: Request, _exc):
    accept = request.headers.get('accept', '')
    if 'text/html' in accept:
        return _render_error(request, 401)
    return JSONResponse(status_code=401, content={'detail': 'Unauthorized'})

@app.exception_handler(403)
async def forbidden_handler(request: Request, _exc):
    accept = request.headers.get('accept', '')
    if 'text/html' in accept:
        return _render_error(request, 403)
    return JSONResponse(status_code=403, content={'detail': 'Forbidden'})

@app.exception_handler(404)
async def not_found(request: Request, _exc):
    accept = request.headers.get('accept', '')
    if 'text/html' in accept:
        return _render_error(request, 404)
    return JSONResponse(status_code=404, content={'detail': 'Page not found.'})

@app.exception_handler(500)
async def server_error(request: Request, exc):
    logger.error('Server error: %s', exc)
    accept = request.headers.get('accept', '')
    if 'text/html' in accept:
        return _render_error(request, 500)
    return JSONResponse(status_code=500, content={'detail': 'Internal server error.'})

if __name__ == '__main__':
    import uvicorn
    uvicorn.run('main:app', host='0.0.0.0', port=8000, reload=True)