
# Dellivery NDR Rescue — System Architecture

## 1. Overview

Dellivery NDR Rescue is a Forward Deployed Engineer pilot that helps recover failed last-mile deliveries through customer conversations and integration with a Transport Management System (TMS).

The application retrieves Non-Delivery Report (NDR) records, creates customer conversations, identifies delivery-related requests, and performs appropriate TMS actions after the required customer confirmation.

The system includes:
- A FastAPI backend and REST API.
- A rule-based multilingual conversation engine.
- A browser-based operations dashboard and chat simulator.
- A TMS API integration layer.
- SQLite storage for conversations, messages, actions, and timelines.
- Optional evaluation endpoints for the assessment.

**Implementation note:** The current customer chat is simulated through the web dashboard. A production WhatsApp messaging provider has not yet been integrated. The conversational agent uses deterministic rules rather than an LLM.

---

## 2. High-Level Architecture

```mermaid
flowchart TD
    A[Operations Dashboard<br/>HTML CSS JavaScript]
    B[FastAPI Backend]
    C[Conversation Orchestrator]
    D[Language Detection<br/>Intent Classification<br/>Safety Rules]
    E[TMS API Client]
    F[(SQLite Database)]
    G[TMS Sandbox API]
    H[Evaluation Endpoints]

    A -->|REST API requests| B
    H --> B
    B --> C
    C --> D
    D -->|Recovery actions| E
    E <-->|Authenticated HTTP requests| G
    C <-->|Conversation and action data| F
    B -->|Metrics and conversation data| A
```

### Component responsibilities

| Component | Responsibility |
|---|---|
| Operations Dashboard | Displays conversations, metrics, and customer chat simulation. |
| FastAPI Backend | Exposes API endpoints and coordinates application workflows. |
| Conversation Orchestrator | Processes messages and manages conversation state. |
| Agent Engine | Detects language, classifies customer intent, and selects responses. |
| TMS Client | Retrieves shipments and executes delivery recovery actions. |
| SQLite Database | Stores conversations, messages, actions, and shipment timelines. |
| Evaluation Endpoints | Provides assessment-specific conversation and message APIs. |

---

## 3. Technology Stack

| Layer | Technology |
|---|---|
| Programming Language | Python 3.11 |
| Backend Framework | FastAPI |
| Frontend | HTML, CSS, JavaScript |
| HTTP Client | HTTPX |
| Data Validation | Pydantic |
| Database | SQLite |
| Configuration | Python-dotenv |
| Automated Testing | Pytest |
| Version Control | Git and GitHub |
| Cloud Deployment | Render |
| External Integration | TMS Sandbox REST API |

---

## 4. Application Workflow

### 4.1 Shipment Retrieval

1. The dashboard submits an AWB to the backend.
2. FastAPI creates a TMS client.
3. The application attempts to retrieve shipment information.
4. If the shipment response does not contain a reason code, it attempts to retrieve the corresponding open NDR record.
5. Shipment information is stored as part of the conversation.
6. The conversation begins with a language-appropriate introductory message.

### 4.2 Customer Message Processing

1. The customer sends a message through the dashboard chat simulator or message API.
2. FastAPI retrieves the existing conversation.
3. The application checks opt-out and human takeover status.
4. The agent detects the preferred language.
5. The message is classified into an intent.
6. The conversation orchestrator selects the appropriate response or TMS operation.
7. The customer and agent messages are stored.
8. Relevant events are added to the shipment timeline.

### 4.3 Delivery Recovery Workflows

The application currently supports these recovery actions:

| Customer intent | Application behavior |
|---|---|
| Delivery reattempt | Collects a delivery date and time slot and submits a reattempt request. |
| Address correction | Extracts address fields, validates pincode serviceability, requests customer confirmation, and submits an address update. |
| COD to prepaid | Requests explicit confirmation and submits a payment-mode update. |
| Customer refusal | Records refusal and submits an RTO request. |
| STOP / opt-out | Suppresses further automated responses and submits an opt-out request. |
| Human takeover | Pauses automated customer-message processing until the agent is resumed. |
| Repeated prepaid confirmation | Recognizes an already-completed prepaid conversion and avoids repeating the write operation. |

All transactional actions use the TMS integration layer.

---

## 5. TMS Integration Architecture

The TMS client is implemented in:

`backend/app/tms.py`

It provides:

- Bearer-token authentication.
- Shipment and NDR retrieval.
- NDR pagination.
- Pincode serviceability checks.
- Idempotency-Key support for write operations.
- A conservative request rate gate.
- Retry-After handling for HTTP 429 responses.
- Bounded retries with exponential backoff for server and transport failures.

### TMS API operations

| Operation | HTTP method | TMS API path |
|---|---|---|
| NDR retrieval | GET | `/v1/ndr` |
| Shipment retrieval | GET | `/v1/shipments/{awb}` |
| Pincode validation | GET | `/v1/pincodes/{pincode}` |
| Delivery reattempt | POST | `/v1/shipments/{awb}/reattempt` |
| Address update | POST | `/v1/shipments/{awb}/address` |
| Prepaid conversion | POST | `/v1/shipments/{awb}/payment-mode` |
| RTO request | POST | `/v1/shipments/{awb}/rto` |
| Customer opt-out | POST | `/v1/shipments/{awb}/opt-out` |

### Idempotency strategy

The backend uses a deterministic hash derived from the conversation ID, action type, and request payload.

Before executing a write operation, the application checks its local action ledger.

If an action is already marked successful, the stored result can be reused. Otherwise, the backend submits the operation using an Idempotency-Key.

This reduces the risk of duplicate transactional writes.

---

## 6. Conversation and Agent Architecture

The agent implementation is located in:

`backend/app/agent.py`

It uses deterministic language detection, keyword-based intent classification, and predefined multilingual response templates.

Supported language/script templates include:

- English
- Hindi
- Tamil
- Hinglish

### Intent classification

The current implementation recognizes:

- `payment_mode`
- `address`
- `reattempt`
- `rto`
- `opt_out`
- `abuse`
- `confirm`
- `clarify`

The agent uses predefined rules instead of relying on an LLM for transactional decisions.

This makes the recovery workflow more predictable and allows explicit confirmation before sensitive operations such as payment-mode changes and address updates.

PII masking utilities are implemented for phone numbers, email addresses, and six-digit pincodes in timeline event text.

Note that original message text is retained in the messages table in the current pilot implementation. Production deployments should implement appropriate data retention, access control, and message redaction policies.

---

## 7. Database Design

The database layer is implemented in:

`backend/app/db.py`

SQLite is used to persist application state.

### 7.1 Conversations table

Stores the main conversation record.

| Field | Description |
|---|---|
| id | Unique conversation identifier |
| awb | Shipment AWB |
| brand | Brand associated with shipment |
| reason_code | NDR reason |
| language | Conversation language |
| status | Current conversation status |
| outcome | Recorded recovery outcome |
| opted_out | Customer opt-out flag |
| human_takeover | Human takeover flag |
| created_at | Conversation creation timestamp |
| updated_at | Last update timestamp |
| shipment_json | Serialized shipment and pending address data |

### 7.2 Messages table

Stores customer and agent messages.

| Field | Description |
|---|---|
| id | Message identifier |
| conversation_id | Associated conversation ID |
| sender | Customer or agent |
| text | Message content |
| created_at | Message timestamp |

### 7.3 Timeline table

Stores shipment-related events and actions.

| Field | Description |
|---|---|
| id | Timeline event ID |
| awb | Shipment AWB |
| conversation_id | Associated conversation |
| event_type | Event type |
| detail_json | Serialized event details |
| created_at | Event timestamp |

### 7.4 Actions table

Tracks TMS write operations and idempotency.

| Field | Description |
|---|---|
| idempotency_key | Unique action key |
| awb | Shipment AWB |
| action | Action type |
| result_json | TMS result |
| status | Pending or succeeded |
| created_at | Action creation timestamp |

### 7.5 Logical relationships

```mermaid
erDiagram
    CONVERSATIONS ||--o{ MESSAGES : contains
    CONVERSATIONS ||--o{ TIMELINE : generates
    CONVERSATIONS ||--o{ ACTIONS : initiates

    CONVERSATIONS {
        string id PK
        string awb
        string brand
        string reason_code
        string language
        string status
        string outcome
    }

    MESSAGES {
        int id PK
        string conversation_id
        string sender
        string text
        string created_at
    }

    TIMELINE {
        int id PK
        string awb
        string conversation_id
        string event_type
        string detail_json
    }

    ACTIONS {
        string idempotency_key PK
        string awb
        string action
        string status
        string result_json
    }
```

The relationships above describe the application's logical data model. The current SQLite schema does not declare explicit foreign-key constraints.

---

## 8. API Architecture

The primary API routes are implemented in:

`backend/app/main.py`

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Application health |
| GET | `/api/ndr` | Retrieve NDR records |
| POST | `/api/conversations` | Create conversation |
| GET | `/api/conversations` | List conversations |
| GET | `/api/conversations/{cid}` | Retrieve conversation details |
| POST | `/api/conversations/{cid}/messages` | Process customer messages |
| POST | `/api/conversations/{cid}/takeover` | Enable or disable human takeover |
| GET | `/api/shipments/{awb}/timeline` | Retrieve shipment events |
| GET | `/api/metrics` | Retrieve dashboard metrics |
| POST | `/api/eval/conversations` | Evaluation conversation creation |
| POST | `/api/eval/conversations/{cid}/messages` | Evaluation message processing |

Evaluation endpoints are registered only when:

`ENABLE_EVAL_ENDPOINTS=true`

API documentation is available through FastAPI Swagger UI at `/docs`.

---

## 9. Deployment Architecture

The application is deployed using Render Blueprint configuration.

### Deployment components

- GitHub repository: `karthik081/Dellivery-NDR-Rescue`
- Deployment branch: `main`
- Python version: 3.11
- Backend framework: FastAPI
- Server: Uvicorn
- Deployment configuration: `render.yaml`
- Health endpoint: `/api/health`

### Environment configuration

The application uses environment variables for configuration:

| Variable | Purpose |
|---|---|
| APP_ENV | Application environment |
| TMS_BASE_URL | TMS sandbox base URL |
| TMS_API_KEY | Secret TMS authentication key |
| DATABASE_PATH | SQLite database location |
| ENABLE_EVAL_ENDPOINTS | Controls evaluation routes |
| REMINDER_MINUTES | Reminder configuration value |

Secrets are supplied through environment variables and must not be committed to the repository.

### Deployment limitations

The current demonstration uses SQLite and a free Render web service.

The local SQLite database is not guaranteed to persist across instance restarts or redeployments on the free filesystem.

A production deployment should use managed persistent database storage, such as PostgreSQL.

---

## 10. Engineering Trade-offs

### Deterministic agent instead of LLM

The pilot uses keyword-based classification and response templates.

Advantages:
- Predictable intent handling.
- Transparent decision paths.
- Easier testing.
- No dependency on external LLM availability for transactional actions.

Trade-off:
- Limited understanding of complex natural-language expressions.
- Additional rules are required to improve language coverage.

### SQLite instead of PostgreSQL

SQLite was selected for rapid pilot development and simple local setup.

Advantages:
- Minimal infrastructure.
- Simple installation.
- Suitable for a single-instance demonstration.

Trade-off:
- Limited suitability for concurrent multi-instance production workloads.
- Render Free storage is ephemeral.

### Single-process rate limiting

The TMS client uses an in-memory request gate.

Advantages:
- Simple implementation.
- No external rate-limit service required.

Trade-off:
- Limits are not coordinated across multiple workers or application instances.

### No direct WhatsApp provider

The current interface demonstrates the customer conversation workflow through a browser-based chat simulator.

A production WhatsApp integration would require a messaging provider, webhook verification, message delivery tracking, and appropriate consent management.

---

## 11. Testing and Validation

The automated test suite currently contains three tests:

1. Language detection.
2. Safety intent classification.
3. PII masking.

The initial automated test run completed successfully with:

`3 passed`

Manual sandbox workflow testing was also performed for:

- Shipment retrieval.
- Delivery reattempt.
- Customer opt-out.
- COD-to-prepaid conversion.
- Address correction and confirmation.
- Customer refusal and RTO.
- Duplicate prepaid confirmation handling.

Deployment checks confirmed:

- Backend health endpoint returned HTTP 200.
- Swagger API documentation loaded.
- Dashboard displayed API online.
- TMS NDR retrieval returned shipment records.

These are pilot validation results and do not constitute a full production security or reliability assessment.

---

## 12. Remaining Improvements

The following improvements are planned before production use:

- Integrate a real WhatsApp or messaging provider.
- Add durable reminder scheduling.
- Implement the 300-example conversation outcome evaluation.
- Expand multilingual intent and date/slot parsing.
- Add role-based authentication and authorization.
- Introduce persistent production database storage.
- Improve monitoring, structured logging, and error recovery.
- Add stronger automated integration tests.
- Improve operational filters and analytics.
- Add data retention and customer privacy controls.

---

## 13. Project Summary

Dellivery NDR Rescue demonstrates an integrated delivery recovery pilot combining a REST API, multilingual rule-based customer agent, TMS sandbox integration, transactional write-back, and an operations dashboard.

The architecture prioritizes predictable customer-confirmed recovery actions, traceable application events, and straightforward deployment.

**Project:** Dellivery NDR Rescue  
**Backend:** FastAPI  
**Frontend:** HTML, CSS, JavaScript  
**Database:** SQLite  
**Deployment:** Render  
**Source Control:** GitHub
