"""The command pipeline.

    raw input
      -> normalizer      (text cleanup, spoken-number and date expansion)
      -> router          (fast deterministic match, else escalate)
      -> resolver        (deterministic patterns -> Intent)
      -> intelligence    (local SLM, only when the resolver abstains)
      -> validator       (closed vocabulary + entity + safety checks)
      -> dispatcher      (Intent -> handler -> service)
      -> CommandResult   (uniform envelope returned to the UI)

Two rules govern this package and are not negotiable:

1. **The vocabulary is closed.** An action name that is not in
   :class:`~stc.commands.vocabulary.Action` cannot be constructed, so it can
   never be dispatched. Unknown or unsafe actions are rejected, never guessed.
2. **The model never executes.** `stc.intelligence` produces an
   :class:`~stc.commands.intent.Intent` and stops. Every intent — whatever its
   source — passes through the validator before a handler sees it.
"""
