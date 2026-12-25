"""Distinguer un document instruit d'une réponse inexploitable du validateur."""

from typing import Any


def validator_result(payload: Any) -> dict[str, Any]:
    messages = payload.get("messages") if isinstance(payload, dict) else None
    valid_messages = isinstance(messages, list) and all(
        isinstance(item, dict)
        and item.get("type") in {"error", "info", "non-document-error"}
        and (
            item.get("type") == "non-document-error"
            or isinstance(item.get("message"), str)
            and bool(item["message"].strip())
        )
        for item in messages
    )
    non_document_errors = (
        sum(item.get("type") == "non-document-error" for item in messages)
        if valid_messages
        else 0
    )
    if not valid_messages or non_document_errors:
        return {
            "status": "not_collected",
            "executed": False,
            "reason": "non_document_error"
            if non_document_errors
            else "invalid_validator_response",
            "non_document_error_count": non_document_errors,
            "errors": None,
            "warnings": None,
        }
    return {
        "status": "collected",
        "executed": True,
        "reason": None,
        "non_document_error_count": 0,
        "errors": sum(item.get("type") == "error" for item in messages),
        "warnings": sum(item.get("subType") == "warning" for item in messages),
    }


def merge_width_payloads(payloads: dict[int, Any]) -> dict[str, Any]:
    """Fusionner les réponses obtenues à chaque largeur en une vue unique.

    La vue reste lisible par ``validator_result`` : chaque message porte en plus
    ``widths``, les largeurs où il apparaît. Le n-ième exemplaire d'un même
    message est rapproché d'une largeur à l'autre, ce qui conserve le compte
    d'une validation à une seule largeur. Une largeur non instruite rend la page
    non collectée, sans quoi un DOM jamais validé passerait pour valide.
    """
    merged: list[dict[str, Any]] = []
    index: dict[tuple, dict[str, Any]] = {}
    for width, payload in payloads.items():
        result = validator_result(payload)
        if not result["executed"]:
            cause = (
                payload.get("execution_failure") if isinstance(payload, dict) else None
            )
            merged.append(
                {
                    "type": "non-document-error",
                    "message": f"Largeur {width} px non validée : {cause or result['reason']}",
                    "widths": [width],
                }
            )
            continue
        seen: dict[tuple, int] = {}
        for message in payload["messages"]:
            base = tuple(
                message.get(key) for key in ("type", "subType", "message", "extract")
            )
            seen[base] = seen.get(base, 0) + 1
            key = (*base, seen[base])
            if key in index:
                index[key]["widths"].append(width)
            else:
                index[key] = {**message, "widths": [width]}
                merged.append(index[key])
    return {"messages": merged, "widths": list(payloads)}
