from __future__ import annotations

from typing import Any, Dict, Optional

import httpx
from pydantic import BaseModel, Field

from ..errors import bad_request, forbidden, upstream_error, upstream_unavailable
from ..registry import register_tool
from ..runtime import RequestContext


class CreateContractIn(BaseModel):
    offerId: str = Field(..., min_length=2)
    idempotencyKey: str = Field(..., min_length=8)


class CreateContractOut(BaseModel):
    contractId: Optional[str] = None


@register_tool(name="create_contract", description = "Cria Contrato Pendente", input_model=CreateContractIn, output_model=CreateContractOut)
def create_contract(inp: CreateContractIn, ctx: RequestContext) -> Dict[str, Any]:
    sess = ctx.sess()
    customer_ref = sess.get("customerRef")
    cpf_token = sess.get("cpfToken")
    if not customer_ref or not cpf_token:
        raise forbidden("Fluxo inválido: precisa customerRef + cpfToken antes de contratar")

    idem_key = inp.idempotencyKey.strip()
    cached = ctx.runtime.idempotency.get(idem_key)
    if cached:
        return cached

    url = f"{ctx.runtime.services.form_auth.config.base_url}/api/contrato/criar"
    payload = {"customerRef": customer_ref, "offerId": inp.offerId, "cpfToken": cpf_token, "idempotencyKey": idem_key}

    try:
        with httpx.Client(
            verify=ctx.runtime.services.form_auth.config.verify_ssl,
            timeout=ctx.runtime.services.form_auth.config.timeout,
        ) as client:
            r = client.post(url, json=payload, headers=ctx.runtime.services.form_auth.headers())
            if r.status_code == 401:
                ctx.runtime.services.form_auth.refresh()
                r = client.post(url, json=payload, headers=ctx.runtime.services.form_auth.headers())
            r.raise_for_status()
            data = r.json() or {}

        contract_id = data.get("contractId") or data.get("ContractId") or data.get("id") or data.get("Id")
        out = {"contractId": contract_id}
        ctx.runtime.idempotency.put(idem_key, out)
        sess["last_contract_id"] = contract_id
        return out

    except httpx.HTTPStatusError as e:
        raise upstream_error("Formalização API erro (criar contrato)", status_code=e.response.status_code, retriable=True)
    except Exception as e:
        raise upstream_unavailable(f"Formalização API indisponível (criar contrato): {str(e)}", retriable=True)


class GetFormalizationLinkIn(BaseModel):
    contractId: str = Field(..., min_length=2)


class GetFormalizationLinkOut(BaseModel):
    formalizationUrl: Optional[str] = None
    expiresAt: Optional[str] = None


@register_tool(name="get_formalization_link", description="Inicia formalizacao", input_model=GetFormalizationLinkIn, output_model=GetFormalizationLinkOut)
def get_formalization_link(inp: GetFormalizationLinkIn, ctx: RequestContext) -> Dict[str, Any]:
    sess = ctx.sess()
    customer_ref = sess.get("customerRef")
    cpf_token = sess.get("cpfToken")
    if not customer_ref or not cpf_token:
        raise forbidden("Fluxo inválido: precisa customerRef + cpfToken antes de gerar link")

    contract_id = inp.contractId.strip()
    if not contract_id:
        raise bad_request("contractId obrigatório")

    url = f"{ctx.runtime.services.form_auth.config.base_url}/api/contrato/link-formalizacao"
    payload = {"customerRef": customer_ref, "contractId": contract_id, "cpfToken": cpf_token}

    try:
        with httpx.Client(
            verify=ctx.runtime.services.form_auth.config.verify_ssl,
            timeout=ctx.runtime.services.form_auth.config.timeout,
        ) as client:
            r = client.post(url, json=payload, headers=ctx.runtime.services.form_auth.headers())
            if r.status_code == 401:
                ctx.runtime.services.form_auth.refresh()
                r = client.post(url, json=payload, headers=ctx.runtime.services.form_auth.headers())
            r.raise_for_status()
            data = r.json() or {}

        return {
            "formalizationUrl": data.get("formalizationUrl") or data.get("FormalizationUrl"),
            "expiresAt": data.get("expiresAt") or data.get("ExpiresAt"),
        }

    except httpx.HTTPStatusError as e:
        raise upstream_error("Formalização API erro (link)", status_code=e.response.status_code, retriable=True)
    except Exception as e:
        raise upstream_unavailable(f"Formalização API indisponível (link): {str(e)}", retriable=True)
