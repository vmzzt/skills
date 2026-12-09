# Exploratory passes and bug report example

Detail moved from `SKILL.md`; the step that cites this file says when to read it.

| Pass | Look for |
|---|---|
| Design | screen vs approved design side by side: layout, text, states, spacing, both themes if the product has them |
| States | empty, loading, error, very long content, many items, slow network, offline |
| Navigation | back and forward, refresh mid-flow, deep link, two tabs, leaving and coming back |
| Roles | every role in `accounts.txt` on every screen it can reach; what it must not see |
| Input | limits, special characters, paste, double submit, keyboard only |
| Platform | the viewport, OS or device the users actually have |
| Language | every language the product ships |

```
BUG-3 [blocker|major|minor] <one line of what the user sees>
Build: <id>  Environment: <url or device>  Role: <role>
Steps:
  1. ...
  2. ...
Expected: ...
Actual: ...
Evidence: evidence/<build>/<journey>/<step>.png, console excerpt
Reproduced: 2 of 2 runs
```
