# Context Budget Rules

A repo-wide cap can pass even as one package balloons. A checked-in budget file gives each important path an independent growth limit, absolute head limit, or both. CI can keep the policy on its trusted base branch.

Use versioned JSON with exact paths and directory prefixes. Evaluate each scope against the complete measured base and head snapshots, not just changed files. That counts stable files in absolute budgets and correctly charges moves across scopes. Overlapping rules are independent. Unknown fields, ambiguous paths and scopes absent from both snapshots are errors. Outputs show the thresholds and measured totals in terminal, JSON and the offline report. Existing repository-wide checks still work independently.
