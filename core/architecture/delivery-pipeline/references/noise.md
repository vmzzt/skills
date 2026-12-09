# Noise

Detail moved from `SKILL.md`; read it at the step that cites this file.

## No notification noise

- Workflow failure notifications go to the author and the owner route, not to a broad list.
- No scheduled workflow or job without the owner's OK and an end condition; a schedule that fails
  nightly is noise multiplied.
- Experiments with CI happen in a fork or a scratch repository, never on the team's repository.
- Bots and automated PRs are batched (for example weekly dependency updates), not one per package.
- Status reports list only open items that are yours.
