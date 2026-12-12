# Production launch city allowlist

Paid launch for this repository targets **Boston and Chicago only**. The canonical host allowlist is `LAUNCH_ALLOWLIST` in `backend/src/parkingbreaker/service_policy.py`.

`config.py` defaults `launch_allowlist` to `None` so local and test runs can inject the allowlist in pytest. **Production compose must not rely on that default for a paid cutover.**

Set an explicit allowlist in production environment (or wiring passed into `create_app`), for example:

```bash
# Comma-separated issuer hosts — must match service_policy.LAUNCH_ALLOWLIST members.
PB_LAUNCH_ALLOWLIST=boston.gov,cityofboston.gov,chicago.gov,parkingtickets.chicago.gov
```

If your deployment path reads allowlist only from Python wiring, pass `launch_allowlist=LAUNCH_ALLOWLIST` when constructing the customer API service. Nationwide paid holds must not occur accidentally because `None` was left in place at launch.