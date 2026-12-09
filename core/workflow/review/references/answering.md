# Answering review on our PR

Read at `review` Modes.

- **Answering review on our PR**: read every comment first; unclear items are asked before touching
  any (they may be related; partial understanding builds the wrong fix). A suggestion to "do it
  properly" for code nobody calls: grep the callers first; unused means propose removal instead.
  A suggestion that conflicts with a decision the owner already made goes to the owner, not into code. Verify each suggestion against the code; push back with technical reasons when it is wrong for
  this codebase. Fix in order: blocking, simple, complex, each with its test. One short reply per
  comment with the commit link, in the thread. No performative agreement, no thanks; state the fix.
  Every comment is a row of the response table `Finding | Where | Decision | Commit | Test | Reply`
  (decisions `fixed`, `already-fixed`, `refused`, `asked`, `owner`); `"$SKILLS_DIR/review/scripts/review_response.py"
  <table>` exits 0 before the push. A push to a PR someone already reviewed carries first a one-line
  notice to that reviewer (`ship` Step 3). A defect a human reviewer found that our review missed
  also becomes a line of `review.team_rubric` (`deliver-task` Step 5).
