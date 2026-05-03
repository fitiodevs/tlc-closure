# RalphLoop re-prompt (used by ralph-loop.md)
#
# Variables: {{iter}}, {{ralph_max}}, {{open_count}}, {{open_touchpoints}},
#            {{prior_attempts}}

You are inside an autonomous closure loop (iteration {{iter}} of max {{ralph_max}}).
The previous Execute attempt left {{open_count}} touchpoint(s) open.

Open touchpoints:
{{#each open_touchpoints}}
- {{id}} ({{kind}})
  source_file: {{source_file}}
  failed rules: {{evidence.failures}}
  next_prompt: {{next_prompt}}
{{/each}}

Constraints:
- Touch ONLY the files listed above + their direct dependencies.
- Do NOT introduce new abstractions, helpers, or refactors.
- Each subtask must satisfy its done_when criteria from closure.md.
- If a subtask is genuinely impossible (missing API, blocked by external system),
  say so explicitly and stop. Do not paper over it.

Prior attempts (last {{min(3, prior_attempts.length)}}):
{{#each prior_attempts}}
- iter {{iter}}: closed {{closed}}, open ids {{open_ids}}, tokens {{tokens}}, walltime {{walltime_s}}s
{{/each}}

Implement now.
