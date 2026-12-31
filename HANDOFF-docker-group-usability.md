# HANDOFF: docker group membership is not usable in the same ansible run

- Date: 2026-12-31 (issue found + pre-work), ADDRESSED 2026-12-31 (follow-up fix session)
- Found while: provisioning litellm box 192.168.3.147 (Ubuntu 26.04 "resolute") from
  `~/personal/HOMETORIUM/proxmox/provisioners/litellm_box` (softasap.sa_litellm on top of this role).
- Status: **ADDRESSED (fix in `tasks/tasks_docker.yml` on develop @ 13e8e4e, UNCOMMITTED —
  awaits owner sign-off; see Validation below for evidence on 24.04 + 26.04).**

## Problem

The role adds the deploy user to the `docker` group (`Docker | Add user to docker group`),
but that membership is not active for the current ansible session: ssh connections are
reused (ControlMaster/ControlPersist), so every task in the same run still carries the old
group set. The role's own verification (`Docker | Verify installation` -> `docker run
hello-world`) runs with `become: true` (root talks to the socket directly), so it cannot
notice. Result: any consumer that runs `docker` as the deploy user immediately after this
role fails with:

```
permission denied while trying to connect to the docker API at unix:///var/run/docker.sock
```

Reproduced: 2026-12-31, consumer playbook run against 192.168.3.147 failed at its
`docker info` wait task with exactly that error while `docker info` as root succeeded
(Docker Engine 29.10.2 installed and healthy). `id` on a fresh login does show the
`docker` group — the gap is only the in-flight session.

## Resolution (chosen approach: root-su fresh-spawn check)

The uncommitted pre-work (`sg docker -c "docker info"` as the deploy user) failed on
Ubuntu 26.04: `sg` ships with shadow-utils/passwd and is NOT installed on 26.04 minimal
(`[Errno 2] No such file or directory: b'sg'`).

Fix session 2026-12-31 evaluated the three candidates from the original handoff plus a
fourth, and picked a refined fourth — **`become: true` + root spawning the deploy user
via `su`**:

- A root→user `su` spawn initializes the target's supplementary groups from `/etc/group`
  AT SPAWN TIME (initgroups) — fresh set, no re-login needed.
- `su` ships with util-linux — present on Ubuntu 26.04 minimal where `sg` is not.
  sudo/become is already a hard requirement of the whole Debian install block, so this
  adds NO new host requirement — unlike option (a) (install the package providing `sg` =
  new dependency exactly where it is missing) and option (b) (gate on sg availability =
  the check silently skips on exactly the box where it matters).
- Option (c) (getent + socket-group inspection) was rejected as weaker: it verifies config
  state, not that the user can actually reach the daemon.
- EMPIRICAL CORRECTION: the naive form (`become_user: {{ ansible_user_id }}`) was
  FALSIFIED live during validation — sudo-to-self makes no uid transition and does NOT
  re-init supplementary groups, so the check failed on real VMs (debian13 `vagrant`,
  ubuntu2404 `ubuntu`) with the very permission error it guards against. That failure is
  exactly what the check exists to catch; the final form spawns from root via `su`
  instead, which demonstrably picks up the fresh group set (see Validation).

### Final task shape (replaces the sg task, `tasks/tasks_docker.yml`)

```yaml
      - name: Docker | Verify deploy user can reach docker daemon (fresh spawn)
        # ... (comment: ssh ControlMaster reuse keeps the stale group set;
        # root spawning the deploy user via su resolves the FRESH /etc/group
        # set at spawn time; no sg dependency (su ships with util-linux);
        # NOT become_user — sudo-to-self does not refresh supplementary
        # groups, verified live on debian13/ubuntu2404 VMs, 2026-12-31)
        ansible.builtin.command: su -s /bin/sh -c "docker info" "{{ ansible_user_id }}"
        register: docker_deploy_user_check
        changed_when: false
        failed_when: false
        become: true
        when: docker_test is not defined

      - name: Docker | Report unusable docker group membership
        ansible.builtin.fail:
          msg: >-
            Deploy user '...' cannot reach the docker daemon via a fresh
            spawn from root (rc=...): <stderr/stdout>. The docker group was
            just written to /etc/group, and a root-spawned su process
            resolves groups fresh at spawn — so this failure is NOT the
            in-session ssh gap. Check: `getent group docker` (membership),
            `ls -ln /var/run/docker.sock` (socket group must be docker), and
            that the daemon is running. Consumer note: the CURRENT ssh
            session may still lack the group until re-login (ControlMaster
            reuse) — run docker tasks with become: true within this run.
        when:
          - docker_test is not defined
          - docker_deploy_user_check.rc | default(1) != 0
```

Semantics preserved: idempotent (`changed_when: false`), `docker_test is not defined`
gate kept (both tasks), failure is actionable (the report task explains WHY and what to
check, and reminds operators about the in-session gap for plain ssh sessions).

## Validation evidence (2026-12-31, fix session)

- yamllint EXIT=0; ansible-lint EXIT=0; molecule syntax docker/default/smallnetworks EXIT=0
  (re-verified after the final task rewrite).
- `molecule test -s docker` (geerlingguy ubuntu2404 + ubuntu2604 containers): EXIT=0 —
  converge + **Idempotence completed successfully** + Verifier completed (re-run after the
  final rewrite). NOTE: this scenario sets `docker_test: true`, so the gated check SKIPS
  there — it is a regression gate, not the check's proof. (Also fixed there, scenario
  scaffolding only: the verify playbook now deterministically retires the apt-postinst
  auto-started overlay2 dockerd before starting its known-good vfs one — previously a race
  could leave the doomed overlay daemon serving verify: hello-world failed with overlay
  `invalid argument` on ubuntu2404. Observed live during this session.)
- `molecule test -s default` (libvirt: ubuntu2404, debian13, alpine319): **EXIT=0** —
  Idempotence + Verifier completed successfully. The new check is `ok` on ubuntu2404
  (`ubuntu` user) and debian13 (`vagrant` user) in converge, and `ok`/`changed=0` on the
  idempotence re-run (both hosts recap `ok=49 changed=0`); the report task correctly
  skips. The 4 fatals in the log are the benign guards (`Check if is present`
  ignore_errors probe ×2, registry inspect-guard ×2). The FIRST run of this gate (with
  the naive become_user form) FALSIFIED that form — both VM families failed with
  permission denied, proving sudo-to-self does not refresh groups; the final su-based
  task fixes exactly that.
- Ad-hoc probe playbook (/tmp/opencode/sa-docker-group-fix/probe-group-usability.yml,
  kept out of the repo) against both molecule containers, non-root `dockprobe` user:
  - `sg` presence: `/usr/bin/sg` on 24.04, **ABSENT on 26.04** (reproduces the original
    pre-work failure).
  - POSITIVE (group added): root-su `docker info` as dockprobe rc=0 on BOTH 24.04
    and 26.04 — the spawn-time group resolution works on the exact failing distro.
  - NEGATIVE (group removed): same spawn rc=1 with exactly the production error
    (`permission denied while trying to connect to the docker API at
    unix:///var/run/docker.sock`) — the check honestly tracks membership; failure mode
    observable.
- Logs: /tmp/opencode/sa-docker-group-fix/logs/ (molecule-test-docker3.log, probe3.log,
  molecule-test-default.log + molecule-test-default2.log — the falsified first attempt
  and the corrected final run).

## Consumer-side workaround (unchanged, for reference)

The litellm provisioner keeps its `become: true` daemon-wait (root) — its playbook pins
this role from git `master`, so the develop change does not affect it until merged and
the pin updated. The workaround can stay as-is until then; after merging, consumers that
run docker via plain ssh immediately after the role still need one re-login (or run their
docker tasks with `become: true`) — the role cannot inject groups into an already-running
ssh session; what it now DOES prove is that a fresh spawn (sudo/become/new login) works.

## Pending owner

- Review + commit (tree intentionally UNCOMMITTED: fix + HANDOFF + plan + scenario
  verify tweak all await sign-off). Suggested message:
  /tmp/opencode/sa-docker-group-fix-commit.txt
- Optional pre-merge: re-run `make molecule-smallnetworks` (its converge runs the new
  task too — same cloud-image/ubuntu-24.04 box as default; syntax-checked green here).
- Decide whether the litellm playbook pin switches master after release.
