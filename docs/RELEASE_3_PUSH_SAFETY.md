# Does a push to `codex/stage-2` go live by itself?

Checked on 30 December 2026, read only. Nothing was changed.

| Service | What happens after a push | How we know |
| --- | --- | --- |
| Vercel dashboard and store | A preview only. Production does not change. | Both made a preview at 15:33 UTC on 28 December, right after the push of `19683ac`. The live versions were made by hand at 18:12 UTC. |
| Vercel landing page | Vercel starts a build and cancels it. | The build of `19683ac` is marked as cancelled. |
| Railway staging (API and both jobs) | Nothing. They are fixed to one exact commit. | Seen on 30 December when the new commit was set: each service held its own commit, not only a branch. |
| Railway production (API and both jobs) | **Not proven. Treat it as yes.** | They now follow `codex/stage-2`. On 28 December they did not deploy with the push. They were deployed by hand at 18:11 to 18:20 UTC. |

The Railway switch itself was not opened: that tool also lists variable names, and the
founder asked not to use such tools.

## Safest setting

In Railway, production environment, for each of the three services
(API, owner alerts, trial reminders):

1. Open the service, then **Settings**, then **Source**.
2. Look for the automatic deploy setting for `codex/stage-2`.
3. If it is on, turn it off. Then a push changes nothing until someone presses deploy.

In Vercel, for the dashboard and the store: **Settings**, then **Environments**, then
**Production**. Check that the production branch is not `codex/stage-2`, or turn off automatic
production deployments.

Until then, nobody should push to `codex/stage-2` before GO LIVE.
Pushing `claude/release-3` can make Vercel previews. It cannot change production.
