
# Dellivery NDR Rescue

A five-day Forward Deployed Engineer pilot implementation for reducing Non-Delivery Reports (NDR) through multilingual customer conversations, automated recovery workflows, and an operations dashboard.

## Project Overview

Dellivery NDR Rescue connects to a Transport Management System (TMS), retrieves failed delivery records, and helps customers resolve delivery issues through an automated conversational workflow.

The application provides an operations console for monitoring conversations, reviewing shipment details, and tracking recovery outcomes.

## Features

### 1. Operations Dashboard
- Live shipment conversation listing.
- Unique conversation IDs and creation timestamps.
- Customer conversation inspection.
- Contacted, resolved, rescued percentage, and total conversation metrics.
- Basic human takeover functionality.

### 2. TMS Integration
- Sandbox tenant authentication using Bearer API keys.
- NDR shipment retrieval with pagination.
- Conservative request rate limiting.
- Retry-After handling and bounded exponential retries.
- Idempotency-Key based write operations.
- Shipment event timeline and action ledger.

### 3. Multilingual Customer Agent
- English, Hindi, Tamil, and Hinglish support.
- Rule-based intent classification.
- Customer opt-out and STOP handling.
- Customer refusal and RTO workflows.
- Delivery reattempt scheduling.
- Address extraction and pincode serviceability validation.
- Customer-confirmed address updates.
- COD-to-prepaid conversion.
- Duplicate prepaid confirmation protection.
- Human takeover support.

### 4. Security and Reliability
- Environment-based configuration.
- API key protection through environment variables.
- Basic phone number, email, and pincode masking in timeline text.
- Idempotent TMS actions.
- Local conversation and action history using SQLite.

### 5. Evaluation Support
Evaluation endpoints are available when `ENABLE_EVAL_ENDPOINTS=true`.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| Frontend | HTML, CSS, JavaScript |
| HTTP Client | HTTPX |
| Data Validation | Pydantic |
| Database | SQLite |
| Configuration | Python-dotenv |
| Testing | Pytest |
| Deployment | Render |
| Integration | TMS Sandbox API |

## Project Structure

```text
dellivery-ndr-rescue/
|
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── db.py
│   │   ├── tms.py
│   │   └── agent.py
│   │
│   └── requirements.txt
│
├── frontend/
│   └── index.html
│
├── tests/
│   └── test_agent.py
│
├── docs/
├── .env.example
├── .gitignore
├── Procfile
├── render.yaml
├── requirements.txt
└── README.md
```

## Local Setup

### Requirements

- Python 3.11 or later
- Git
- VS Code (recommended)
- TMS Sandbox API credentials

### Step 1: Clone the repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
cd dellivery-ndr-rescue
```

### Step 2: Create a virtual environment

Windows PowerShell:

```powershell
python -m venv backend/.venv
```

### Step 3: Install dependencies

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

### Step 4: Configure environment variables

Copy the example configuration:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and provide your own TMS API key.

Never commit the actual API key.

### Step 5: Start the backend

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Application:

http://127.0.0.1:8000

API documentation:

http://127.0.0.1:8000/docs

Health check:

http://127.0.0.1:8000/api/health

The application also serves its frontend through the FastAPI root route.

## TMS Sandbox Setup

Create your own sandbox tenant using:

```bash
curl -X POST \
  https://d2fx6o52qv8n2b.cloudfront.net/v1/sandbox/tenants \
  -H "Content-Type: application/json" \
  -d '{"name":"your-ndr-rescue-demo"}'
```

Use the returned API key in your local `.env` file:

```env
TMS_API_KEY=your_sandbox_api_key
```

Never publish real credentials.

## Evaluation Endpoints

Enable evaluation endpoints by configuring:

```env
ENABLE_EVAL_ENDPOINTS=true
```

### Create a conversation

```http
POST /api/eval/conversations
Content-Type: application/json
```

Request:

```json
{
  "awb": "YOUR_AWB",
  "tms_api_key": "YOUR_TMS_API_KEY"
}
```

### Send a customer message

```http
POST /api/eval/conversations/{conversation_id}/messages
Content-Type: application/json
```

Request:

```json
{
  "text": "I want my order delivered tomorrow afternoon."
}
```

The evaluation endpoints process customer messages synchronously, including applicable TMS write operations.

Evaluation endpoints should only be enabled when required by the assessment.

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/health | Health check |
| GET | /api/ndr | Retrieve NDR records |
| POST | /api/conversations | Create a conversation |
| GET | /api/conversations | List conversations |
| GET | /api/conversations/{id} | Conversation details |
| POST | /api/conversations/{id}/messages | Process customer messages |
| POST | /api/conversations/{id}/takeover | Human takeover |
| GET | /api/shipments/{awb}/timeline | Shipment event history |
| GET | /api/metrics | Dashboard metrics |

Additional evaluation endpoints are available when enabled.

## Testing

Install pytest:

```powershell
.\backend\.venv\Scripts\python.exe -m pip install pytest
```

Run automated tests:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest tests -v
```

Compile backend Python files:

```powershell
.\backend\.venv\Scripts\python.exe -m compileall backend/app
```

The current pilot automated test suite contains three tests covering:

- Language detection.
- Safety intent classification.
- PII masking.

Manual sandbox verification has also been performed for shipment retrieval, delivery reattempt, customer opt-out, prepaid conversion, address correction, and customer refusal/RTO.

## Deployment on Render

1. Push the repository to a new public GitHub repository, following the challenge submission requirements.
2. Open Render.
3. Select **New → Blueprint**.
4. Connect the GitHub repository.
5. Apply the configuration in `render.yaml`.
6. Configure `TMS_API_KEY` securely in the Render environment settings.
7. Enable evaluation endpoints only when required by the assessment.
8. Wait for the deployment to complete.

Verify the deployed application using:

```text
https://YOUR-RENDER-URL.onrender.com/
https://YOUR-RENDER-URL.onrender.com/api/health
https://YOUR-RENDER-URL.onrender.com/docs
```

Submit the actual deployed URL, not a placeholder.

## Known Limitations and Future Improvements

- The customer agent uses rule-based intent classification rather than a production-grade semantic AI model.
- Multilingual date and delivery-slot parsing can be expanded.
- The durable reminder scheduler is not yet implemented.
- The 300-example conversation outcome evaluation is not yet implemented.
- Human takeover and operational filtering can be expanded.
- Dashboard metrics are pilot counters; verified unit economics require actual provider and hosting cost inputs.
- SQLite is suitable for local demonstration. Production deployment requires persistent database storage.
- Duplicate conversations for the same AWB are currently allowed and are distinguished using unique conversation IDs.

## Security Considerations

- `.env` files and database files are excluded through `.gitignore`.
- Never commit API keys, credentials, or private customer records.
- Evaluation endpoints should only be exposed when required.
- Production logging should use structured allow-listed fields and avoid raw customer request bodies.
- Use persistent, secured database infrastructure for production workloads.

## Project Status

This project demonstrates an integrated NDR recovery pilot with a FastAPI backend, operations dashboard, TMS sandbox integration, and multilingual rule-based customer conversations.

The main recovery workflows have been manually exercised against the sandbox, and the initial automated test suite has passed.

Further work is required before production deployment.

---

## Demo Access and Test Information

### Live Demo
- Application: https://dellivery-ndr-rescue-5ewz.onrender.com
- API Documentation: https://dellivery-ndr-rescue-5ewz.onrender.com/docs
- Health Check: https://dellivery-ndr-rescue-5ewz.onrender.com/api/health

### Test Login
- Username/password authentication is not implemented in this pilot.
- The operations dashboard is accessible directly.
- TMS sandbox access requires a valid API key configured through environment variables.
- No production customer credentials are provided.

### Automated Test Results

Command:
`python -m pytest tests -v`

Result:
- Language detection: PASSED
- Safety intent classification: PASSED
- PII masking: PASSED
- Total: 3 tests passed.

Python compilation was also verified successfully.

### Manual Verification Status

| Feature | Verification |
|---|---|
| Shipment retrieval | Passed against TMS sandbox |
| Delivery reattempt | Passed against TMS sandbox |
| Customer opt-out | Passed against TMS sandbox |
| COD-to-prepaid | Passed against TMS sandbox |
| Address correction | Passed against TMS sandbox |
| Customer refusal / RTO | Passed against TMS sandbox |
| Duplicate prepaid confirmation | Passed against local backend |
| Live health endpoint | Passed |
| Live dashboard connection | Passed |
| Live NDR retrieval | Passed |

Note: Transactional recovery workflows were manually verified locally against the sandbox. They have not all been repeated end-to-end on the hosted deployment.

## Feature Status

### Implemented in the Pilot
- FastAPI REST backend.
- TMS sandbox integration.
- Multilingual rule-based customer agent.
- Delivery reattempt workflow.
- Customer-confirmed address correction.
- COD-to-prepaid conversion.
- Customer refusal and RTO handling.
- STOP / opt-out handling.
- Human takeover.
- Conversation history and shipment timeline.
- Operations dashboard and metrics.

### Pending Improvements
- Production WhatsApp integration.
- Durable reminder scheduler.
- 300-example conversation outcome evaluation.
- Advanced multilingual intent and date parsing.
- Persistent production database.
- Authentication and role-based access control.
- Advanced operational analytics.

## AI Usage Log

ChatGPT was used as a development assistant during this project for:
- Understanding Python, FastAPI and TMS integration errors.
- Reviewing and debugging application code.
- Suggesting implementation improvements.
- Preparing technical documentation.
- Troubleshooting GitHub and Render deployment.

All generated suggestions were reviewed and adapted during implementation. The automated tests and manual sandbox workflows were used to validate the application.

The deployed customer agent itself uses deterministic, rule-based intent classification and predefined language templates. It does not currently make runtime LLM API calls.

---

**Dellivery NDR Rescue | Forward Deployed Engineer Pilot**
