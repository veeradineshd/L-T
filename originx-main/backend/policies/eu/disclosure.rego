# Illustrative EU rule. Not legal advice.
package originx

import rego.v1

flags contains item("EU-AI-LABEL", "Content appears tool-generated and no AI disclosure was declared", "Add an AI-content label") if {
	input.region == "eu"
	input.config.require_ai_disclosure
	input.facts.ai_tool_tag
	not input.facts.ai_disclosed
}
