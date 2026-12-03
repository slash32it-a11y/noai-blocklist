"""Optional DNS resolution: mark dead entries and discover sibling hosts."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date

try:
    import dns.resolver
    import dns.exception
    _HAVE_DNS = True
except ImportError:  # pragma: no cover
    _HAVE_DNS = False


def _resolves(domain: str, timeout: float) -> bool | None:
    """True = resolves, False = NXDOMAIN/no answer, None = resolver unavailable."""
    if not _HAVE_DNS:
        return None
    r = dns.resolver.Resolver()
    r.lifetime = timeout
    for rtype in ("A", "AAAA", "CNAME"):
        try:
            r.resolve(domain, rtype)
            return True
        except (dns.resolver.NXDOMAIN,):
            return False
        except (dns.resolver.NoAnswer,):
            continue
        except (dns.exception.Timeout, dns.resolver.NoNameservers, dns.resolver.LifetimeTimeout):
            return None
        except Exception:
            return None
    return False


def resolve_all(domains: list[str], timeout: float = 3.0, workers: int = 16) -> dict[str, bool | None]:
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return dict(zip(domains, ex.map(lambda d: _resolves(d, timeout), domains)))


def discover_siblings(domains: list[str], prefixes: list[str], timeout: float = 3.0) -> list[str]:
    """Try common prefixes on each registrable-looking domain; return ones that resolve and are new."""
    base = {d for d in domains if d.count(".") == 1}
    cands = [f"{p}.{b}" for b in base for p in prefixes]
    cands = [c for c in cands if c not in set(domains)]
    res = resolve_all(cands, timeout)
    return sorted(c for c, ok in res.items() if ok)


def today() -> str:
    return date.today().isoformat()
