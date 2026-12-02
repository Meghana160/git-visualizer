#!/usr/bin/env python3
"""Git Commit & Branch History Visualizer.

Runs `git log` in a repository, builds a commit DAG, and renders it to a
PNG using graphviz. Merge commits (more than one parent) are highlighted
in a different color.

Usage:
    python visualize.py --repo /path/to/repo --max-commits 30 --out history
"""

import argparse
import os
import subprocess
import sys

from graphviz import Digraph

# Machine-readable log format: hash, parents (space separated), subject.
# The NUL after the subject safely separates commits whose messages
# could otherwise contain our delimiters.
LOG_FORMAT = "%H%x1f%P%x1f%s%x1e"


def run_git(repo, *args):
    """Run a git command in `repo` and return stdout, raising on failure."""
    cmd = ["git", "-C", repo, *args]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, check=True
        )
    except FileNotFoundError:
        sys.exit("error: git executable not found on PATH")
    except subprocess.CalledProcessError as exc:
        sys.exit(f"error: `{' '.join(cmd)}` failed:\n{exc.stderr.strip()}")
    return result.stdout


def get_commits(repo, max_commits):
    """Return a list of (hash, [parents], subject), newest first."""
    raw = run_git(
        repo,
        "log",
        f"--max-count={max_commits}",
        f"--pretty=format:{LOG_FORMAT}",
    )
    commits = []
    for record in raw.split("\x1e"):
        record = record.strip("\n\x1f")
        if not record.strip():
            continue
        hash_, parents, subject = record.split("\x1f")
        parent_list = parents.split() if parents else []
        commits.append((hash_, parent_list, subject))
    return commits


def branch_tips(repo):
    """Map commit hash -> branch names pointing at it (refs/heads only)."""
    out = run_git(repo, "for-each-ref", "refs/heads",
                  "--format=%(objectname) %(refname:short)")
    tips = {}
    for line in out.strip().splitlines():
        sha, name = line.split(None, 1)
        tips.setdefault(sha, []).append(name)
    return tips


def short(h):
    return h[:7]


def build_graph(commits, tips, rankdir="TB"):
    """Build the graphviz Digraph for the parsed commits."""
    graph = Digraph("git-history", format="png")
    graph.attr(rankdir=rankdir,
               label="Git commit history (oldest at bottom)",
               labelloc="t")

    known = {h for h, _, _ in commits}

    for h, parents, subject in commits:
        is_merge = len(parents) > 1
        labels = tips.get(h, [])
        label = f"{short(h)}\\n{subject}"
        if labels:
            label += f"\\n[{', '.join(labels)}]"
        color = "#e05d44" if is_merge else "#4a90d9"   # red vs blue
        graph.node(h, label=label, shape="box", style="filled,rounded",
                   fillcolor=color, fontcolor="white")

        # Draw parent edges; unknown parents (outside max-count window)
        # get a gray placeholder node so the graph stays truthful.
        for p in parents:
            if p not in known:
                graph.node(p, label=short(p) + "\\n...", shape="box",
                           style="filled", fillcolor="#888888",
                           fontcolor="white")
            graph.edge(h, p, color="#666666",
                       penwidth="2" if is_merge else "1")

    return graph


def main():
    parser = argparse.ArgumentParser(
        description="Visualize git commit/branch history as a PNG DAG.")
    parser.add_argument("--repo", default=os.getcwd(),
                        help="Path to the git repository (default: cwd)")
    parser.add_argument("--max-commits", type=int, default=30,
                        help="Maximum number of commits to display")
    parser.add_argument("--out", default="history",
                        help="Output file basename (default: history)")
    parser.add_argument("--rankdir", default="TB", choices=["TB", "LR"],
                        help="Direction: top-to-bottom or left-to-right")
    args = parser.parse_args()

    repo = os.path.abspath(args.repo)
    if not os.path.isdir(os.path.join(repo, ".git")):
        sys.exit(f"error: {repo} is not a git repository")

    commits = get_commits(repo, args.max_commits)
    if not commits:
        sys.exit("error: no commits found in repository")

    graph = build_graph(commits, branch_tips(repo), rankdir=args.rankdir)
    outfile = graph.render(args.out, cleanup=True)
    print(f"wrote {outfile}")
    print(f"  commits rendered: {len(commits)}")
    print(f"  merge commits: {sum(1 for _, p, _ in commits if len(p) > 1)}")


if __name__ == "__main__":
    main()
