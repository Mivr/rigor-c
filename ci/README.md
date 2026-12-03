# CI on our own machine

`ci/local PR` runs the workflows of a pull request in Docker on this machine. `ci/local PR --merge` also squashes it into `main` when every job passed.
Owner decision, 2026-12-02: a green local run is enough to merge. GitHub's run counts as well, and neither replaces the review.

- **What it tests:** the merge of the pull request's head with the current `main`, like GitHub. If either side moved during the run, it does not merge.
- **Which steps:** those of `.github/workflows` in that merge, read with `YAML::XS` of perl and `jq` (`plan.jq`). A file of more than one document, a merge key, a tag or a scalar that YAML 1.1 reads as
  another type (`010`, `1.50`, `Null`) is refused, as is a job name that GitHub does not take; jobs run in the order of their names. Anything they use that `ci/local` does not know (an action, a condition,
  an expression, another runner) stops the run with exit 2. The checkout step is the only one it replaces.
- **Where:** one container for each job, from `ci/Dockerfile` (Ubuntu 24.04 and the packages our steps use). It has no network, no token, nothing of the host but a fresh
  checkout and scratch, a read-only system, 6 GB of memory and 8 CPUs. One run at a time.
- **What it leaves:** the logs in `/data/cache/local-ci/runs`, and the status `local-ci` on the head.

**Run the copy on `main`**, from a checkout the pull request cannot change. A pull request can change the steps it is tested with, as on GitHub. `ci/local` says so
when it touches `.github` or `ci`, and the review has to look at it.

`TMPDIR=DIR ci/test` proves what must be red and what must not be merged, with a small repository and a stand-in for `gh`. It needs Docker and runs only here. Run it
after every change in `ci/`.
