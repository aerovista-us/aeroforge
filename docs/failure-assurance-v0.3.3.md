# Failure assurance V0.3.3
Draft; no production admission. Stacked on PR #9 at 8ee4c1f.
Only fixed probes on explicitly approved disposable rootless worker. Same 128 MiB, no swap, 0.25 CPU, 32 PID, no network or mounts, read-only root. OOM requires Docker OOMKilled and exit 137; PID requires bounded EAGAIN and clean exit; timeout requires readiness, host timeout, explicit kill and stopped state. Every case requires verified named-container removal. Host preflight before and after each case. No repo workload or production credentials.
Run only on disposable worker:
`python3 scripts/forge_failure_assurance.py --image-id SHA256_LOCAL_IMAGE --approve-runtime --output failure-assurance.json`
GitHub workflow stores evidence and SHA-256 manifest. Hashes are integrity receipts, not cryptographic identity signatures. Unit mocks are not runtime proof. Cancellation of actual ForgeRunner queue jobs, daemon interruption/reboot recovery, host health under sustained load, independent review and permanent worker remain required. Do not merge or enable production based solely on this test.
