# Security policy

## Reporting a vulnerability

Please do not open a public issue. Use **Security -> Report a vulnerability** on this repository to send a
private report, with steps to reproduce. Fixes are released against the latest version only.

## Running PageHound safely

- Set a long random `AUTH_SECRET` and serve both services over HTTPS.
- There are no accounts: anyone who can open the page can use it, in their own private space, and spends your NVIDIA API
  key. If the page is public, set `DEMO_MODE=true`. If it should not be public, put it behind your proxy's authentication.
- Set `CORS_ORIGINS` to your web address only.
- Creating spaces is rate limited per client IP, in memory. Behind a reverse proxy, also rate limit at the proxy.
- Demo limits are per space. Clearing browser storage gives a new space, so `DEMO_MAX_QUESTIONS_TOTAL` is what caps your bill.
- Document text and questions are sent to NVIDIA NIM for embedding and generation. If you set `SERPER_API_KEY` and
  `DEMO_MODE` is off, questions your documents can't answer are also sent to Serper. Do not index documents you are not allowed to send to those services.
