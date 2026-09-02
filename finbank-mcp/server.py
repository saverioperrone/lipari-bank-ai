from fastmcp import FastMCP
import httpx
import os
from pathlib import Path

mcp = FastMCP("finbank-mcp")

# === CONFIG / AUTH ===
# Questo server nasce contro la versione MULTI-SERVICE del LipariBank, dove account
# e movement erano microservizi distinti su host/porte diverse. Contro lo Spring
# single-service del bootcamp le due variabili puntano entrambe allo stesso 8080:
# nessuna modifica al codice, solo config esterna (default gia' allineati).
ACCOUNT_SERVICE = os.environ.get("LIPARIBANK_ACCOUNT_SERVICE", "http://localhost:8080")
MOVEMENT_SERVICE = os.environ.get("LIPARIBANK_MOVEMENT_SERVICE", "http://localhost:8080")
# L'auth nel single-service vive sull'account service; override separato se serve.
AUTH_SERVICE = os.environ.get("LIPARIBANK_AUTH_SERVICE", ACCOUNT_SERVICE)

# Gli endpoint /api/** sono protetti da JWT (SecurityConfig: anyRequest().authenticated()),
# quindi ogni chiamata va autenticata. Credenziali sovrascrivibili da env.
USERNAME = os.environ.get("LIPARIBANK_USER", "alice")
PASSWORD = os.environ.get("LIPARIBANK_PASSWORD", "alice123")

_token: str | None = None


def _login() -> str:
    """Ottiene un JWT da /api/auth/login. Il token scade dopo 1 ora (JwtService)."""
    response = httpx.post(
        f"{AUTH_SERVICE}/api/auth/login",
        json={"username": USERNAME, "password": PASSWORD},
        timeout=5,
    )
    response.raise_for_status()
    return response.json()["token"]


def _authed_get(base_url: str, path: str, params: dict | None = None):
    """GET autenticata con refresh del token se scaduto o rifiutato."""
    global _token
    if _token is None:
        _token = _login()
    for attempt in (1, 2):
        response = httpx.get(
            f"{base_url}{path}",
            params=params,
            headers={"Authorization": f"Bearer {_token}"},
            timeout=5,
        )
        if response.status_code in (401, 403) and attempt == 1:
            _token = _login()   # token scaduto: rifai il login una volta sola
            continue
        response.raise_for_status()
        return response.json()

# === TOOLS ===


@mcp.tool()
def get_account_balance(account_id: int) -> dict:
    """Restituisce il saldo corrente di un account del LipariBank.

    Use this when the user (or the reviewing agent) needs to verify the actual balance
    of an account, especially before approving changes to balance-related code.

    Args:
        account_id: ID dell'account (intero positivo)

    Returns:
        dict con campi: account_id, balance (BigDecimal serializzato), currency, customer_name
    """
    return _authed_get(ACCOUNT_SERVICE, f"/api/accounts/{account_id}")


@mcp.tool()
def list_recent_movements(account_id: int, limit: int = 10) -> list[dict]:
    """Restituisce i movimenti recenti di un account del LipariBank.

    Use this to verify expected movements after a transfer, or to audit recent activity.

    Args:
        account_id: ID dell'account
        limit: Numero massimo di movimenti da ritornare (default 10, max 100)

    Returns:
        Lista di movimenti, ordinati per executedAt desc
    """
    if limit > 100:
        limit = 100
    # NB: GET /api/movements accetta solo `accountId`, il `limit` lato server non
    # esiste (MovementController.listByAccount) -> si tronca qui, client-side.
    movements = _authed_get(
        MOVEMENT_SERVICE, "/api/movements", params={"accountId": account_id}
    )
    return movements[:limit]


@mcp.tool()
def simulate_transfer_what_if(
    source_account_id: int, target_account_id: int, amount: float
) -> dict:
    """Simula un trasferimento SENZA eseguirlo (no side effect sul database).

    Use this to validate that a proposed code change produces the expected calculations
    BEFORE approving the change. The simulation does NOT touch real balances.

    Args:
        source_account_id: ID account source
        target_account_id: ID account target
        amount: Importo (positivo)

    Returns:
        dict con: source_balance_before, source_balance_after, target_balance_before,
                  target_balance_after, fees_estimated, would_succeed (bool), failure_reason
    """
    source = get_account_balance(source_account_id)
    target = get_account_balance(target_account_id)
    source_before = float(source["balance"])
    target_before = float(target["balance"])

    if amount <= 0:
        return {
            "would_succeed": False,
            "failure_reason": "amount must be positive",
        }
    if source_account_id == target_account_id:
        return {
            "would_succeed": False,
            "failure_reason": "source and target must differ",
        }
    if source_before < amount:
        return {
            "would_succeed": False,
            "failure_reason": "insufficient funds",
            "source_balance_before": source_before,
            "shortage": amount - source_before,
        }

    return {
        "would_succeed": True,
        "source_balance_before": source_before,
        "source_balance_after": source_before - amount,
        "target_balance_before": target_before,
        "target_balance_after": target_before + amount,
        "fees_estimated": 0.0,
    }


# === RESOURCES ===


@mcp.resource("policy://aml")
def aml_policy() -> str:
    """Policy AML interna del LipariBank — versione corrente."""
    return Path(__file__).parent.joinpath("resources/aml-policy.md").read_text(encoding="utf-8")


@mcp.resource("policy://banking-regulation")
def banking_regulation() -> str:
    """Estratto del regolamento operativo banking LipariBank — versione 2 (2026)."""
    return (
        Path(__file__).parent.joinpath("resources/banking-regulation-v2.md").read_text(encoding="utf-8")
    )


# === PROMPTS ===


@mcp.prompt()
def draft_compliance_report(audit_period_days: int = 30) -> str:
    """Template per bozza di compliance report periodico."""
    return f"""
Genera una bozza di compliance report per gli ultimi {audit_period_days} giorni del LipariBank.

Sezioni richieste:
1. Sommario operativo (numero movimenti, volume EUR, top 10 conti per volume)
2. Movimenti sospetti (>10K EUR singoli, smurfing < 10K aggregato, transfer circolari A→B→A)
3. PEP screening — count clienti PEP attivi, esiti screening
4. Audit trail — % movimenti con correlationId presente, gap identificati
5. Raccomandazioni operative + azioni preventive per il periodo successivo

Tono: formale, terza persona, factual.
Output: Markdown ben strutturato con heading per sezione.
"""


if __name__ == "__main__":
    mcp.run()  # transport stdio di default
