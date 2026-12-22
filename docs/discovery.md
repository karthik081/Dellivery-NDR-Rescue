# Discovery note — Dellivery NDR Rescue

## Users and workflow
- **Customer:** receives a chat after a failed delivery and can request a new slot, correct an address, switch COD to prepaid, refuse the order, or opt out.
- **NDR desk agent:** monitors unresolved shipments, reviews the conversation and takes over when needed.
- **Ops head:** tracks contact, resolution, rescue and time-to-resolution metrics.
- **TMS/courier system:** remains the source of truth for shipment state, reattempts, address changes, payment mode and RTO.

Today, the 40-person NDR desk calls customers from spreadsheets. The brief reports approximately 35% reach, often after a courier has marked the shipment for return. Each RTO costs the brand ₹150–₹200.

## Success measures
Pilot target: reach every NDR customer within 30 minutes. Four-week business targets: reduce RTO from 31% to below 24%, reattempt success above 70%, and median resolution under two hours. Operational measures: contacted / eligible NDRs, resolved / contacted, rescued / eligible, median resolution time, reminder rate, human takeover rate, opt-outs, TMS write failures, and cost per rescued shipment. Cost per rescue must include actual messaging, model, hosting and operations costs; it must not be fabricated.

## Scope
- Poll the paginated TMS NDR feed (50/page); webhooks may supplement polling but are not the only ingestion path.
- Chat in English, Hindi, Hinglish and Tamil; handle not reachable, address issue, future delivery, customer refusal and COD-not-ready paths.
- Support reattempt today through three days ahead, excluding Sundays; slots are morning, afternoon and evening.
- Validate pincode serviceability before address write-back; require house/flat, landmark and pincode.
- Switch COD to prepaid only on explicit consent; close politely on refusal/abuse; one reminder maximum; STOP invokes opt-out and suppresses further messages.
- Write outcomes to TMS and retain a per-shipment timeline; ops console supports filters, conversation review, human takeover and metrics.

## Non-scope for the five-day pilot
- Production WhatsApp Business API approval and template registration; the pilot uses a WhatsApp-style web chat.
- Autonomous refunds, discounts, delivery-fee waivers or negotiations.
- Voice calling, multi-region infrastructure and advanced ML training.
- Replacing TMS as shipment source of truth.

## Risks and mitigations
- **TMS 5xx / lost write response:** bounded exponential retry, Retry-After handling, stable Idempotency-Key, action ledger and reconciliation before retrying uncertain writes.
- **Rate limit:** conservative per-process request gate below 30/minute; production multi-instance deployments need a shared limiter.
- **PII exposure:** mask phone, email and pincode in application event logs; do not send raw customer identifiers or address to third-party model prompts. Restrict database and log access.
- **Wrong language or intent:** detect script/language, retain explicit confirmation before writes, offer human takeover for low confidence.
- **Bad date/slot/address:** validate dates, Sunday restriction and pincode serviceability; never invent missing structured fields.
- **Abuse / STOP:** close abuse politely; opt out immediately and suppress all subsequent outbound messages.
- **Reminder duplication:** persist reminder-sent state and enforce a single reminder per conversation in the scheduled worker (deployment hardening item).
