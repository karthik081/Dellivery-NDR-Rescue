import asyncio, hashlib, json, random, time
from datetime import datetime, timezone
import httpx
from .config import settings

class TMSUnavailable(RuntimeError): pass

class RateGate:
    """Conservative per-process limiter: at most 28 requests/minute/key."""
    def __init__(self): self.times=[]; self.lock=asyncio.Lock()
    async def wait(self):
        async with self.lock:
            now=time.monotonic(); self.times=[t for t in self.times if now-t<60]
            if len(self.times)>=28:
                await asyncio.sleep(max(0.1, 60-(now-self.times[0])))
                now=time.monotonic(); self.times=[t for t in self.times if now-t<60]
            self.times.append(time.monotonic())

class TMSClient:
    def __init__(self, api_key=None, base_url=None):
        self.api_key=api_key or settings.tms_api_key
        self.base_url=(base_url or settings.tms_base_url).rstrip('/')
        self.gate=RateGate()
        self.client=httpx.AsyncClient(timeout=20)
    async def close(self): await self.client.aclose()
    async def request(self, method, path, *, json_body=None, params=None, idempotency_key=None):
        if not self.api_key: raise TMSUnavailable('TMS_API_KEY is not configured')
        headers={'Authorization':f'Bearer {self.api_key}'}
        if idempotency_key: headers['Idempotency-Key']=idempotency_key
        last=None
        for attempt in range(5):
            await self.gate.wait()
            try:
                r=await self.client.request(method, self.base_url+path, headers=headers, json=json_body, params=params)
                if r.status_code==429:
                    delay=float(r.headers.get('Retry-After','2'))
                    await asyncio.sleep(min(delay,30)); continue
                if r.status_code>=500:
                    last=f'TMS {r.status_code}'; await asyncio.sleep(min(0.5*(2**attempt)+random.random()*0.2,8)); continue
                r.raise_for_status()
                return r.json() if r.content else {}
            except (httpx.TimeoutException, httpx.TransportError) as e:
                last=str(e); await asyncio.sleep(min(0.5*(2**attempt)+random.random()*0.2,8))
            except httpx.HTTPStatusError:
                raise
        raise TMSUnavailable(last or 'TMS request failed after retries')
    async def get_ndr(self, status='open', per_page=50):
        page=1; all_items=[]
        while page:
            data=await self.request('GET','/v1/ndr',params={'status':status,'page':page,'per_page':min(per_page,50)})
            items=data.get('items', data.get('ndr', data.get('data', [])))
            all_items.extend(items)
            page=data.get('next_page')
        return all_items
    async def get_shipment(self, awb): return await self.request('GET',f'/v1/shipments/{awb}')
    async def pincode(self, pincode): return await self.request('GET',f'/v1/pincodes/{pincode}')
    async def write(self, awb, action, payload, stable_key):
        path={'reattempt':'reattempt','address':'address','payment_mode':'payment-mode','rto':'rto','opt_out':'opt-out'}[action]
        key=hashlib.sha256(f'{awb}:{action}:{stable_key}'.encode()).hexdigest()
        return await self.request('POST',f'/v1/shipments/{awb}/{path}',json_body=payload,idempotency_key=key)
