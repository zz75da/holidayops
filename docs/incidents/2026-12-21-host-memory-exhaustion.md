# Incident 2026-12-21: development host ran out of memory

**Impact.** The Windows host (16 GB RAM) exhausted its commit limit during phase 2 work and
crashed; no project data was lost (database in a Docker volume, work in git and on disk).

**Timeline.**
1. Phase 2 started pulling the `ollama/ollama` image into Docker (VM capped at 9.7 GB) while
   the IDE, the browser and the test suite were running.
2. Free RAM fell to 0.1 GB and commit reached 100 % of 63.8 GB; processes could no longer
   start (`uv_spawn`, `fork` failed). Work stopped; the host was rebooted.
3. After the reboot, `tasks.ps1 mem` showed 240, then 288 `rundll32` processes growing over
   half an hour, with no visible command line from a non-admin shell.

**Root cause (found by the owner).** The NVIDIA LocalSystem Container service
(`nvcontainer.exe`) crash-looped: Windows restarted it about every 10 s and each start left a
hung `rundll32 ... nvstreamsrv\rxdiag.dll` process (392 at peak). Combined with a large Docker
VM, a browser and the tests, the host ran out of memory. Not caused by project code.

**Fix.** Service disabled, hung processes killed, OEM bloatware (SmartByte) uninstalled,
host rebooted: `rundll32` count back to 0. Docker VM capped at 6.2 GB (`.wslconfig`).

**Prevention in the project.**
- `tasks.ps1 mem`: RAM, commit, free disk, top 15 processes and the `rundll32` count (warning
  above 20); exit code 2 below 2 GB free RAM or above 80 % commit.
- Heavy steps (model download, benchmark, image build, full integration suite) run only after
  a `mem` reading, with the browser closed, and are followed by another reading.
- The benchmark checks memory after every email and stops at the same limits
  (`holidayops_core.evaluation.memguard`), unloading the model even when it stops.
- Native Windows Ollama instead of the Docker image (ADR 018).

**Noted, not acted on.** VS Code spawns `docker.exe` about every 2 s while Docker Desktop is
closed (container extension polling): not a leak, watched in `mem` readings.
