package originx

import rego.v1

# Fail-closed rules. Every decision below is driven by facts computed by the Python layer and validated here
# against the registry-derived facts. A capability satisfies a mandatory check only when its per-capability state is
#   applicable_and_completed   (registered, applicable to this media kind, attempted and completed), or
#   not_applicable             (the trusted registry says it does not apply to this media kind).
# Every other state, and every missing, malformed or inconsistent fact, is unresolved.
#
# Missing data is never read as "not applicable". An absent entry is undefined, and every rule below that needs an
# entry requires it to be present.

result := {"blocks": blocks, "flags": flags}

licensed := {"licensed", "owned", "public_domain"}

item(id, message, action) := {"policy_id": id, "message": message, "action": action}

# ---------- BLOCK ----------

blocks contains item("RIGHTS-001", "Strong match with a protected asset that is not licensed", "Obtain a licence or replace the material") if {
	some m in input.facts.rights_matches
	m.strength == "strong"
	m.similarity >= input.config.block_similarity
	not m.licence in licensed
}

blocks contains item("CONSENT-001", sprintf("Identity consent is %s", [c.status]), "Obtain valid consent") if {
	input.config.require_consent
	some c in input.facts.consents
	c.status in {"expired", "revoked", "out_of_scope"}
}

# ---------- FLAG: consent and rights ----------

flags contains item("CONSENT-002", "Identity consent record missing or not yet valid", "Verify consent") if {
	some c in input.facts.consents
	c.status in {"missing", "not_yet_valid"}
}

flags contains item("CONSENT-003", "Face or voice without a declared consent record", "Identify the person and record consent") if {
	input.config.require_consent
	input.facts.undeclared_identities > 0
}

flags contains item("RIGHTS-002", "Possible similarity to a protected asset", "Review the match and licence") if {
	some m in input.facts.rights_matches
	not m.licence in licensed
	not blocking_match(m)
}

blocking_match(m) if {
	m.strength == "strong"
	m.similarity >= input.config.block_similarity
}

# ---------- Capability gate ----------

allowed_states := {
	"applicable_and_completed",
	"applicable_and_unavailable",
	"applicable_and_partial",
	"applicable_and_failed",
	"not_applicable",
	"applicability_unknown",
	"capability_unregistered",
}

applicable_states := {"applicable_and_completed", "applicable_and_unavailable", "applicable_and_partial", "applicable_and_failed"}

# Registered capabilities of a module, from the central registry. Undefined when the fact is missing or empty.
registry_caps(name) := caps if {
	is_object(input.facts.registry)
	caps := input.facts.registry[name]
	is_array(caps)
	count(caps) > 0
}

# Applicable capabilities of a module, as computed from the registry. Undefined when the entry is missing.
applicable_list(name) := lst if {
	is_object(input.facts.applicable)
	lst := input.facts.applicable[name]
	is_array(lst)
}

# Per-capability states of a module. Undefined when the map or the module entry is missing.
state_map(name) := m if {
	is_object(input.facts.capability_states)
	m := input.facts.capability_states[name]
	is_object(m)
}

registered(name, cap) if {
	caps := registry_caps(name)
	cap in caps
}

# A state must agree with the registry-derived applicability list. A capability marked not_applicable must be absent
# from the applicable list; a capability with an applicable_* state must be present in it.
consistent(name, cap) if {
	m := state_map(name)
	m[cap] == "not_applicable"
	lst := applicable_list(name)
	not cap in lst
}

consistent(name, cap) if {
	m := state_map(name)
	m[cap] in applicable_states
	lst := applicable_list(name)
	cap in lst
}

# The whole applicability and state picture for one module is valid only when every registered capability of that
# module has exactly one allowed, consistent state, there are no extra or foreign keys, the applicability list exists,
# and the applicability facts were computed for the media kind being evaluated.
applicability_bound_to_media if {
	input.facts.applicability_media_kind == input.facts.media_kind
}

states_valid(name) if {
	applicability_bound_to_media
	caps := registry_caps(name)
	applicable_list(name)
	m := state_map(name)
	count(m) == count(caps)
	every cap in caps {
		m[cap] in allowed_states
		consistent(name, cap)
	}
}

# Satisfied only when the module's applicability picture is valid, the capability is registered for that module, and
# its state is applicable_and_completed or a registry-confirmed not_applicable.
capability_satisfied(name, cap) if {
	states_valid(name)
	registered(name, cap)
	m := state_map(name)
	m[cap] in {"applicable_and_completed", "not_applicable"}
}

module_status(name) := object.get(input.facts.modules, name, "missing")

# Whole-module requirement: every mandatory-eligible capability of the module that applies to this media kind must be
# satisfied (applicable_and_completed or registry-confirmed not_applicable). A completed module status alone is not
# enough: a module can be marked completed while a required capability is unavailable, and that must not pass.
#
# A module is resolved when:
# - it is marked not_applicable and every registered capability is registry-confirmed not_applicable; or
# - it completed as a whole (no capability list configured) and every whole-module requirement is satisfied; or
# - it completed or partially completed and every named mandatory capability is satisfied.
# Failed, demo, unavailable and missing modules never resolve.

eligible_list(name) := lst if {
	is_object(input.facts.mandatory_eligible)
	lst := input.facts.mandatory_eligible[name]
	is_array(lst)
}

whole_module_satisfied(name) if {
	lst := eligible_list(name)
	every cap in lst {
		state_map(name)[cap] in {"applicable_and_completed", "not_applicable"}
	}
}

module_resolved(name) if {
	module_status(name) == "not_applicable"
	states_valid(name)
	m := state_map(name)
	every cap in registry_caps(name) {
		m[cap] == "not_applicable"
	}
}

module_resolved(name) if {
	module_status(name) == "completed"
	not input.config.mandatory_capabilities[name]
	states_valid(name)
	whole_module_satisfied(name)
}

module_resolved(name) if {
	module_status(name) in {"completed", "partial"}
	caps := input.config.mandatory_capabilities[name]
	is_array(caps)

	# An empty list is never a successful requirement. Validation rejects it; this rule fails closed as well.
	count(caps) > 0
	every cap in caps {
		capability_satisfied(name, cap)
	}
}

unresolved_capabilities(name) := sort([cap | some cap in input.config.mandatory_capabilities[name]; not capability_satisfied(name, cap)])

applicability_summary(name) := "valid" if {
	states_valid(name)
}

applicability_summary(name) := "invalid_or_missing" if {
	not states_valid(name)
}

# MODULE-001 names the module, its module status, its applicability status, and every named capability that did
# not satisfy the gate, so the trigger can be asserted exactly.
flags contains object.union(
	item("MODULE-001", sprintf("Mandatory check did not complete: %s", [name]), "Re-run or check manually"),
	{
		"module": name, "module_status": module_status(name), "applicability": applicability_summary(name),
		"unresolved_capabilities": unresolved_capabilities(name),
	},
) if {
	some name in input.config.mandatory_modules
	not module_resolved(name)
}

# ---------- AI generation: applies per media kind ----------

ai_capabilities := {"image_ai_classifier", "video_frame_ai_classifier", "audio_ai_classifier", "document_ai_content_analysis"}

ai_gate_open(cap) if {
	m := state_map("generator_detection")
	m[cap] in {"applicable_and_completed", "not_applicable"}
}

# Fail closed: an invalid or missing applicability picture cannot be read as "no AI check applies".
flags contains item("AI-001", "AI generation could not be assessed for this media type", "Review the origin manually") if {
	input.config.require_ai_detection
	not states_valid("generator_detection")
}

flags contains item("AI-001", "AI generation could not be assessed for this media type", "Review the origin manually") if {
	input.config.require_ai_detection
	some cap in ai_capabilities
	not ai_gate_open(cap)
}

flags contains item("AI-002", "Detector reports a high AI-generation likelihood", "Review and confirm disclosure") if {
	is_number(input.facts.ai_likelihood)
	input.facts.ai_likelihood >= input.config.max_ai_likelihood
}

# ---------- Review ----------

flags contains item("REVIEW-001", "Findings need human review", "Review the listed module findings") if {
	count(input.facts.review_findings - {"RIGHTS_MATCH", "UNDECLARED_IDENTITY", "AI_TOOL_TAG"}) > 0
}
