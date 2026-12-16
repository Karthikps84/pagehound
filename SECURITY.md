# Security policy

## Reporting a vulnerability

Please do not open a public issue. Use **Security -> Report a vulnerability** on this repository to send a
private report, with steps to reproduce. Fixes are released against the latest version only.

## Running PageHound safely

- Set a long random `AUTH_SECRET` and serve both services over HTTPS.
- Set `ALLOW_SIGNUP=false` after creating your accounts. Every user spends your NVIDIA API key.
- Set `CORS_ORIGINS` to your web address only.
- Login and sign-up are rate limited per client IP, in memory. Behind a reverse proxy, also rate limit at the proxy.
- Document text and questions are sent to NVIDIA NIM for embedding and generation, and search queries go to Serper
  if you set `SERPER_API_KEY`. Do not index documents you are not allowed to send to those services.
