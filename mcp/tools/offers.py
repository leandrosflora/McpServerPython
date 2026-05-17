from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel, Field

from ..errors import bad_request, forbidden, upstream_error, upstream_unavailable
from ..registry import register_tool
from ..runtime import RequestContext


class GetLoanOffersIn(BaseModel):
    requestedAmount: float = Field(..., gt=0)


class Offer(BaseModel):
    id: str
    installment: Optional[float] = None
    termMonths: Optional[int] = None
    rateMonthly: Optional[float] = None
    totalCost: Optional[float] = None
    raw: Dict[str, Any] = Field(default_factory=dict)


class GetLoanOffersOut(BaseModel):
    offers: List[Dict[str, Any]]


@register_tool(name="get_loan_offers", description = "Busca Ofertas de Emprestio", input_model=GetLoanOffersIn, output_model=GetLoanOffersOut)
def get_loan_offers(inp: GetLoanOffersIn, ctx: RequestContext) -> Dict[str, Any]:
    sess = ctx.sess()

    customer_ref = sess.get("customerRef")
    eligibility_id = sess.get("eligibilityId")
    cpf_token = sess.get("cpfToken")

    if not customer_ref or not eligibility_id or not cpf_token:
        raise forbidden("Fluxo inválido: precisa customerRef + eligibilityId + cpfToken antes de buscar ofertas")

    url = f"{ctx.runtime.services.sim_auth.config.base_url}/api/simulacao/consignado/ofertas"
    payload = {
        "customerRef": customer_ref,
        "eligibilityId": eligibility_id,
        "cpfToken": cpf_token,
        "requestedAmount": float(inp.requestedAmount),
    }

    try:
        with httpx.Client(
            verify=ctx.runtime.services.sim_auth.config.verify_ssl,
            timeout=ctx.runtime.services.sim_auth.config.timeout,
        ) as client:
            r = client.post(url, json=payload, headers=ctx.runtime.services.sim_auth.headers())
            if r.status_code == 401:
                ctx.runtime.services.sim_auth.refresh()
                r = client.post(url, json=payload, headers=ctx.runtime.services.sim_auth.headers())
            r.raise_for_status()
            data = r.json() or {}

        offers = data.get("offers") or data.get("Offers") or []
        # persist last offers in session to support offer selection
        sess["last_offers"] = offers
        return {"offers": offers}

    except httpx.HTTPStatusError as e:
        raise upstream_error("Simulação API erro (ofertas)", status_code=e.response.status_code, retriable=True)
    except Exception as e:
        raise upstream_unavailable(f"Simulação API indisponível (ofertas): {str(e)}", retriable=True)
