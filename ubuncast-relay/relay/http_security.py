"""Strict, bounded JSON request parsing; keeps the relay standalone."""

import json
import math
import re


class RequestError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def read_json(headers, stream, limit):
    if headers.get_all("Transfer-Encoding"):
        raise RequestError("Transfer-Encoding is not supported.")
    lengths = headers.get_all("Content-Length", [])
    if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0]):
        raise RequestError("Send exactly one decimal Content-Length.")
    size = int(lengths[0])
    if not 0 < size <= limit:
        raise RequestError("Invalid request size.", 413)
    types = headers.get_all("Content-Type", [])
    if len(types) != 1 or types[0].split(";")[0].strip().lower() != "application/json":
        raise RequestError("Use application/json.", 415)

    try:
        raw = stream.read(size)
        if len(raw) != size:
            raise ValueError("Truncated body.")
        return strict_object(raw.decode("utf-8"))
    except (ValueError, UnicodeError, RecursionError, TimeoutError, OSError):
        raise RequestError("Invalid JSON request.") from None


def strict_object(text):
    """Decode a JSON object with identical rules for HTTP and WebSocket controls."""
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON member.")
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError("Non-finite JSON number.")

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Non-finite JSON number.")
        return number

    try:
        data = json.loads(text, object_pairs_hook=unique_object,
                          parse_constant=invalid_constant, parse_float=finite_float)
        if not isinstance(data, dict):
            raise ValueError("Expected an object.")
        pending = [(data, 1)]
        while pending:
            node, depth = pending.pop()
            if depth > 32:
                raise ValueError("JSON is too deeply nested.")
            children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else ()
            pending.extend((child, depth + 1) for child in children if isinstance(child, (dict, list)))
        return data
    except (ValueError, UnicodeError, RecursionError, TimeoutError, OSError):
        raise RequestError("Invalid JSON request.") from None
