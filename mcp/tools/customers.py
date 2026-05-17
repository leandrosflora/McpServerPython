from __future__ import annotations

from typing import Any, Dict, Optional

import httpx
from pydantic import BaseModel, Field

from ..errors import bad_request, conflict, upstream_error, upstream_unavailable
from ..registry import register_tool
from ..runtime import RequestContext


def _digits(s: str) -> str:
    return "".join([c for c in (s or "") if c.isdigit()])


def _bind_channel(sess: Dict[str, Any], channel: str):
    if "channel" not in sess:
        sess["channel"] = channel
    elif sess["channel"] != channel:
        raise conflict("channel não bate com a jornada correlationId")


def _bind_customer(sess: Dict[str, Any], customer_ref: str):
    if "customerRef" not in sess:
        sess["customerRef"] = customer_ref
    elif sess["customerRef"] != customer_ref:
        raise conflict("customerRef não bate com a jornada (correlationId)")


class LookupCustomerByPhoneIn(BaseModel):
    phone: str = Field(..., description="Telefone E.164, ex: +5511999999999")


class LookupCustomerByPhoneOut(BaseModel):
    found: bool
    customerRef: Optional[str] = None
    cpfRequired: bool = False


@register_tool(name="lookup_customer_by_phone", description = "Busca Cliente pelo telefone",input_model=LookupCustomerByPhoneIn, output_model=LookupCustomerByPhoneOut)
def lookup_customer_by_phone(inp: LookupCustomerByPhoneIn, ctx: RequestContext) -> Dict[str, Any]:
    phone = inp.phone.strip()
    if not phone:
        raise bad_request("phone obrigatório")

    sess = ctx.sess()
    _bind_channel(sess, ctx.mcp.channel)

    url = f"{ctx.runtime.services.clientes_auth.config.base_url}/api/cliente/por-telefone"
    try:
        with httpx.Client(
            verify=ctx.runtime.services.clientes_auth.config.verify_ssl,
            timeout=ctx.runtime.services.clientes_auth.config.timeout,
        ) as client:
            r = client.get(url, params={"telefone": phone}, headers=ctx.runtime.services.clientes_auth.headers())
            if r.status_code == 401:
                ctx.runtime.services.clientes_auth.refresh()
                r = client.get(url, params={"telefone": phone}, headers=ctx.runtime.services.clientes_auth.headers())
            if r.status_code == 404:
                return {"found": False}
            r.raise_for_status()
            data = r.json() or {}

        customer_ref = data.get("customerRef") or data.get("CustomerRef") or data.get("id") or data.get("Id")
        cpf_required = bool(data.get("cpfRequired") or data.get("CpfRequired") or data.get("requiresCpf") or data.get("RequiresCpf") or True)

        # Em muitos casos, o endpoint de lookup não pode devolver customerRef completo sem validar CPF.
        if customer_ref:
            _bind_customer(sess, customer_ref)

        # Marca como "lookup feito"
        sess["lookup_done"] = True
        # Se API já devolveu que não precisa CPF, marca identity_resolved.
        if not cpf_required and customer_ref:
            sess["identity_resolved"] = True
            sess["cpfToken"] = data.get("cpfToken") or data.get("CpfToken")  # pode vir pronto

        return {"found": True, "customerRef": customer_ref, "cpfRequired": cpf_required}

    except httpx.HTTPStatusError as e:
        raise upstream_error("Clientes API erro (por-telefone)", status_code=e.response.status_code, retriable=True)
    except Exception as e:
        raise upstream_unavailable(f"Clientes API indisponível (por-telefone): {str(e)}", retriable=True)


class ResolveIdentityByCpfIn(BaseModel):
    phone: str = Field(..., description="Telefone")
    cpf: str = Field(..., description="CPF (pode vir com pontuação)")


class ResolveIdentityByCpfOut(BaseModel):
    resolved: bool
    customerRef: Optional[str] = None
    cpfToken: Optional[str] = None


@register_tool(name="resolve_identity_by_cpf", description="Valida CPF", input_model=ResolveIdentityByCpfIn, output_model=ResolveIdentityByCpfOut)
def resolve_identity_by_cpf(inp: ResolveIdentityByCpfIn, ctx: RequestContext) -> Dict[str, Any]:
    phone = inp.phone.strip()
    cpf = _digits(inp.cpf)
    if not phone:
        raise bad_request("phone obrigatório")
    if len(cpf) != 11:
        raise bad_request("CPF inválido (esperado 11 dígitos)")

    sess = ctx.sess()
    _bind_channel(sess, ctx.mcp.channel)

    url = f"{ctx.runtime.services.clientes_auth.config.base_url}/api/cliente/validar-cpf"
    payload = {"telefone": phone, "cpf": cpf}

    try:
        with httpx.Client(
            verify=ctx.runtime.services.clientes_auth.config.verify_ssl,
            timeout=ctx.runtime.services.clientes_auth.config.timeout,
        ) as client:
            r = client.post(url, json=payload, headers=ctx.runtime.services.clientes_auth.headers())
            if r.status_code == 401:
                ctx.runtime.services.clientes_auth.refresh()
                r = client.post(url, json=payload, headers=ctx.runtime.services.clientes_auth.headers())
            if r.status_code == 404:
                return {"resolved": False}
            r.raise_for_status()
            data = r.json() or {}

        resolved = bool(data.get("resolved") or data.get("Resolved") or data.get("ok") or data.get("Ok") or True)
        if not resolved:
            return {"resolved": False}

        customer_ref = data.get("customerRef") or data.get("CustomerRef")
        cpf_token = data.get("cpfToken") or data.get("CpfToken") or data.get("token") or data.get("Token")

        if customer_ref:
            _bind_customer(sess, customer_ref)
        if cpf_token:
            sess["cpfToken"] = cpf_token

        sess["identity_resolved"] = True
        return {"resolved": True, "customerRef": customer_ref, "cpfToken": cpf_token}

    except httpx.HTTPStatusError as e:
        raise upstream_error("Clientes API erro (validar-cpf)", status_code=e.response.status_code, retriable=True)
    except Exception as e:
        raise upstream_unavailable(f"Clientes API indisponível (validar-cpf): {str(e)}", retriable=True)


class GetIdentityContextIn(BaseModel):
    pass


class GetIdentityContextOut(BaseModel):
    hasIdentity: bool
    customerRef: Optional[str] = None
    cpfToken: Optional[str] = None


@register_tool(name="get_identity_context", description="Contextualiza", input_model=GetIdentityContextIn, output_model=GetIdentityContextOut)
def get_identity_context(_: GetIdentityContextIn, ctx: RequestContext) -> Dict[str, Any]:
    sess = ctx.sess()
    return {
        "hasIdentity": bool(sess.get("identity_resolved")),
        "customerRef": sess.get("customerRef"),
        "cpfToken": sess.get("cpfToken"),
    }
