# FR-B IIS rewrite for airc

Depends-on: #14730 #14731

## Goal

IIS site `irc-ntsa` rewrites `^bob/v1/airc` to `127.0.0.1:7700`. No portable route code in this issue.

## Success

| id | metric | target | how measured | fail-when |
|----|--------|--------|--------------|-----------|
| S1 | Rewrite rule | public `/bob/v1/airc/procedure` reaches bobcallback | `pytest jeeves/tests/test_airc_iis_rewrite.py` | rule missing or path is not rewritten |

## Shape

Primary: service

LOCKED

## Testable

`pytest jeeves/tests/test_airc_iis_rewrite.py` in CI.
