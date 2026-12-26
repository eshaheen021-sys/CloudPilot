# Contributing to CloudPilot

## Run the dashboard before changing code

Follow the [OpenStack setup guide](docs/local-demo.md). The live dashboard requires access to Keystone and Nova. Use a separate checkout of `develop` to test the integrated lab. See the [team setup guide](SETUP-AR.md). Each teammate keeps a personal reader credential in the ignored `.env` file. Never distribute a shared secret.

## Check out your first branch

Use the branch assigned in your task. The original starting branches were `docs/cp-01-ha-scope` (Mohamad), `feat/cp-02-demo-health` (Emad), `infra/cp-03-openstack` (Omar) and `feat/cp-04-telegram` (Waleed). For new tasks follow [Start your next task](#start-your-next-task). This example uses Emad's branch. If you already have a local clone, start at `git fetch origin` from the project directory.

```bash
git clone https://github.com/mohamadsaid79/CloudPilot.git
cd CloudPilot
git fetch origin
git switch feat/cp-02-demo-health
```

If you have read-only access, [fork CloudPilot](https://github.com/mohamadsaid79/CloudPilot/fork). In the clone above, add your fork as a remote once. Replace YOUR_USERNAME with your GitHub username.

```bash
git remote add personal https://github.com/YOUR_USERNAME/CloudPilot.git
```

## Push changes

Review the staged files before committing. This example assumes you added the application files under `demo/`.

```bash
git status --short
git add demo/
git diff --cached
git commit -m "feat(demo): expose instance health (CP-02)"
git push -u origin HEAD
```

If you use a fork, replace the last command with `git push -u personal HEAD`. Open a pull request from your task branch into **mohamadsaid79/CloudPilot → develop**. If your fork is missing from the branch list, select **Compare across forks** and choose your account as the source.

## Review and merge

1. Include the task ID in the title, for example `CP-02 Add demo health endpoint`. Include `Refs #2` in the description and explain how you tested the change and what happened.
2. Request a teammate's review. Suggested review pairs are Mohamad and Omar, and Emad and Waleed. Report blockers in the issue as soon as they arise.
3. After testing, merge into `develop`. Add evidence to the issue and close it manually when the work is complete. Keep shared issues open until everyone has finished their part.
4. Test the integrated build, then open a pull request from `develop` into `main` for the stable release. Keep `develop` after merging.

## Start your next task

Branch from the latest integrated version. For example, use the following pattern with your own task ID and description.

```bash
git fetch origin
git switch -c feat/cp-xx-description origin/develop
```

## Coordinate across the team

- Emad shares a sample `/health` response with Waleed showing the instance name and readiness. Waleed tests successful responses and timeouts locally while the lab is being prepared.
- Omar shares OpenStack service status and available resources with Mohamad, keeping credentials private. Mohamad shares sample JSON with Emad and Waleed before dashboard integration.
- This repository is public. Check changes, screenshots and logs before posting. Keep OpenStack credentials, SSH keys and bot tokens local. Use placeholder values in `.env.example`.
