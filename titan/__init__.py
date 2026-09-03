"""Titan — the AI orchestration layer.

The Titan page is presentation only. Everything a user asks Titan to do is
decided by a small local language model and carried out through **registered
tools**, never by page scripts and never by the model running code.

The flow, and the module that owns each step:

    user prompt
      -> TitanController        (titan.titan_controller)
      -> SmartReasoningEngine   (titan.reasoning.engine)
           analyze / revise     (titan.reasoning.planner.revise)
           plan                 (titan.reasoning.planner.plan)
           choose a tool        (titan.reasoning.engine  + titan.reasoning.protocol)
           execute the tool     (titan.execution.executor)
           evaluate the result  (titan.reasoning.evaluator)
           continue / finish / clarify
      -> final answer

Two rules hold by construction:

* **The model never executes anything.** It emits a strict JSON action
  (`{"action":"tool",...}` / `{"action":"finish",...}` / `{"action":"clarify",...}`)
  which `titan.reasoning.protocol` validates before the executor sees it. A
  malformed or unknown action degrades to an error, never to an execution.
* **The runtime decides whether a tool may run.** `titan.execution.executor`
  checks the tool exists, validates the arguments against the tool's schema,
  enforces its permission level and a timeout, and normalises the result.

`titan.reasoning` and `titan.execution` are pure — standard library only — so
the whole loop is testable with a fake model and fake tools. Concrete tools in
`titan.tools` wrap the existing STC services; they add no capability that a
service did not already expose.
"""

from __future__ import annotations

__all__ = ["__titan_version__"]

__titan_version__ = "1.0.0"
