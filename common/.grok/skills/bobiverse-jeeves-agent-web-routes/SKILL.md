

## Harvested lessons (intake)

<!-- harvest-tip:intake-in_ens_74cfd108d087 -->
- BobReportWebhook matches only bob/v1/report, so /bob/v1/report/ws 404s at IIS until owned rule BobReportWsWebhook rewrites it, and the live webhooks.exe must be a green build that already contains that route. A curl timeout after 101 and received bytes means the socket stayed open (intake in_a71fbf6430d64250).
<!-- harvest-lessons-eof -->
