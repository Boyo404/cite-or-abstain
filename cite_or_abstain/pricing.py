"""Prices per million tokens, the cost of a call and the spending cap.

Edit PRICES when the official page changes. A price that is not known is
None, never a guess: a call that uses it costs None, shown as "n/d".

Source: the price table of Anthropic's claude-api skill, cached 2026-11-03,
as copied in the project plan (section 6). [confirmar] on the official
pricing page before the live run.
"""

import math

PRICES_AS_OF = "2026-11-03"

PRICES = {
    # max_prompt_tokens: above it these prices do not apply (Haiku 5.5 is
    # dearer beyond 100K prompt tokens), so the cost is None.
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": None, "cache_write": None,
                         "max_prompt_tokens": 100_000},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.10, "cache_write": None,
                          "max_prompt_tokens": None},
}

_RATE = {
    "input_tokens": "input",
    "output_tokens": "output",
    "cache_read_input_tokens": "cache_read",
    "cache_creation_input_tokens": "cache_write",
}


def call_cost(model, usage, prices=PRICES):
    """USD for one call, or None when a price it needs is unknown."""
    table = prices.get(model)
    if table is None:
        return None
    prompt = usage["input_tokens"] + usage["cache_read_input_tokens"] + usage["cache_creation_input_tokens"]
    if table.get("max_prompt_tokens") is not None and prompt > table["max_prompt_tokens"]:
        return None
    total = 0.0
    for field, rate in _RATE.items():
        tokens = usage.get(field, 0)
        if not tokens:
            continue
        if table.get(rate) is None:
            return None
        total += tokens * table[rate] / 1_000_000
    return total


class BudgetExceeded(RuntimeError):
    pass


class PriceUnknown(RuntimeError):
    pass


class BudgetBackend:
    """Stops before the next call once `max_usd` is spent.

    The call that crosses the cap still completes, so a run can go over by at
    most one call. Without a known price the cap cannot be enforced, and the
    backend refuses to start or to go on.
    """

    def __init__(self, inner, model, max_usd, prices=PRICES):
        if isinstance(max_usd, bool) or not isinstance(max_usd, (int, float)) or not math.isfinite(max_usd) \
                or max_usd <= 0:
            raise ValueError("max_usd must be a finite amount above 0, got %r" % (max_usd,))
        if prices.get(model) is None or prices[model].get("input") is None or prices[model].get("output") is None:
            raise PriceUnknown("no price for %s in pricing.PRICES; --max-usd cannot be enforced" % model)
        self.inner = inner
        self.name = inner.name
        self.model = model
        self.max_usd = max_usd
        self.prices = prices
        self.spent = 0.0
        self.calls = 0
        self.unpriced = False

    def complete(self, system, messages, tools, key=None):
        if self.unpriced:
            raise PriceUnknown("a call used tokens without a known price; the cap cannot be enforced")
        if self.spent >= self.max_usd:
            raise BudgetExceeded("spent USD %.4f of %.2f" % (self.spent, self.max_usd))
        response = self.inner.complete(system, messages, tools, key)
        self.calls += 1
        cost = call_cost(self.model, response.usage, self.prices)
        if cost is None:
            # The call is paid already: return it so it gets recorded, and stop before the next one.
            self.unpriced = True
        else:
            self.spent += cost
        return response
