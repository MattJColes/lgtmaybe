---
description: How the feature-completeness lens finds the places a pull request forgot to update when it adds a member to a set, and why it stays quiet unless it can show you the file.
---

# Feature Completeness

A pull request can be correct line by line and still not deliver its feature. Say
it adds a `zai` value to a `Provider` enum. The enum is fine. But a factory map
three folders away lists every other provider by name and has no `zai` entry,
so choosing `zai` fails before a request is sent. The diff never shows that file,
so no other [lens](../reference/glossary.md#lens) can see the gap.

The feature-completeness lens looks for exactly this. It is on by default, and it
is built to stay quiet: it only speaks about a file it found and showed the model,
and only when that file plainly needs the new member.

In this example, the factory file has no changed line to comment on.
The review lists the missing entry under **Additional findings**.

![Adding ZAI to the provider enum leaves providers/factory.py without a matching entry. The review summary names the unchanged file.](../assets/marketplace/marketplace-screenshot-3.png){ width="720" }

!!! note "Not the same as feature-complete"
    This lens reads code and never runs it. Its sister project,
    [feature-complete](https://feature-complete.coles.codes/), is a separate
    tool that boots the change and checks each claim in the pull request by
    running it. See [Sister project](../index.md#sister-project).

## What It Looks For

The lens starts from the diff, with no model call. lgtmaybe uses ast-grep on the
new text of each changed file to find a **new member**: a name the diff adds to
a set that already has at least three other members. These count as sets:

| Language | Sets |
|---|---|
| Python | a class body (an enum's values, constants, dataclass fields), a dict literal's string keys |
| TypeScript and JavaScript | an enum body, an object literal's keys |
| Go | a `const ( ... )` block |
| Java | an enum's constants |
| Rust | an enum's variants |
| Ruby | a hash literal's keys |

A name the diff also removes is a change, not a new member. Test files are
skipped, and a review takes at most four new members.

Then lgtmaybe looks for **sibling sites**. A
[sibling site](../reference/glossary.md#sibling-site) is an unchanged file that
names most of the set's other members but never the new one. "Most" means at
least three quarters of them, and never fewer than three. A name counts in any
common spelling: as written, `snake_case`, `kebab-case`, `SCREAMING_SNAKE`,
`camelCase`, `PascalCase`, or its string value. So an Action input `retry-model`
matches a config field `retry_model`.

The signal is that co-occurrence. Code that handles a set generically, such as
`for p in Provider`, names no members and needs no change, so it is never a site.
Code that handles members one by one names them all. That is the code that breaks
when one is missing.

## Where It Looks

lgtmaybe searches a trusted copy of the repository, never the pull request's own
code:

- On GitHub, a read-only shallow clone of the base branch. It is made only when
  the diff adds a member, so most reviews never clone.
- For `lgtmaybe review`, your own checkout.

GitLab, Gitea and Azure DevOps have no base clone, so the lens does not run there.

The search skips anything that cannot be a site:

- every file the pull request changes, across all its commits;
- test files, changelogs, and files lgtmaybe never reviews (lockfiles, vendored
  and generated code);
- paths in `exclude_paths`, and files over 256 KiB.

It is bounded at 5,000 files, 64 MiB and 5 seconds. It keeps at most four sites
per member and eight per review. If more than 25 files qualify for one member,
its siblings are common words such as `low`, `medium` and `high`, not a registry,
so that member is skipped.

## What the Model Sees

When a site qualifies, one more call runs, and only on the batch that holds the
new member. Under the default `fast`
[preset](../reference/glossary.md#preset) that makes six calls instead of five.

The call gets the member, its siblings, and numbered excerpts of each site: the
lines that name a sibling, with two lines either side. The excerpts are
[redacted](../reference/glossary.md#redaction) and wrapped as untrusted data in
their own block. Together they fit in an eighth of `max_input_tokens`. A site
that does not fit is left out, so the model is never asked about a file it
cannot see.

The model reports a site only when the excerpt shows it handles members one by
one and the new member would fail there, fall into a wrong default, or be missing
from something users read. It stays silent on a default branch that is right for
the new member, a list that may be a deliberate subset, history, and anything it
cannot tell from the excerpt.

## What Reaches the Review

Every finding passes a check that needs no model:

1. Its file must be a site the model was shown. Any other file is dropped.
2. Its quoted line must match a line of that site's excerpt. lgtmaybe takes the
   line number from the excerpt and never guesses one.
3. It posts in the review body, because the file is not part of the diff.
4. It is graded at most `medium`.

[Reflection](../reference/glossary.md#reflection) then sees the same excerpts and
keeps a finding only at a confidence of 7 or more. At most three findings post,
most severe first, and the summary names any it held back.

## Turning It Off

```yaml
feature_completeness: false
```

CLI: `--no-feature-completeness`. Action input: `feature_completeness`. Listing
`categories` without `feature-completeness` also turns it off. See
[feature_completeness](../how-to/configure-lgtmaybe-yml.md#feature_completeness).

## See Also

- [What gets reviewed](what-gets-reviewed.md)
- [Data and privacy](data-and-privacy.md)
