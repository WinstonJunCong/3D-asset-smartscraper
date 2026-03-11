import os
import json
import logging

from config import BLACKLIST_FILE, AUTO_BLACKLIST_THRESHOLD, _STATIC_BLACKLIST, _STATIC_WHITELIST

logger = logging.getLogger(__name__)

# ─── Domain Blacklist ─────────────────────────────────────────────────────────


class DomainBlacklist:
    """Persistent blacklist that self-learns from scraping failures."""

    def __init__(self):
        self._blocked: set[str] = set(_STATIC_BLACKLIST)
        self._failures: dict[str, int] = {}
        self._load()

    # ── Persistence ──────────────────────────────────────────────────────────

    def _load(self):
        if os.path.exists(BLACKLIST_FILE):
            try:
                with open(BLACKLIST_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self._blocked.update(data.get("blocked", []))
                self._failures = data.get("failures", {})
                logger.info(
                    f"Loaded blacklist: {len(self._blocked)} blocked domains, "
                    f"{len(self._failures)} tracked domains"
                )
            except Exception as e:
                logger.warning(f"Could not load blacklist file: {e}")

    def _save(self):
        try:
            data = {
                "blocked":  sorted(self._blocked - _STATIC_BLACKLIST),
                "failures": self._failures,
            }
            with open(BLACKLIST_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.warning(f"Could not save blacklist file: {e}")

    # ── Public API ────────────────────────────────────────────────────────────

    def is_blocked(self, domain: str) -> bool:
        """Return True if the domain (or any parent domain) is blacklisted."""
        return any(
            domain == b or domain.endswith("." + b)
            for b in self._blocked
        )

    def record_failure(self, domain: str, zero_chars: bool):
        """Track domains that return empty content and auto-blacklist repeat offenders."""
        if domain in self._blocked:
            return

        # Never auto-blacklist our critical 3D asset hubs
        if any(domain == w or domain.endswith("." + w) for w in _STATIC_WHITELIST):
            return

        if zero_chars:
            self._failures[domain] = self._failures.get(domain, 0) + 1
            if self._failures[domain] >= AUTO_BLACKLIST_THRESHOLD:
                self._blocked.add(domain)
                logger.warning(
                    f"[BLACKLIST] Auto-blacklisted '{domain}' after "
                    f"{self._failures[domain]} zero-content failures."
                )
                self._save()


# Module-level singleton — imported by other modules
BLACKLIST = DomainBlacklist()
