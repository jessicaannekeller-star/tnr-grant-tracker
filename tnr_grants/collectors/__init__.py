"""Collectors fetch data from the outside world. Each one is safe to fail:
an error is recorded and the rest of the pipeline keeps going."""

USER_AGENT = (
    "TNR-Grant-Tracker/1.0 (+https://github.com/; daily check of public grant pages)"
)
TIMEOUT = 30
