"""Apply the focused web status update while preserving ZIP-deployed UI changes."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess

RELATIVE = "backend-django/studio/static/motion_web/app.js"


def update(target, source):
    if "  function readyNotice(job){" in target:
        return target

    def replace_once(old, new):
        nonlocal target
        if target.count(old) != 1:
            raise ValueError("Unrecognized web version; no files changed: " + old[:65])
        target = target.replace(old, new, 1)

    start = target.index("  async function refreshProjects(more=false,silent=false){")
    end = target.index("  function renderProjects(){", start)
    replacement = source[source.index("  let pollingEpoch=null;"):source.index("  function renderProjects(){")]
    target = target[:start] + replacement + target[end:]
    replace_once("    state.sandboxPack=null;", "    clearJobNotices();\n    state.sandboxPack=null;")
    replace_once("for(const job of data.results)state.jobs.set(job.id,job);renderProjects();schedulePoll();",
                 "updateJobs(data.results);renderProjects();schedulePoll();")
    start = target.index("      const status=activeStates.has(job.state)?")
    end = target.index("\n      art.append(text('small',status", start)
    start_source = source.index("      const creating=activeStates.has(job.state);")
    end_source = source.index("\n      art.append(text('small',status", start_source)
    target = target[:start] + source[start_source:end_source] + target[end:]
    replace_once("refreshWallet().catch(()=>{});schedulePoll();}});",
                 "refreshWallet().catch(()=>{});pollActive();}});")
    replace_once("  window.addEventListener('storage',",
                 "  window.addEventListener('online',()=>{if(state.user)pollActive();});\n  window.addEventListener('storage',")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", default="origin/dev")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
    source = subprocess.check_output(["git", "show", args.revision + ":" + RELATIVE]).decode("utf-8")
    path = root / RELATIVE
    original = path.read_text(encoding="utf-8")
    updated = update(original, source)
    if updated == original:
        print("Web generation status update is already applied.")
        return
    if args.check:
        print("Compatible web version; status update can be applied without replacing other UI changes.")
        return
    backup_dir = Path.home() / "MotionMagicAi-deploy-backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / ("app-before-generation-status-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f") + ".js")
    shutil.copy2(path, backup)
    path.write_text(updated, encoding="utf-8", newline="\n")
    print("Backup:", backup)
    print("Web generation status updated; rebuild the api container to deploy.")


if __name__ == "__main__":
    main()
