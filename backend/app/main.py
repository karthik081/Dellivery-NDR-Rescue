
import json
import uuid
import re
from datetime import datetime, timezone, date, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import settings
from .db import init_db, connect, add_timeline
from .tms import TMSClient, TMSUnavailable
from .agent import (
    initial_message,
    detect_language,
    next_step,
    classify,
    TEMPLATES,
    mask_pii
)


app = FastAPI(
    title='Dellivery NDR Rescue',
    version='1.0.0',
    description='NDR rescue workflow and operations console'
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5500",
        "http://localhost:5500"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE = Path(__file__).resolve().parents[2]
EVAL_KEYS = {}


@app.on_event('startup')
async def startup():
    init_db()


class StartConversation(BaseModel):
    awb: str
    tms_api_key: str | None = None


class CustomerMessage(BaseModel):
    text: str


class HumanTakeover(BaseModel):
    enabled: bool = True


# --------------------------------------------------
# TMS SHIPMENT RETRIEVAL
# --------------------------------------------------

async def load_shipment(awb, api_key=None):
    t = TMSClient(api_key=api_key)

    try:
        shipment = {}

        try:
            shipment = await t.get_shipment(awb)
        except Exception:
            shipment = {}

        if shipment and shipment.get("reason_code"):
            return shipment

        ndr = await t.request(
            "GET",
            "/v1/ndr",
            params={
                "awb": awb,
                "status": "open",
                "page": 1,
                "per_page": 1
            }
        )

        items = (
            ndr.get("items")
            or ndr.get("ndr")
            or ndr.get("data")
            or []
        )

        ndr_record = next(
            (item for item in items if item.get("awb") == awb),
            items[0] if items else None
        )

        if not ndr_record:
            if shipment:
                return shipment

            raise HTTPException(
                404,
                "No open NDR found for this AWB"
            )

        result = dict(ndr_record)

        for key, value in (shipment or {}).items():
            if value is not None and value != "":
                result[key] = value

        return result

    finally:
        await t.close()


# --------------------------------------------------
# DATABASE HELPERS
# --------------------------------------------------

def record_message(cid, sender, text):
    now = datetime.now(timezone.utc).isoformat()

    with connect() as c:
        c.execute(
            'INSERT INTO messages(conversation_id,sender,text,created_at) VALUES(?,?,?,?)',
            (cid, sender, text, now)
        )


def get_conversation(cid):
    with connect() as c:
        row = c.execute(
            'SELECT * FROM conversations WHERE id=?',
            (cid,)
        ).fetchone()

        if not row:
            return None

        d = dict(row)

        d['shipment'] = json.loads(
            d.pop('shipment_json')
        )

        d['messages'] = [
            dict(x)
            for x in c.execute(
                'SELECT sender,text,created_at FROM messages WHERE conversation_id=? ORDER BY id',
                (cid,)
            ).fetchall()
        ]

        return d


# --------------------------------------------------
# IDEMPOTENT TMS WRITE-BACK
# --------------------------------------------------

async def write_once(tms, awb, action, payload, cid):
    from hashlib import sha256

    stable = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False
    )

    idem = sha256(
        f'{cid}:{action}:{stable}'.encode()
    ).hexdigest()

    with connect() as c:
        row = c.execute(
            'SELECT * FROM actions WHERE idempotency_key=?',
            (idem,)
        ).fetchone()

        if row and row['status'] == 'succeeded':
            return json.loads(
                row['result_json'] or '{}'
            )

        c.execute(
            'INSERT OR IGNORE INTO actions(idempotency_key,awb,action,status,created_at) VALUES(?,?,?,?,?)',
            (
                idem,
                awb,
                action,
                'pending',
                datetime.now(timezone.utc).isoformat()
            )
        )

    try:
        result = await tms.write(
            awb,
            action,
            payload,
            idem
        )
    except Exception:
        raise

    with connect() as c:
        c.execute(
            'UPDATE actions SET status=?,result_json=? WHERE idempotency_key=?',
            (
                'succeeded',
                json.dumps(result),
                idem
            )
        )

    add_timeline(
        awb,
        'tms_' + action,
        {
            'status': 'succeeded',
            'payload': payload
        },
        cid
    )

    return result


# --------------------------------------------------
# HEALTH AND NDR ENDPOINTS
# --------------------------------------------------

@app.get('/api/health')
async def health():
    return {
        'status': 'ok',
        'eval_enabled': settings.enable_eval
    }


@app.get('/api/ndr')
async def ndr_list(status: str = 'open'):
    if not settings.tms_api_key:
        return {
            'items': [],
            'warning': 'Configure TMS_API_KEY to load live NDRs.'
        }

    t = TMSClient()

    try:
        return {
            'items': await t.get_ndr(status=status)
        }

    except Exception as e:
        raise HTTPException(502, str(e))

    finally:
        await t.close()


# --------------------------------------------------
# CONVERSATION CREATION
# --------------------------------------------------

@app.post('/api/conversations')
async def start_conversation(body: StartConversation):
    shipment = await load_shipment(body.awb)
    return await create_conversation(shipment)


async def create_conversation(shipment):
    awb = (
        shipment.get('awb')
        or shipment.get('shipment', {}).get('awb')
    )

    if not awb:
        raise HTTPException(
            422,
            'TMS response did not include AWB'
        )

    cid = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    lang = (
        shipment.get('customer') or {}
    ).get('preferred_language') or 'en'

    msg = initial_message(shipment)

    with connect() as c:
        c.execute(
            'INSERT INTO conversations(id,awb,brand,reason_code,language,status,created_at,updated_at,shipment_json) VALUES(?,?,?,?,?,?,?,?,?)',
            (
                cid,
                awb,
                shipment.get('brand'),
                shipment.get('reason_code'),
                'en' if lang not in TEMPLATES else lang,
                'open',
                now,
                now,
                json.dumps(shipment, ensure_ascii=False)
            )
        )

    record_message(cid, 'agent', msg)

    add_timeline(
        awb,
        'conversation_started',
        {
            'reason_code': shipment.get('reason_code')
        },
        cid
    )

    return {
        'conversation_id': cid,
        'messages': [
            {'text': msg}
        ]
    }


# --------------------------------------------------
# CUSTOMER MESSAGE PROCESSING
# --------------------------------------------------
def extract_address_details(text):

    labels = re.compile(
        r'(house\s*/\s*flat|house|flat|street|landmark|city|pincode)\s*:',
        re.IGNORECASE
    )

    matches = list(labels.finditer(text))
    values = {}

    for i, match in enumerate(matches):

        label = match.group(1).lower().replace(" ", "").replace("/", "")

        start = match.end()

        end = (
            matches[i + 1].start()
            if i + 1 < len(matches)
            else len(text)
        )

        value = text[start:end].strip(" ,;\t")

        values[label] = value

    house = values.get("houseflat") or values.get("house") or values.get("flat")
    street = values.get("street", "")

    line1 = ", ".join(
        part for part in [house, street] if part
    )

    pincode = re.sub(
        r"\D",
        "",
        values.get("pincode", "")
    )

    return {
        "line1": line1,
        "landmark": values.get("landmark", ""),
        "city": values.get("city", ""),
        "pincode": pincode
    }
async def handle_customer_message(cid, text, api_key=None):

    convo = get_conversation(cid)

    if not convo:
        raise HTTPException(
            404,
            'Conversation not found'
        )

    if convo['opted_out']:
        return {'messages': []}

    if convo['human_takeover']:
        return {
            'messages': [
                {
                    'text': 'A Dellivery team member has taken over this conversation.'
                }
            ]
        }

    record_message(cid, 'customer', text)

    lang = detect_language(
        text,
        convo['language']
    )

    action = classify(text)

    # Handle confirmed address update
    pending_address = (
        convo.get('shipment') or {}
    ).get('pending_address_update')

    if action == 'confirm' and pending_address:

        t = TMSClient(api_key=api_key)

        try:
            await write_once(
                t,
                convo['awb'],
                'address',
                pending_address,
                cid
            )

        except Exception as e:
            raise HTTPException(
                502,
                f'Address update failed: {e}'
            )

        finally:
            await t.close()

        shipment_data = convo.get('shipment') or {}

        shipment_data['address'] = pending_address.copy()
        shipment_data.pop('pending_address_update', None)

        now = datetime.now(timezone.utc).isoformat()

        with connect() as c:
            c.execute(
                'UPDATE conversations SET shipment_json=?,outcome=?,updated_at=? WHERE id=?',
                (
                    json.dumps(shipment_data, ensure_ascii=False),
                    'address_updated',
                    now,
                    cid
                )
            )

        reply = (
            'Your corrected delivery address has been successfully '
            'updated. Thank you for confirming.'
        )

        record_message(cid, 'agent', reply)

        add_timeline(
            convo['awb'],
            'message',
            {
                'sender': 'agent',
                'intent': 'address_update_confirmed'
            },
            cid
        )

        return {'messages': [{'text': reply}]}


    # --------------------------------------------------
    # DUPLICATE PREPAID CONFIRMATION PROTECTION
    # --------------------------------------------------

    if (
        action == "confirm"
        and convo.get("outcome") == "prepaid"
    ):

        reply = (
            "Your order has already been switched to prepaid. "
            "No further payment action is needed."
        )

        record_message(
            cid,
            'agent',
            reply
        )

        add_timeline(
            convo['awb'],
            'message',
            {
                'sender': 'agent',
                'intent': 'prepaid_already_completed'
            },
            cid
        )

        return {
            'messages': [
                {'text': reply}
            ]
        }

    # --------------------------------------------------
    # CHECK PREVIOUS AGENT MESSAGE FOR YES CONFIRMATION
    # --------------------------------------------------

    previous_agent_message = next(
        (
            message.get("text", "").lower()
            for message in reversed(convo.get("messages", []))
            if message.get("sender") == "agent"
        ),
        ""
    )

    if (
        action == "confirm"
        and "prepaid" in previous_agent_message
        and "reply yes to confirm" in previous_agent_message
    ):
        action = "payment_mode"

    # --------------------------------------------------
    # CUSTOMER OPT-OUT
    # --------------------------------------------------

    if action == 'opt_out':

        t = TMSClient(api_key=api_key)

        try:
            await write_once(
                t,
                convo['awb'],
                'opt_out',
                {},
                cid
            )

        except Exception as e:
            raise HTTPException(
                502,
                f'Opt-out write failed; customer remains suppressed locally: {e}'
            )

        finally:
            await t.close()

        with connect() as c:
            c.execute(
                'UPDATE conversations SET opted_out=1,status=?,outcome=?,updated_at=? WHERE id=?',
                (
                    'closed',
                    'opt_out',
                    datetime.now(timezone.utc).isoformat(),
                    cid
                )
            )

        reply = TEMPLATES[lang]['stop']

    # --------------------------------------------------
    # CUSTOMER REFUSAL OR ABUSE
    # --------------------------------------------------

    elif action in ('abuse', 'rto'):

        if action == 'rto':

            t = TMSClient(api_key=api_key)

            try:
                await write_once(
                    t,
                    convo['awb'],
                    'rto',
                    {
                        'reason': 'customer_refused_or_not_ordered'
                    },
                    cid
                )

            except Exception as e:
                raise HTTPException(
                    502,
                    f'RTO write failed: {e}'
                )

            finally:
                await t.close()

        with connect() as c:
            c.execute(
                'UPDATE conversations SET status=?,outcome=?,updated_at=? WHERE id=?',
                (
                    'closed',
                    action,
                    datetime.now(timezone.utc).isoformat(),
                    cid
                )
            )

        reply = TEMPLATES[lang][
            'abuse' if action == 'abuse' else 'refuse'
        ]

    # --------------------------------------------------
    # COD TO PREPAID
    # --------------------------------------------------

    elif action == 'payment_mode':

        confirmation_words = [
            'yes',
            'haan',
            'हाँ',
            'ஆம்',
            'confirm',
            'ok'
        ]

        confirmed = any(
            word in text.lower()
            for word in confirmation_words
        )

        if confirmed:

            t = TMSClient(api_key=api_key)

            try:
                await write_once(
                    t,
                    convo['awb'],
                    'payment_mode',
                    {
                        'mode': 'prepaid'
                    },
                    cid
                )

            except Exception as e:
                raise HTTPException(
                    502,
                    f'Payment-mode write failed: {e}'
                )

            finally:
                await t.close()

            with connect() as c:
                c.execute(
                    'UPDATE conversations SET outcome=?,updated_at=? WHERE id=?',
                    (
                        'prepaid',
                        datetime.now(timezone.utc).isoformat(),
                        cid
                    )
                )

            reply = (
                'Your request to switch to prepaid has been recorded. '
                'The payment link will be provided by the delivery system.'
            )

        else:

            reply = (
                'Would you like to switch this order from cash on delivery '
                'to prepaid? Please reply YES to confirm.'
            )

    # ADDRESS CORRECTION
    elif action == 'address':

        details = extract_address_details(text)

        required = [
            details['line1'],
            details['landmark'],
            details['city'],
            details['pincode']
        ]

        if not all(required) or len(details['pincode']) != 6:
            reply = (
                'Please provide all address details in this format:\n'
                'House/Flat: ...\n'
                'Street: ...\n'
                'Landmark: ...\n'
                'City: ...\n'
                'Pincode: 6 digits'
            )

        else:
            t = TMSClient(api_key=api_key)

            try:
                service = await t.pincode(details['pincode'])

                ok = service.get(
                    'serviceable',
                    service.get(
                        'is_serviceable',
                        service.get('available', False)
                    )
                )

                if not ok:
                    reply = (
                        'This pincode is not serviceable. '
                        'Please provide another valid pincode.'
                    )

                else:
                    shipment_data = convo.get('shipment') or {}

                    shipment_data['pending_address_update'] = details

                    with connect() as c:
                        c.execute(
                            'UPDATE conversations SET shipment_json=?,updated_at=? WHERE id=?',
                            (
                                json.dumps(shipment_data, ensure_ascii=False),
                                datetime.now(timezone.utc).isoformat(),
                                cid
                            )
                        )

                    reply = (
                        'Your pincode is serviceable. Please confirm your corrected address:\n'
                        f"Address: {details['line1']}\n"
                        f"Landmark: {details['landmark']}\n"
                        f"City: {details['city']}\n"
                        f"Pincode: {details['pincode']}\n"
                        'Reply YES to confirm this address update.'
                    )

            except Exception:
                reply = (
                    'I could not verify that pincode right now. '
                    'Please try again shortly.'
                )

            finally:
                await t.close()


    # --------------------------------------------------
    # DELIVERY REATTEMPT
    # --------------------------------------------------

    elif action == 'reattempt':

        day_offset = (
            0 if any(
                x in text.lower()
                for x in ['today', 'aaj', 'आज']
            )
            else 1 if any(
                x in text.lower()
                for x in ['tomorrow', 'kal', 'कल', 'நாளை']
            )
            else 2 if any(
                x in text.lower()
                for x in ['day after', 'parso', 'परसों']
            )
            else None
        )

        slot = next(
            (
                s for s in ['morning', 'afternoon', 'evening']
                if s in text.lower()
            ),
            None
        )

        if day_offset is None or not slot:

            reply = TEMPLATES[lang]['slot']

        else:

            d = date.today() + timedelta(
                days=day_offset
            )

            if d.weekday() == 6:

                reply = (
                    'Sunday delivery is unavailable. '
                    'Please choose another day within the next 3 days.'
                )

            else:

                t = TMSClient(api_key=api_key)

                try:
                    await write_once(
                        t,
                        convo['awb'],
                        'reattempt',
                        {
                            'date': d.isoformat(),
                            'slot': slot,
                            'note': 'Customer-confirmed via NDR Rescue'
                        },
                        cid
                    )

                    with connect() as c:
                        c.execute(
                            'UPDATE conversations SET outcome=?,updated_at=? WHERE id=?',
                            (
                                f'reattempt:{d.isoformat()}:{slot}',
                                datetime.now(timezone.utc).isoformat(),
                                cid
                            )
                        )

                    reply = (
                        f'Your re-attempt is scheduled for '
                        f'{d.isoformat()}, {slot}. Thank you.'
                    )

                except Exception as e:

                    raise HTTPException(
                        502,
                        f'Reattempt write failed: {e}'
                    )

                finally:
                    await t.close()

    else:

        reply = TEMPLATES[lang]['slot']

    # --------------------------------------------------
    # SAVE AGENT REPLY AND TIMELINE
    # --------------------------------------------------

    record_message(
        cid,
        'agent',
        reply
    )

    add_timeline(
        convo['awb'],
        'message',
        {
            'sender': 'customer',
            'text': mask_pii(text),
            'intent': action
        },
        cid
    )

    with connect() as c:
        c.execute(
            'UPDATE conversations SET language=?,updated_at=? WHERE id=?',
            (
                lang,
                datetime.now(timezone.utc).isoformat(),
                cid
            )
        )

    return {
        'messages': [
            {'text': reply}
        ]
    }


# --------------------------------------------------
# CUSTOMER MESSAGE AND HUMAN TAKEOVER ENDPOINTS
# --------------------------------------------------

@app.post('/api/conversations/{cid}/messages')
async def customer_message(cid: str, body: CustomerMessage):

    return await handle_customer_message(
        cid,
        body.text,
        api_key=EVAL_KEYS.get(cid)
    )


@app.post('/api/conversations/{cid}/takeover')
async def takeover(cid: str, body: HumanTakeover):

    with connect() as c:

        cur = c.execute(
            'UPDATE conversations SET human_takeover=?,status=?,updated_at=? WHERE id=?',
            (
                int(body.enabled),
                'human' if body.enabled else 'open',
                datetime.now(timezone.utc).isoformat(),
                cid
            )
        )

        if cur.rowcount == 0:
            raise HTTPException(
                404,
                'Conversation not found'
            )

    convo = get_conversation(cid)

    add_timeline(
        convo['awb'],
        'human_takeover',
        {
            'enabled': body.enabled
        },
        cid
    )

    return {
        'ok': True,
        'human_takeover': body.enabled
    }


# --------------------------------------------------
# CONVERSATION AND TIMELINE ENDPOINTS
# --------------------------------------------------

@app.get('/api/conversations')
async def conversations():

    with connect() as c:

        rows = c.execute(
            'SELECT id,awb,brand,reason_code,language,status,outcome,opted_out,human_takeover,created_at,updated_at FROM conversations ORDER BY updated_at DESC'
        ).fetchall()

    return {
        'items': [
            dict(r) for r in rows
        ]
    }


@app.get('/api/conversations/{cid}')
async def conversation_detail(cid: str):

    d = get_conversation(cid)

    if not d:
        raise HTTPException(
            404,
            'Conversation not found'
        )

    return d


@app.get('/api/shipments/{awb}/timeline')
async def timeline(awb: str):

    with connect() as c:

        rows = c.execute(
            'SELECT event_type,detail_json,created_at FROM timeline WHERE awb=? ORDER BY id',
            (awb,)
        ).fetchall()

    return {
        'items': [
            {
                'event_type': r['event_type'],
                'detail': json.loads(r['detail_json']),
                'created_at': r['created_at']
            }
            for r in rows
        ]
    }


# --------------------------------------------------
# DASHBOARD METRICS
# --------------------------------------------------

@app.get('/api/metrics')
async def metrics():

    with connect() as c:

        total = c.execute(
            'SELECT COUNT(*) n FROM conversations'
        ).fetchone()['n']

        resolved = c.execute(
            "SELECT COUNT(*) n FROM conversations WHERE outcome IS NOT NULL AND outcome NOT IN ('abuse','rto','opt_out')"
        ).fetchone()['n']

        contacted = c.execute(
            "SELECT COUNT(DISTINCT conversation_id) n FROM messages WHERE sender='customer'"
        ).fetchone()['n']

    return {
        'contacted': contacted,
        'resolved': resolved,
        'total': total,
        'rescued_percent': round(
            100 * resolved / max(total, 1),
            1
        ),
        'cost_per_rescued_inr': None,
        'note': 'Add provider and hosting costs to calculate verified unit economics.'
    }


# --------------------------------------------------
# EVALUATION ENDPOINTS
# --------------------------------------------------

if settings.enable_eval:

    @app.post('/api/eval/conversations')
    async def eval_start(body: StartConversation):

        shipment = await load_shipment(
            body.awb,
            body.tms_api_key
        )

        result = await create_conversation(
            shipment
        )

        EVAL_KEYS[result['conversation_id']] = (
            body.tms_api_key
        )

        return result

    @app.post('/api/eval/conversations/{cid}/messages')
    async def eval_message(cid: str, body: CustomerMessage):

        return await handle_customer_message(
            cid,
            body.text,
            api_key=EVAL_KEYS.get(cid)
        )


# --------------------------------------------------
# FRONTEND HOME
# --------------------------------------------------

@app.get('/', response_class=HTMLResponse)
async def home():

    return (
        BASE / 'frontend' / 'index.html'
    ).read_text(
        encoding='utf-8'
    )
