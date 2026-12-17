"""Optional WebSocket gateway for tenant-scoped Redis Streams subscriptions.

Clients authenticate in the first WebSocket message (never in the URL), then
receive events from exactly one stream derived from verified membership.
"""
from __future__ import annotations
import asyncio, json, os, sqlite3
from pathlib import Path
import security_core, tenant_core

ROOT=Path(__file__).resolve().parents[1]
DB_PATH=Path(os.getenv("UNX2_DB_PATH",ROOT/"data"/"unx2.db"))

def tenant_for_token(token, tenant_id, secret):
    user=security_core.verify_bearer("Bearer "+token,secret)
    if not user: return None
    db=sqlite3.connect(DB_PATH); db.row_factory=sqlite3.Row
    try:
        role=tenant_core.require_membership(db,user["username"],tenant_id)
    except PermissionError:
        db.close(); return None
    db.close()
    if role not in ("admin","operator","reader"): return None
    return {"username":user["username"],"tenant_id":tenant_id,"role":role}

async def handler(connection):
    try:
        raw=await asyncio.wait_for(connection.recv(),timeout=10)
        auth=json.loads(raw)
        if not isinstance(auth,dict) or not isinstance(auth.get("token"),str) or not isinstance(auth.get("tenant_id"),str):
            await connection.close(code=4401,reason="authentication_required"); return
        secret=os.getenv("UNX2_AUTH_SECRET","")
        identity=tenant_for_token(auth["token"],auth["tenant_id"],secret)
        if not identity:
            await connection.close(code=4403,reason="tenant_access_denied"); return
        redis_url=os.getenv("UNX2_REDIS_URL")
        if not redis_url:
            await connection.close(code=1013,reason="redis_transport_not_configured"); return
        from redis.asyncio import Redis
        client=Redis.from_url(redis_url,decode_responses=True,socket_connect_timeout=2)
        await client.ping()
        stream="unx2:tenant:"+identity["tenant_id"]+":events"
        cursor="$"
        await connection.send(json.dumps({"type":"subscribed","tenant_id":identity["tenant_id"]}))
        while True:
            batches=await client.xread({stream:cursor},block=15000,count=100)
            for _,entries in batches:
                for event_id,fields in entries:
                    cursor=event_id
                    envelope=json.loads(fields["envelope"])
                    if envelope.get("tenant_id") != identity["tenant_id"]:
                        continue
                    await connection.send(json.dumps(envelope,separators=(",",":")))
    except asyncio.TimeoutError:
        await connection.close(code=4401,reason="authentication_timeout")
    except Exception:
        try: await connection.close(code=1011,reason="gateway_error")
        except Exception: pass
    finally:
        if "client" in locals():
            await client.aclose()

async def main():
    from websockets.asyncio.server import serve
    host=os.getenv("UNX2_WS_HOST","127.0.0.1")
    port=int(os.getenv("UNX2_WS_PORT","8090"))
    async with serve(handler,host,port,max_size=4096,ping_interval=20,ping_timeout=20):
        print(f"UNX2 Neural Bus WebSocket listening on ws://{host}:{port}")
        await asyncio.Future()

if __name__=="__main__":
    asyncio.run(main())
