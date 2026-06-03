from __future__ import annotations

from typing import Any, Dict, Optional

import httpx
from pydantic import BaseModel, Field

from ..errors import bad_request, conflict, forbidden, upstream_error, upstream_unavailable
from ..registry import register_tool
from ..runtime import RequestContext


def _first_present(data: Dict[str, Any], *keys: str, default: Any = None) -> Any:
    for key in keys:
        if key in data and data[key] is not None:
            return data[key]
    return default


def _bind_customer(sess: Dict[str, Any], customer_ref: str):
    if "customerRef" not in sess:
        sess["customerRef"] = customer_ref
    elif sess["customerRef"] != customer_ref:
        raise conflict("customerRef não bate com a jornada (correlationId)")


def _require_identity(sess: Dict[str, Any], channel: str):
    # regra do seu server antigo: no whatsapp precisa ter identidade resolvida antes de prosseguir
    if channel == "whatsapp" and not sess.get("identity_resolved"):
        raise forbidden("Fluxo inválido (whatsapp): resolva CPF antes de elegibilidade")


class CheckEligibilityIn(BaseModel):
    customerRef: str = Field(..., description="Referência do cliente")
    channel: str = Field(..., description="Canal do pedido (app|web|whatsapp|agencia)")


class CheckEligibilityOut(BaseModel):
    eligible: bool
    eligibilityId: Optional[str] = None
    reasonCode: Optional[str] = None


@register_tool(name="check_eligibility", description="Verifica Elegibilidade Cliente", input_model=CheckEligibilityIn, output_model=CheckEligibilityOut)
def check_eligibility(inp: CheckEligibilityIn, ctx: RequestContext) -> Dict[str, Any]:
    customer_ref = inp.customerRef.strip()
    channel = inp.channel.strip()

    if not customer_ref:
        raise bad_request("customerRef obrigatório")
    if channel not in {"app", "web", "whatsapp", "agencia"}:
        raise bad_request("channel inválido")

    sess = ctx.sess()
    _bind_customer(sess, customer_ref)
    _require_identity(sess, ctx.mcp.channel)

    cpf_token = sess.get("cpfToken")
    if not cpf_token:
        raise forbidden("Identidade sem cpfToken; resolva CPF novamente")

    url = f"{ctx.runtime.services.eleg_auth.config.base_url}/api/elegibilidade/verificar"
    payload = {"customerRef": customer_ref, "channel": channel, "cpfToken": cpf_token}

    try:
        with httpx.Client(
            verify=ctx.runtime.services.eleg_auth.config.verify_ssl,
            timeout=ctx.runtime.services.eleg_auth.config.timeout,
        ) as client:
            r = client.post(url, json=payload, headers=ctx.runtime.services.eleg_auth.headers())
            if r.status_code == 401:
                ctx.runtime.services.eleg_auth.refresh()
                r = client.post(url, json=payload, headers=ctx.runtime.services.eleg_auth.headers())
            r.raise_for_status()
            data = r.json() or {}

        eligible = bool(_first_present(data, "eligible", "Eligible", default=True))
        eligibility_id = _first_present(data, "eligibilityId", "EligibilityId")
        reason = _first_present(data, "reasonCode", "ReasonCode")

        if eligibility_id:
            sess["eligibilityId"] = eligibility_id

        return {"eligible": eligible, "eligibilityId": eligibility_id, "reasonCode": reason}

    except httpx.HTTPStatusError as e:
        raise upstream_error("Elegibilidade API erro (verificar)", status_code=e.response.status_code, retriable=True)
    except Exception as e:
        raise upstream_unavailable(f"Elegibilidade API indisponível (verificar): {str(e)}", retriable=True)
