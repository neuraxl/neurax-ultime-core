"""Long-running retry worker for the UNX2 Neural Bus outbox."""
from __future__ import annotations
import logging, os, signal, threading, time
import main, neural_bus

logging.basicConfig(level=os.getenv("UNX2_LOG_LEVEL","INFO"),
                    format="%(asctime)s %(levelname)s %(message)s")
STOP=threading.Event()

def request_stop(signum, frame):
    STOP.set()

def run():
    interval=max(1.0,float(os.getenv("UNX2_BUS_POLL_SECONDS","3")))
    batch=max(1,min(int(os.getenv("UNX2_BUS_BATCH_SIZE","100")),500))
    main.init_db()
    signal.signal(signal.SIGTERM,request_stop)
    signal.signal(signal.SIGINT,request_stop)
    logging.info("Neural Bus worker started; poll=%ss batch=%s",interval,batch)
    while not STOP.is_set():
        result=neural_bus.dispatch_pending(main.connect,limit=batch)
        if result["status"] not in ("local_only","connected"):
            logging.warning("Neural Bus transport status: %s",result)
        elif result.get("delivered",0):
            logging.info("Neural Bus delivered=%s pending=%s dead_letter=%s",
                         result["delivered"],result["pending"],result.get("dead_letter",0))
        STOP.wait(interval)
    logging.info("Neural Bus worker stopped cleanly")

if __name__=="__main__":
    run()
