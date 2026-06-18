import os
import re
import logging
from datetime import datetime, timezone
from typing import Literal, Optional
import firebase_admin
from firebase_admin import credentials, firestore
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field, field_validator, model_validator
from dotenv import load_dotenv

# ── CONFIG ────────────────────────────────────────────────────
load_dotenv()

# ── FIREBASE ──────────────────────────────────────────────────
BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
_CERT_PATH = os.path.join(BASE_DIR, 'fir-433af-firebase-adminsdk-fbsvc-86c0fb8766.json')

if not os.path.exists(_CERT_PATH):
    raise FileNotFoundError(
        f"\n\n[AyuSutra] Firebase service account key NOT FOUND at:\n  {_CERT_PATH}\n"
        "Download it from Firebase Console → Project Settings → Service Accounts.\n"
    )

try:
    # Initialize only once (guard against hot-reload double-init)
    if not firebase_admin._apps:
        cred = credentials_obj = credentials.Certificate(_CERT_PATH)
        firebase_admin.initialize_app(cred)
        logging.getLogger('ayusutra').info('🔥 Firebase initialized successfully.')
except ValueError as e:
    # App already initialized (e.g. during uvicorn hot-reload)
    logging.getLogger('ayusutra').warning('Firebase already initialized: %s', e)
except Exception as e:
    logging.getLogger('ayusutra').critical('❌ Firebase init FAILED: %s', e, exc_info=True)
    raise

db = firestore.client()

ENVIRONMENT     = os.getenv('ENVIRONMENT', 'development')
ALLOWED_ORIGINS = os.getenv(
    'ALLOWED_ORIGINS',
    'http://localhost,http://localhost:8000,http://127.0.0.1:8000,'
    'https://ayusutra.in,https://www.ayusutra.in'
).split(',')

# ── LOGGING ───────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
)
logger = logging.getLogger('ayusutra')

# ── APP ───────────────────────────────────────────────────────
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
    allow_methods=['GET', 'POST'],
    allow_headers=['*'],
)

# ── SECURITY HEADERS ──────────────────────────────────────────
@app.middleware('http')
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options']        = 'DENY'
    response.headers['X-XSS-Protection']       = '1; mode=block'
    response.headers['Referrer-Policy']         = 'strict-origin-when-cross-origin'
    if ENVIRONMENT == 'production':
        response.headers['Strict-Transport-Security'] = 'max-age=63072000; includeSubDomains'
    return response

# ── STATIC FILES & TEMPLATES ──────────────────────────────────
app.mount('/static', StaticFiles(directory=os.path.join(BASE_DIR, 'static')), name='static')
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, 'templates'))


# ── PYDANTIC MODEL — strict types + field-level sanitization ──

VALID_CONCERNS = {
    'obesity', 'diabetes', 'thyroid', 'womens_health', 'skin',
    'hair', 'prakruti', 'panchkarma', 'digestive', 'stress', 'other'
}

VALID_SEX = {'male', 'female', 'trans'}

PHONE_RE  = re.compile(r'^[+]?[0-9\s\-]{7,15}$')
EMAIL_RE  = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')


class ConsultationIn(BaseModel):
    """
    Receives raw JSON from the frontend.
    Pydantic enforces types; field validators sanitize and constrain values.
    """

    # ── Strict-typed fields ──────────────────────────────────
    consult_type: Literal['online', 'offline'] = 'offline'

    name: str = Field(..., min_length=2, max_length=80)

    age: int = Field(..., ge=1, le=120)          # must be int (JS sends it as int)

    sex: str = Field(..., min_length=1, max_length=20)

    phone: str = Field(..., min_length=7, max_length=20)

    concern: str = Field(..., min_length=1, max_length=100)
    message: Optional[str] = Field(default='', max_length=1000)


    @field_validator('name', mode='before')
    @classmethod
    def sanitize_name(cls, v):
        """Strip whitespace; reject purely numeric names."""
        v = str(v).strip()[:80]
        if not v or v.isdigit():
            raise ValueError('Name must contain at least one letter.')
        return v

    @field_validator('age', mode='before')
    @classmethod
    def coerce_age(cls, v):
        """Accept string digits from lenient clients; coerce to int."""
        try:
            return int(v)
        except (TypeError, ValueError):
            raise ValueError('Age must be a whole number between 1 and 120.')

    @field_validator('sex', mode='before')
    @classmethod
    def sanitize_sex(cls, v):
        v = str(v).strip().lower()
        if v not in VALID_SEX:
            raise ValueError(f'Sex must be one of: {", ".join(VALID_SEX)}.')
        return v

    @field_validator('phone', mode='before')
    @classmethod
    def sanitize_phone(cls, v):
        v = str(v).strip()[:20]
        if not PHONE_RE.match(v):
            raise ValueError('Phone must be 7–15 digits, optionally prefixed with +.')
        return v

    @field_validator('concern', mode='before')
    @classmethod
    def sanitize_concern(cls, v):
        v = str(v).strip().lower()
        if v not in VALID_CONCERNS:
            raise ValueError(f'Concern must be one of: {", ".join(sorted(VALID_CONCERNS))}.')
        return v

    @field_validator('email', mode='before')
    @classmethod
    def sanitize_email(cls, v):
        if v is None:
            return ''
        v = str(v).strip()[:120]
        return v  # cross-field check handles required-for-online below

    @field_validator('message', mode='before')
    @classmethod
    def sanitize_message(cls, v):
        if v is None:
            return ''
        return str(v).strip()[:1000]

    # ── Cross-field: email required for online consults ──────
    @model_validator(mode='after')
    def email_required_for_online(self):
        if self.consult_type == 'online':
            if not self.email or not EMAIL_RE.match(self.email):
                raise ValueError('A valid email address is required for online consultations.')
        return self


# ── ROUTES ────────────────────────────────────────────────────

@app.get('/', response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse('index.html', {'request': request})

@app.get('/assess', response_class=HTMLResponse)
async def assess(request: Request):
    return templates.TemplateResponse('assess.html', {'request': request})

@app.get('/features', response_class=HTMLResponse)
async def features(request: Request):
    return templates.TemplateResponse('features.html', {'request': request})

@app.get('/body-wisdom', response_class=HTMLResponse)
async def body_wisdom(request: Request):
    return templates.TemplateResponse('health.html', {'request': request})

@app.get('/health')
async def health_check():
    return {'status': 'ok', 'service': 'AyuSutra'}

@app.get('/consult', response_class=HTMLResponse)
async def consult(request: Request):
    return templates.TemplateResponse('consult.html', {'request': request})


# ── SAVE CONSULTATION TO FIRESTORE ────────────────────────────
@app.post('/consultations')
async def create_consultation(request: Request):
    # ── 1. Parse raw JSON ─────────────────────────────────────
    try:
        body = await request.json()
        print(body)
    except Exception:
        return JSONResponse(
            status_code=400,
            content={'success': False, 'detail': 'Invalid JSON body.'}
        )

    # ── 2. Validate & sanitize via Pydantic ───────────────────
    try:
        data = ConsultationIn(**body)
    except Exception as exc:
        # Collect all Pydantic validation errors into a readable list
        errors = []
        if hasattr(exc, 'errors'):
            for err in exc.errors():
                loc   = err.get('loc', ())
                field = str(loc[-1]) if loc else 'email'
                raw_msg = err.get('msg', 'Invalid value.')
                msg = raw_msg.removeprefix('Value error, ')
                errors.append({'field': field, 'message': msg})
        else:
            errors = [{'field': 'general', 'message': str(exc)}]

        logger.warning('Validation failed: %s', errors)
        return JSONResponse(
            status_code=422,
            content={'success': False, 'errors': errors}
        )

    # ── 3. Build Firestore document (all types guaranteed) ────
    doc_data = {
        'consult_type': str(data.consult_type),            # str  ✓
        'name':         str(data.name),                    # str  ✓
        'age':          int(data.age),                     # int  ✓
        'sex':          str(data.sex),                     # str  ✓
        'phone':        str(data.phone),                   # str  ✓
        'concern':      str(data.concern),                 # str  ✓
        'message':      str(data.message) if data.message else '',  # str ✓
        'submitted_at': datetime.now(timezone.utc).isoformat(),  # ISO-8601 UTC
        'status':       'pending',
        'source':       'website_form',
    }

    logger.info(
        '📥 New consultation → name: %s | type: %s | concern: %s | age: %d | phone: %s',
        data.name, data.consult_type, data.concern, data.age,
        data.phone[:4] + '****'  # mask most of phone for logs
    )

    # ── 4. Write to Firestore ─────────────────────────────────
    try:
        col_ref = db.collection('consultations')
        # col_ref.add() auto-generates a document ID and returns (update_time, doc_ref)
        _update_time, doc_ref = col_ref.add(doc_data)
        doc_id = doc_ref.id
        logger.info('✅ Saved to Firestore → collection: consultations | doc_id: %s', doc_id)
    except Exception as exc:
        logger.error(
            '❌ Firestore write failed [%s]: %s',
            type(exc).__name__, exc, exc_info=True
        )
        return JSONResponse(
            status_code=500,
            content={
                'success': False,
                'detail':  'Could not save your request. Please try again or contact us directly.'
            }
        )

    return JSONResponse(
        status_code=201,
        content={'success': True, 'id': doc_id, 'message': 'Consultation request received!'}
    )


# ── HTTP ERROR HANDLERS ───────────────────────────────────────
@app.exception_handler(404)
async def not_found(_req, _exc):
    return JSONResponse(status_code=404, content={'detail': 'Page not found.'})

@app.exception_handler(500)
async def server_error(_req, exc):
    logger.error('Server error: %s', exc)
    return JSONResponse(status_code=500, content={'detail': 'Internal server error.'})