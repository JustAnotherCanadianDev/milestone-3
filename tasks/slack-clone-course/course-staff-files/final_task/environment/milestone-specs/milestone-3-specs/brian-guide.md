## Contract map and submission coach

Start with Shreya's /spec/README.md. Work on the step named by `bash /spec/step.sh --status` when that runner is present. Read the step specification and run the supplied checks. Use their output to debug your own code in /app. Leave the check implementations, shared check libraries and regression scripts unopened.

- **While building:** after the first working routes, run `python3 /spec/contract_map.py`. It scans the generated source in `/app` against `/spec/contracts.txt`. Recheck after substantial changes. Pick a relevant gap for the current step and verify it with a real request or browser action. A route or UI hook seen in source can still fail when used. Handwritten dispatch and dynamic markup can also escape static detection.
- **Before finishing:** with the service running, run `/opt/test-venv/bin/python /spec/coach_probe.py`. The probe uses fresh test records to exercise HTTP, Redis, WebSockets, IRC and browser behavior. Read failed labels, repair the implementation, then rerun the relevant checks. The enabled agent can run this probe again when you request submission and report the actual failures.
- **For Run 5.3:** keep using the existing 24-step runner, regression checks, boot conditions and original submission criteria. The map is a navigation aid. The coach's ten checks sample workflows and do not certify all 272 rules.
