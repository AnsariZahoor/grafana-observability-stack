import json
import logging
import random
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.resources import Resource

OTEL_ENDPOINT = "otel-collector:4317"
SERVICE_NAME = "fastapi-app"
SERVICE_VERSION = "1.0.0"

resource = Resource.create({
    "service.name": SERVICE_NAME,
    "service.version": SERVICE_VERSION,
})


class StructuredLogger:
    """Emits JSON log lines so the full context is in the log body that Loki sees."""

    def __init__(self, logger: logging.Logger):
        self._logger = logger

    def _log(self, level: int, event: str, **ctx):
        payload = {"event": event, "service": SERVICE_NAME, "version": SERVICE_VERSION}
        payload.update(ctx)
        self._logger.log(level, json.dumps(payload, default=str))

    def debug(self, event: str, **ctx):
        self._log(logging.DEBUG, event, **ctx)

    def info(self, event: str, **ctx):
        self._log(logging.INFO, event, **ctx)

    def warning(self, event: str, **ctx):
        self._log(logging.WARNING, event, **ctx)

    def error(self, event: str, **ctx):
        self._log(logging.ERROR, event, **ctx)

    def critical(self, event: str, **ctx):
        self._log(logging.CRITICAL, event, **ctx)


def setup_logging() -> StructuredLogger:
    exporter = OTLPLogExporter(endpoint=OTEL_ENDPOINT, insecure=True)
    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(exporter))
    set_logger_provider(logger_provider)

    otel_handler = LoggingHandler(level=logging.DEBUG, logger_provider=logger_provider)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(logging.Formatter("%(message)s"))

    stdlib_logger = logging.getLogger(SERVICE_NAME)
    stdlib_logger.setLevel(logging.INFO)
    stdlib_logger.addHandler(otel_handler)
    stdlib_logger.addHandler(console_handler)
    stdlib_logger.propagate = False

    return StructuredLogger(stdlib_logger)


log = setup_logging()

PRODUCTS = ["widget", "gadget", "gizmo", "doohickey", "thingamajig"]
USERS = ["alice", "bob", "charlie", "diana", "eve"]


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("x-request-id", str(uuid.uuid4()))
        start = time.perf_counter()

        log.info(
            "request_started",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            client=request.client.host if request.client else "unknown",
        )

        try:
            response: Response = await call_next(request)
        except Exception as exc:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            log.error(
                "request_failed",
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                duration_ms=duration_ms,
                error=str(exc),
                error_type=type(exc).__name__,
            )
            raise

        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        log_fn = log.error if response.status_code >= 500 else (
            log.warning if response.status_code >= 400 else log.info
        )
        log_fn(
            "request_completed",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=duration_ms,
        )
        response.headers["x-request-id"] = request_id
        return response


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("app_started", service=SERVICE_NAME, version=SERVICE_VERSION)
    yield
    log.info("app_stopped", service=SERVICE_NAME, version=SERVICE_VERSION)


app = FastAPI(title="Demo Observability App", lifespan=lifespan)
app.add_middleware(RequestLoggingMiddleware)


REGIONS = ["us-east-1", "us-west-2", "eu-west-1", "ap-southeast-1"]
PAYMENT_METHODS = ["credit_card", "debit_card", "paypal", "apple_pay", "google_pay"]
CURRENCIES = ["USD", "EUR", "GBP", "SGD"]
SHIPPING = ["standard", "express", "overnight", "pickup"]
CATEGORIES = {"widget": "electronics", "gadget": "electronics", "gizmo": "accessories", "doohickey": "home", "thingamajig": "toys"}
COUPONS = [None, None, None, "SAVE10", "WELCOME20", "FLASH50", "VIP15"]
USER_AGENTS = [
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0)",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8)",
    "curl/8.4.0",
]


def _session_id():
    return f"sess_{uuid.uuid4().hex[:12]}"


@app.get("/")
def root():
    log.info(
        "health_check",
        status="healthy",
        uptime_seconds=round(time.time() - _app_start, 2),
        region=random.choice(REGIONS),
    )
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/order")
def create_order():
    order_id = f"ord_{uuid.uuid4().hex[:10]}"
    user = random.choice(USERS)
    product = random.choice(PRODUCTS)
    quantity = random.randint(1, 10)
    price = round(random.uniform(5.0, 100.0), 2)
    total = round(price * quantity, 2)
    payment_method = random.choice(PAYMENT_METHODS)
    currency = random.choice(CURRENCIES)
    shipping = random.choice(SHIPPING)
    coupon = random.choice(COUPONS)
    session_id = _session_id()
    region = random.choice(REGIONS)
    user_agent = random.choice(USER_AGENTS)

    log.info(
        "order_initiated",
        order_id=order_id, user=user, session_id=session_id,
        product=product, category=CATEGORIES[product],
        quantity=quantity, unit_price=price, currency=currency,
        payment_method=payment_method, shipping_method=shipping,
        region=region, user_agent=user_agent,
    )

    time.sleep(random.uniform(0.01, 0.3))

    log.debug(
        "payment_processing",
        order_id=order_id, user=user, payment_method=payment_method,
        amount=total, currency=currency,
    )

    if random.random() < 0.1:
        error_code = random.choice(["CARD_DECLINED", "INSUFFICIENT_FUNDS", "FRAUD_DETECTED", "GATEWAY_TIMEOUT"])
        log.error(
            "order_failed",
            order_id=order_id, user=user, session_id=session_id,
            product=product, category=CATEGORIES[product],
            quantity=quantity, total=total, currency=currency,
            payment_method=payment_method,
            error_code=error_code,
            reason=f"Payment gateway returned {error_code}",
            region=region,
        )
        log.warning(
            "refund_initiated",
            order_id=order_id, user=user,
            amount=total, currency=currency,
            reason=error_code,
        )
        raise HTTPException(status_code=500, detail="Payment declined")

    discount = 0
    if coupon:
        discount = round(total * int(coupon.replace("SAVE", "").replace("WELCOME", "").replace("FLASH", "").replace("VIP", "")) / 100, 2)
        log.info(
            "coupon_applied",
            order_id=order_id, user=user,
            coupon_code=coupon, discount_amount=discount, currency=currency,
            original_total=total, new_total=round(total - discount, 2),
        )

    final_total = round(total - discount, 2)

    log.info(
        "order_completed",
        order_id=order_id, user=user, session_id=session_id,
        product=product, category=CATEGORIES[product],
        quantity=quantity, unit_price=price,
        subtotal=total, discount=discount, final_total=final_total,
        currency=currency, payment_method=payment_method,
        shipping_method=shipping, coupon_code=coupon,
        region=region, user_agent=user_agent,
    )
    return {"order": {"order_id": order_id, "user": user, "product": product, "quantity": quantity, "total": final_total}}


@app.get("/checkout")
def checkout():
    checkout_id = f"chk_{uuid.uuid4().hex[:10]}"
    user = random.choice(USERS)
    items = random.randint(1, 5)
    total = round(random.uniform(10, 500), 2)
    payment_method = random.choice(PAYMENT_METHODS)
    currency = random.choice(CURRENCIES)
    shipping = random.choice(SHIPPING)
    session_id = _session_id()
    region = random.choice(REGIONS)

    log.info(
        "checkout_started",
        checkout_id=checkout_id, user=user, session_id=session_id,
        item_count=items, cart_total=total, currency=currency,
        payment_method=payment_method, shipping_method=shipping,
        region=region,
    )

    time.sleep(random.uniform(0.05, 0.5))

    if random.random() < 0.05:
        log.warning(
            "checkout_abandoned",
            checkout_id=checkout_id, user=user, session_id=session_id,
            item_count=items, cart_total=total, currency=currency,
            reason="session_timeout",
            region=region,
        )
        return {"checkout": {"status": "abandoned", "checkout_id": checkout_id}}

    tax = round(total * 0.08, 2)
    shipping_cost = round(random.uniform(3.99, 24.99), 2) if shipping != "pickup" else 0
    grand_total = round(total + tax + shipping_cost, 2)

    log.info(
        "checkout_completed",
        checkout_id=checkout_id, user=user, session_id=session_id,
        item_count=items, subtotal=total, tax=tax,
        shipping_cost=shipping_cost, grand_total=grand_total,
        currency=currency, payment_method=payment_method,
        shipping_method=shipping, region=region,
    )

    log.info(
        "confirmation_email_sent",
        checkout_id=checkout_id, user=user,
        email=f"{user}@example.com", grand_total=grand_total, currency=currency,
    )

    return {"checkout": {"checkout_id": checkout_id, "user": user, "items": items, "grand_total": grand_total}}


@app.get("/login")
def login():
    user = random.choice(USERS)
    session_id = _session_id()
    region = random.choice(REGIONS)
    user_agent = random.choice(USER_AGENTS)
    ip = f"{random.randint(10,200)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}"
    mfa = random.choice([True, False])

    if random.random() < 0.08:
        log.warning(
            "login_failed",
            user=user, ip_address=ip, user_agent=user_agent,
            region=region, reason="invalid_credentials",
            attempt_count=random.randint(1, 5),
        )
        return {"logged_in": None, "error": "invalid_credentials"}

    log.info(
        "user_authenticated",
        user=user, session_id=session_id,
        ip_address=ip, user_agent=user_agent,
        region=region, mfa_used=mfa,
        auth_method="password",
        roles=random.choice([["user"], ["user", "admin"], ["user", "editor"]]),
    )

    log.info(
        "session_created",
        user=user, session_id=session_id,
        ip_address=ip, region=region,
        ttl_minutes=random.choice([30, 60, 120, 480]),
    )

    return {"logged_in": user, "session_id": session_id}


@app.get("/logout")
def logout():
    user = random.choice(USERS)
    session_id = _session_id()
    session_duration = random.randint(30, 7200)
    pages_viewed = random.randint(1, 50)
    actions_taken = random.randint(0, 20)

    log.info(
        "user_logout",
        user=user, session_id=session_id,
        session_duration_seconds=session_duration,
        pages_viewed=pages_viewed,
        actions_taken=actions_taken,
        reason=random.choice(["user_initiated", "session_expired", "idle_timeout"]),
    )

    log.info(
        "session_destroyed",
        user=user, session_id=session_id,
        cleanup_status="success",
    )

    return {"logged_out": user}


@app.get("/error")
def trigger_error():
    error_id = f"err_{uuid.uuid4().hex[:10]}"
    error_type = random.choice([
        "DatabaseConnectionError", "TimeoutError", "MemoryError",
        "ValidationError", "ThirdPartyAPIError", "CacheError",
    ])
    component = random.choice(["payment-service", "inventory-service", "auth-service", "notification-service"])

    log.error(
        "unhandled_exception",
        error_id=error_id,
        error_type=error_type,
        component=component,
        message=f"{error_type} in {component}: operation timed out after 30s",
        stack_trace=f"Traceback (most recent call last):\n  File \"/app/{component}.py\", line {random.randint(10,500)}, in process\n    result = await self.execute()\n  {error_type}: connection refused",
        severity="critical" if error_type in ("DatabaseConnectionError", "MemoryError") else "error",
        region=random.choice(REGIONS),
        affected_users=random.randint(0, 100),
    )

    log.warning(
        "alert_triggered",
        error_id=error_id,
        alert_name=f"{component}_failure",
        notification_channels=["slack", "pagerduty"],
        on_call_team="platform-engineering",
    )

    raise HTTPException(status_code=500, detail="Intentional error")


@app.get("/simulate")
def simulate_traffic():
    """Generate a burst of mixed traffic."""
    batch_id = f"batch_{uuid.uuid4().hex[:8]}"
    action_count = random.randint(5, 15)

    log.info(
        "traffic_burst_started",
        batch_id=batch_id,
        planned_actions=action_count,
        source="load_test",
    )

    actions = []
    successes = 0
    failures = 0
    start = time.perf_counter()

    for i in range(action_count):
        action = random.choice(["order", "checkout", "login", "logout"])
        if action == "order":
            try:
                actions.append(create_order())
                successes += 1
            except HTTPException:
                actions.append({"order": "failed"})
                failures += 1
        elif action == "checkout":
            actions.append(checkout())
            successes += 1
        elif action == "login":
            result = login()
            actions.append(result)
            successes += 1 if result.get("logged_in") else 0
            failures += 0 if result.get("logged_in") else 1
        else:
            actions.append(logout())
            successes += 1

    duration_ms = round((time.perf_counter() - start) * 1000, 2)

    log.info(
        "traffic_burst_completed",
        batch_id=batch_id,
        total_actions=len(actions),
        successes=successes,
        failures=failures,
        success_rate=round(successes / max(len(actions), 1) * 100, 1),
        duration_ms=duration_ms,
        avg_action_ms=round(duration_ms / max(len(actions), 1), 2),
    )

    return {"simulated": len(actions), "batch_id": batch_id, "actions": actions}


_app_start = time.time()
