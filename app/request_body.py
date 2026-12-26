"""Shared helpers for the loopback services' fixed-length requests."""
import time


def declared_length(headers):
    """Return a bounded decimal field only when one length describes this body."""
    values = headers.get_all('Content-Length', [])
    if len(values) != 1 or 'Transfer-Encoding' in headers:
        return None
    length = values[0].strip()
    if len(length) > 6 or not length.isascii() or not length.isdigit():
        return None
    return int(length)


def discard_rejected_body(request, limit):
    """Keep Windows from resetting a POST before the caller receives its error."""
    if request.command != 'POST' or getattr(request, '_body_consumed', False):
        return
    remaining = declared_length(request.headers)
    # Include small over-limit requests. Do not parse the rejected body or
    # let a partial upload hold the request thread beyond one short deadline.
    if not remaining or remaining > limit + 8192:
        return
    previous = request.connection.gettimeout()
    try:
        deadline = time.monotonic() + 0.25
        while remaining:
            wait = deadline - time.monotonic()
            if wait <= 0:
                break
            request.connection.settimeout(wait)
            chunk = request.rfile.read1(min(remaining, 8192))
            if not chunk:
                break
            remaining -= len(chunk)
    except OSError:
        pass
    finally:
        request._body_consumed = True
        request.connection.settimeout(previous)
