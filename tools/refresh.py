"""Refresh the public Hex-Sight record from the private HexSight repo.

One command updates, with real numbers only:
  - Changelog README: every merged change, by US Eastern day
  - Profile work strip and badges (counts, daily chart, date counted)
  - Profile "Latest shipped" list
Then it commits as HexSight (no other credit) and pushes, unless --dry-run.

Usage:
  python3 -I refresh.py --work <dir> [--tests 2369] [--dry-run]
    --work   folder holding clones of Hex-Sight/Hex-Sight and Hex-Sight/Changelog
             (cloned there if missing)
    --tests  test count from a full `npm test` run on private main with 0 failing.
             Leave it out to keep the last counted number.
Needs: gh and git signed in with read access to every Hex-Sight repo, Pillow.
Commits are counted once each across every repo, branch and pull request branch, by the day
they were written (US Eastern). The script's own refresh commits are left out.
"""
import argparse, datetime, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STATS = os.path.join(HERE, "work-stats.json")
NAME, EMAIL = "HexSight", "355980009+Hex-Sight@users.noreply.github.com"
ET = datetime.timedelta(hours=-5)  # Nov to Mar is EST
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def sh(*a, cwd=None):
    return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout


def day_of(iso):
    return (datetime.datetime.fromisoformat(iso.replace("Z", "+00:00")) + ET).date()


def label(d, year=False):
    s = f"{MON[d.month - 1]} {d.day}"
    return f"{s}, {d.year}" if year else s


def clean(t):
    t = t.replace(" [no deploy]", "")
    return re.sub(r"\s*\(deploys [^)]*\)", "", t).strip()


def merged_prs():
    # Page by hand: gh --paginate can stop after the first page.
    rows, page = [], 1
    while True:
        out = sh("gh", "api", f"repos/Hex-Sight/HexSight/pulls?state=closed&per_page=100&page={page}",
                 "--jq", '.[] | [.number, (.merged_at // ""), .title] | @tsv')
        got = [l.split("\t") for l in out.splitlines() if l.strip()]
        rows += [r for r in got if len(r) == 3 and r[1]]
        if len(got) < 100:
            break
        page += 1
    return sorted(rows, key=lambda r: r[1])


# Every HexSight repo. Commits are counted once each, across every branch and every pull
# request branch, so work that was squashed into one commit on main still counts.
REPOS = ["Hex-Sight/HexSight", "Hex-Sight/hexsight-lab", "Hex-Sight/Paste-Guard",
         "Hex-Sight/Hexsight-action", "Hex-Sight/Hex-Sight", "Hex-Sight/Changelog"]
# This script's own refresh commits are bookkeeping, not work, so they are never counted.
AUTO = re.compile(r"^(Work strip:|Changelog through )")


def full_clone(work, repo):
    path = os.path.join(work, "_count", repo.split("/")[1])
    if not os.path.isdir(path):
        sh("git", "clone", "-q", "--no-checkout", f"https://github.com/{repo}.git", path)
    sh("git", "fetch", "-q", "--prune", "origin", "+refs/heads/*:refs/remotes/origin/*",
       "+refs/pull/*/head:refs/remotes/pr/*", cwd=path)
    return path


def all_commits(work):
    """{sha: (author date, repo)} for every commit in every HexSight repo, minus refresh commits."""
    seen = {}
    for repo in REPOS:
        path = full_clone(work, repo)
        out = sh("git", "log", "--remotes", "--format=%H%x09%aI%x09%s", cwd=path)
        for line in out.splitlines():
            sha, when, subj = (line.split("\t", 2) + ["", ""])[:3]
            if sha and not AUTO.match(subj):
                seen.setdefault(sha, (when, repo))
    return seen


def ensure_clone(work, repo):
    path = os.path.join(work, repo.split("/")[1])
    if not os.path.isdir(path):
        sh("git", "clone", "-q", f"https://github.com/{repo}.git", path)
    else:
        sh("git", "pull", "-q", "--ff-only", cwd=path)
    return path


def rebuild_changelog(path, rows, today):
    readme = os.path.join(path, "README.md")
    s = open(readme).read()
    head = s[: s.index("### ")]
    tail = s[s.rindex("<sub>"):]
    # keep the npm release lines already written under each day
    npm = {}
    for m in re.finditer(r"### (.+?)\n\n(\*\*npm:\*\*[^\n]+)\n", s):
        npm[m.group(1)] = m.group(2)
    by_day = {}
    for n, iso, title in rows:
        by_day.setdefault(day_of(iso), []).append((iso, clean(title)))
    parts = []
    for d in sorted(by_day, reverse=True):
        key = label(d, True)
        items = [t for _, t in sorted(by_day[d], reverse=True)]
        block = f"### {key}\n\n"
        if key in npm:
            block += npm[key] + "\n\n"
        block += "".join(f"- {t}\n" for t in items) + "\n"
        parts.append(block)
    first, last = min(by_day), max(by_day)
    head = re.sub(r"\d[\d,]* changes merged between [A-Za-z]+ \d+ and [A-Za-z]+ \d+, \d{4}\.",
                  f"{len(rows)} changes merged between {label(first)} and {label(last, True)}.", head)
    open(readme, "w").write(head + "".join(parts) + tail)
    return by_day


def update_profile(path, stats, rows):
    readme = os.path.join(path, "README.md")
    s = open(readme).read()
    last_day = day_of(rows[-1][1])
    latest = [clean(t) for _, iso, t in reversed(rows)
              if day_of(iso) == last_day and not clean(t).lower().startswith("release notes")][:5]
    block = f"#### Latest shipped, {label(last_day)}\n\n" + "".join(f"- {t}\n" for t in latest) + "\n"
    s = re.sub(r"#### Latest shipped, [^\n]+\n\n(?:- [^\n]+\n)+\n", lambda m: block, s)
    first = stats["perDay"][0][0]
    alt = (f'Built in the open: {stats["commits"]:,} commits across every HexSight repo and branch, '
           f'{stats["merged"]:,} changes merged, {stats["tests"]:,} automated tests with 0 failing, '
           f'{stats["cliDeps"]} CLI dependencies, and a chart of commits per day from {first} to '
           f'{stats["perDay"][-1][0]}. Counted {stats["counted"]}.')
    s = re.sub(r'(<img src="assets/hexsight-work.png" alt=")[^"]*(")', lambda m: m.group(1) + alt + m.group(2), s)
    s = re.sub(r'(<img src="assets/badge-tests.png" height="28" alt=")[^"]*(")',
               lambda m: m.group(1) + f'tests: {stats["tests"]:,} run, 0 fail' + m.group(2), s)
    open(readme, "w").write(s)


def commit_push(path, msg, dry):
    sh("git", "add", "-A", cwd=path)
    if not sh("git", "status", "--porcelain", cwd=path).strip():
        print(f"{os.path.basename(path)}: nothing changed")
        return
    sh("git", "-c", f"user.name={NAME}", "-c", f"user.email={EMAIL}", "commit", "-q", "-m", msg, cwd=path)
    if dry:
        print(f"{os.path.basename(path)}: committed, not pushed (dry run)")
    else:
        sh("git", "push", "-q", "origin", "HEAD:main", cwd=path)
        print(f"{os.path.basename(path)}: pushed {sh('git', 'rev-parse', '--short', 'HEAD', cwd=path).strip()}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--tests", type=int)
    ap.add_argument("--only", choices=["profile", "changelog"],
                    help="refresh just one repo (each repo's own job pushes only itself)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    today = (datetime.datetime.now(datetime.timezone.utc) + ET).date()
    rows = merged_prs()

    if a.only != "profile":
        changelog = ensure_clone(a.work, "Hex-Sight/Changelog")
        rebuild_changelog(changelog, rows, today)
        last = day_of(rows[-1][1])
        commit_push(changelog, f"Changelog through {label(last, True)}: {len(rows)} changes", a.dry_run)
        if a.only == "changelog":
            print(json.dumps({"merged": len(rows)}))
            return

    stats = json.load(open(STATS))
    first = datetime.date(2026, 11, 12)
    commits = all_commits(a.work)
    counts, by_repo = {}, {}
    for when, repo in commits.values():
        d = (datetime.datetime.fromisoformat(when).astimezone(datetime.timezone.utc) + ET).date()
        counts[d] = counts.get(d, 0) + 1
        by_repo[repo] = by_repo.get(repo, 0) + 1
    days, d = [], first
    while d <= today:
        days.append([label(d), counts.get(d, 0)])
        d += datetime.timedelta(days=1)
    stats.update(commits=len(commits), byRepo=by_repo, merged=len(rows), perDay=days, counted=label(today, True))
    if a.tests:
        stats["tests"] = a.tests
    json.dump(stats, open(STATS, "w"), indent=2)

    profile = ensure_clone(a.work, "Hex-Sight/Hex-Sight")
    r = os.path.join(a.work, "_render")
    os.makedirs(r, exist_ok=True)
    sh(sys.executable, "-I", os.path.join(HERE, "render.py"), r)
    for f in ["hexsight-work.png"] + [os.path.join("profile", x) for x in os.listdir(os.path.join(r, "profile"))]:
        dst = os.path.join(profile, "assets", os.path.basename(f))
        open(dst, "wb").write(open(os.path.join(r, f), "rb").read())
    update_profile(profile, stats, rows)
    commit_push(profile, f"Work strip: {stats['commits']:,} commits, {len(rows)} changes, counted {stats['counted']}", a.dry_run)
    print(json.dumps({k: stats[k] for k in ("commits", "byRepo", "merged", "tests", "counted")}))


if __name__ == "__main__":
    main()
